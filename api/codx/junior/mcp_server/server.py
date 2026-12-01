"""
Streamable-HTTP MCP server for codx-junior.

This is the inverse direction of :mod:`codx.junior.mcp`: codx-junior used to be
only an MCP *client* (it consumed a CRM/helpdesk bridge). This module exposes
codx-junior itself as an MCP **server** so an external app or model can list
projects, inspect boards and create/update boards, columns and tasks.

Transport
---------
MCP 2025-03-26/2025-06-18 streamable HTTP, JSON-RPC 2.0:

* ``POST /api/mcp`` — one message or a batch. Responses are JSON (SSE is
  optional in the spec; every mainstream client accepts JSON for POST).
* ``GET  /api/mcp`` — no server-initiated stream yet, so ``405`` with
  ``Allow: POST, DELETE`` (explicitly allowed by the spec).
* ``DELETE /api/mcp`` — terminate a session (best effort; sessions carry no
  authorization).

Authentication is per request (:mod:`codx.junior.mcp_server.auth`). Session ids
are only a protocol convenience and are deliberately not required: with several
API workers an id may be unknown to the worker that receives the next call, and
accepting it is both compatible and safe because the credential is on every
request.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Request
from starlette.responses import JSONResponse, Response

from codx.junior.mcp_server import auth, tools
from codx.junior.mcp_server.errors import McpProtocolError, McpToolError

logger = logging.getLogger(__name__)

SERVER_NAME = "codx-junior"
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
SUPPORTED_PROTOCOL_VERSIONS: Tuple[str, ...] = (
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)
SESSION_HEADER = "Mcp-Session-Id"
PROTOCOL_HEADER = "MCP-Protocol-Version"
SESSION_TTL_SECONDS = 3600
MAX_BODY_BYTES = 1_000_000

#: JSON-RPC error codes used by this module.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

_INSTRUCTIONS = (
    "codx-junior MCP server. Every tool runs as the authenticated codx-junior "
    "user and is checked against that user's project permissions. Start with "
    "codx_whoami / codx_list_projects, then codx_list_boards before creating "
    "tasks. Boards, columns and tasks are the same objects the UI and the agent "
    "team use."
)

_sessions: Dict[str, float] = {}
_sessions_lock = threading.Lock()

#: Sentinel that distinguishes ``"id": null`` (a request) from a notification.
_NO_ID = object()


# ---------------------------------------------------------------------------
# JSON-RPC helpers
# ---------------------------------------------------------------------------


def _result(request_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    """Build a successful JSON-RPC response."""
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(
    request_id: Any,
    code: int,
    message: str,
    data: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build a JSON-RPC error response."""
    error: Dict[str, Any] = {"code": int(code), "message": str(message)}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def _server_version() -> str:
    """Return the build version reported in ``serverInfo``."""
    try:
        from codx.junior.version import build_info

        return str(build_info().get("version") or "0.0.0")
    except Exception:  # pragma: no cover - version is informational
        return "0.0.0"


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


def open_session(existing: str = "") -> str:
    """Register and return an MCP session id."""
    session_id = str(existing or "").strip() or uuid.uuid4().hex
    now = time.time()
    with _sessions_lock:
        if len(_sessions) > 5000:
            expired = [
                key for key, seen in _sessions.items()
                if now - seen > SESSION_TTL_SECONDS
            ]
            for key in expired:
                _sessions.pop(key, None)
        _sessions[session_id] = now
    return session_id


def touch_session(session_id: str) -> None:
    """
    Refresh a session id, registering it when the worker has never seen it.

    Multi-worker deployments are why an unknown id is accepted instead of
    answered with 404: the credential, not the session id, is the security
    boundary.
    """
    text = str(session_id or "").strip()
    if not text:
        return
    with _sessions_lock:
        _sessions[text] = time.time()


def close_session(session_id: str) -> None:
    """Forget one session id."""
    with _sessions_lock:
        _sessions.pop(str(session_id or "").strip(), None)


# ---------------------------------------------------------------------------
# MCP methods
# ---------------------------------------------------------------------------


def _negotiate_protocol(params: Dict[str, Any]) -> str:
    """Return the protocol version to answer with."""
    requested = str(params.get("protocolVersion") or "").strip()
    if requested in SUPPORTED_PROTOCOL_VERSIONS:
        return requested
    return DEFAULT_PROTOCOL_VERSION


def _initialize_result(
    principal: auth.McpPrincipal, params: Dict[str, Any]
) -> Dict[str, Any]:
    """Build the ``initialize`` result."""
    return {
        "protocolVersion": _negotiate_protocol(params),
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": SERVER_NAME, "version": _server_version()},
        "instructions": _INSTRUCTIONS,
    }


async def _tools_call(
    principal: auth.McpPrincipal, params: Dict[str, Any]
) -> Dict[str, Any]:
    """Execute ``tools/call`` and turn authorization/validation into tool errors."""
    name = str(params.get("name") or "").strip()
    if not name:
        raise McpProtocolError(INVALID_PARAMS, "tools/call requires 'name'")
    arguments = params.get("arguments")
    try:
        result = await tools.call_tool(principal, name, arguments)
    except McpProtocolError:
        # Unknown tool / malformed arguments are JSON-RPC errors, not a tool
        # result: the request itself is invalid.
        raise
    except McpToolError as ex:
        logger.info(
            "MCP tool denied/failed user=%s tool=%s code=%s: %s",
            principal.username or "(global)",
            name,
            ex.code,
            ex.message,
        )
        return tools.ToolResult(
            text=f"{ex.message} (code: {ex.code})", is_error=True
        ).as_mcp_result()
    except Exception as ex:
        logger.exception("MCP tool '%s' crashed: %s", name, ex)
        return tools.ToolResult(
            text=f"The tool '{name}' failed: {ex}", is_error=True
        ).as_mcp_result()

    logger.info(
        "MCP tool call user=%s credential=%s tool=%s error=%s",
        principal.username or "(global)",
        principal.credential,
        name,
        bool(result.is_error),
    )
    return result.as_mcp_result()


async def handle_message(
    principal: auth.McpPrincipal,
    message: Any,
    *,
    session_id: str = "",
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """
    Handle one JSON-RPC message.

    Returns:
        ``(response, initialized)``. ``response`` is ``None`` for a
        notification; ``initialized`` tells the HTTP layer to return the
        negotiated session id.
    """
    if not isinstance(message, dict):
        return _error(None, INVALID_REQUEST, "Each JSON-RPC message must be an object"), False
    if message.get("jsonrpc") != "2.0":
        return _error(
            message.get("id"), INVALID_REQUEST, "jsonrpc must be '2.0'"
        ), False

    request_id = message.get("id", _NO_ID)
    is_notification = request_id is _NO_ID
    if not is_notification and not (
        request_id is None or isinstance(request_id, (str, int, float))
    ):
        return _error(None, INVALID_REQUEST, "id must be a string, number or null"), False
    method = str(message.get("method") or "").strip()
    if not method:
        if is_notification:
            return None, False
        return _error(request_id, INVALID_REQUEST, "method is required"), False
    params = message.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        if is_notification:
            return None, False
        return _error(request_id, INVALID_PARAMS, "'params' must be an object"), False

    initialized = False
    try:
        if method == "initialize":
            result = _initialize_result(principal, params)
            initialized = True
        elif method in ("notifications/initialized", "notifications/cancelled"):
            return None, False
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = tools.tools_list_payload(principal)
        elif method == "tools/call":
            result = await _tools_call(principal, params)
        elif method in ("resources/list", "resources/templates/list", "prompts/list"):
            raise McpProtocolError(
                METHOD_NOT_FOUND, f"Method not found: {method} (tools only)"
            )
        else:
            raise McpProtocolError(METHOD_NOT_FOUND, f"Method not found: {method}")
    except McpProtocolError as ex:
        if is_notification:
            return None, False
        return _error(request_id, ex.code, ex.message, ex.data), False
    except Exception as ex:
        logger.exception("MCP request '%s' failed: %s", method, ex)
        if is_notification:
            return None, False
        return _error(request_id, INTERNAL_ERROR, f"Internal error: {ex}"), False

    if is_notification:
        return None, initialized
    return _result(request_id, result), initialized


async def handle_payload(
    principal: auth.McpPrincipal,
    payload: Any,
    *,
    session_id: str = "",
) -> Tuple[int, Dict[str, str], Optional[Any]]:
    """
    Handle a POST body (one message or a batch).

    Returns:
        ``(status_code, headers, body)``. ``body`` is ``None`` for a
        notification-only request (HTTP 202).
    """
    if isinstance(payload, list):
        if not payload:
            return 400, {}, _error(None, INVALID_REQUEST, "Empty batch")
        responses: List[Dict[str, Any]] = []
        initialized = False
        for message in payload:
            response, message_initialized = await handle_message(
                principal, message, session_id=session_id
            )
            initialized = initialized or message_initialized
            if response is not None:
                responses.append(response)
        headers: Dict[str, str] = {}
        if initialized:
            headers[SESSION_HEADER] = open_session(session_id)
        if not responses:
            return 202, headers, None
        return 200, headers, responses

    response, initialized = await handle_message(
        principal, payload, session_id=session_id
    )
    headers = {}
    if initialized:
        headers[SESSION_HEADER] = open_session(session_id)
    if response is None:
        return 202, headers, None
    return 200, headers, response


# ---------------------------------------------------------------------------
# HTTP surface
# ---------------------------------------------------------------------------


def _json_response(
    status_code: int, content: Any, headers: Optional[Dict[str, str]] = None
) -> Response:
    """Build a JSON response with the MCP headers."""
    return JSONResponse(
        status_code=int(status_code),
        content=content,
        headers=headers or {},
    )


async def process_http_post(request: Request) -> Response:
    """Handle ``POST /api/mcp`` (the JSON-RPC streamable-HTTP endpoint)."""
    principal = auth.resolve_principal(request)

    content_type = str(request.headers.get("content-type") or "").lower()
    if "json" not in content_type:
        return _json_response(
            415,
            _error(
                None,
                INVALID_REQUEST,
                "Content-Type must be application/json",
            ),
        )

    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        return _json_response(
            413,
            _error(None, INVALID_REQUEST, "MCP request body is too large"),
        )
    if not body.strip():
        return _json_response(
            400, _error(None, PARSE_ERROR, "Empty request body")
        )
    try:
        payload = json.loads(body)
    except ValueError as ex:
        return _json_response(
            400, _error(None, PARSE_ERROR, f"Invalid JSON: {ex}")
        )

    session_id = str(request.headers.get(SESSION_HEADER) or "").strip()
    if session_id:
        touch_session(session_id)

    status_code, headers, response = await handle_payload(
        principal, payload, session_id=session_id
    )
    if response is None:
        return Response(status_code=status_code, headers=headers)
    return _json_response(status_code, response, headers=headers)


async def process_http_delete(request: Request) -> Response:
    """Handle ``DELETE /api/mcp`` (session termination)."""
    auth.resolve_principal(request)
    close_session(str(request.headers.get(SESSION_HEADER) or ""))
    return Response(status_code=204)


def process_http_get() -> Response:
    """Handle ``GET /api/mcp`` (no server-initiated stream is offered)."""
    return _json_response(
        405,
        _error(
            None,
            INVALID_REQUEST,
            "This MCP server does not offer a server-initiated SSE stream; "
            "POST JSON-RPC messages to this URL.",
        ),
        headers={"Allow": "POST, DELETE"},
    )


def info_payload(principal: auth.McpPrincipal) -> Dict[str, Any]:
    """Return the human/UI-facing description of the MCP server."""
    project = None
    if principal.project_id:
        for candidate in auth.accessible_projects(principal):
            if str(getattr(candidate, "project_id", "")) == principal.project_id:
                project = auth.project_summary(
                    candidate, auth.project_permission(principal, candidate)
                )
                break
    return {
        "server": {"name": SERVER_NAME, "version": _server_version()},
        "protocol_versions": list(SUPPORTED_PROTOCOL_VERSIONS),
        "endpoint": "/api/mcp",
        "credential": principal.credential,
        "user": principal.username or None,
        "bound_project_id": principal.project_id or None,
        "bound_project": project,
        "tools": [tool.as_mcp_tool() for tool in tools.visible_tools(principal)],
    }


# Made with ❤️ by codx-junior
