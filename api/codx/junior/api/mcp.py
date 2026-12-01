"""
MCP API: connections (client side) and the codx-junior MCP server.

Project settings own the persistent ``mcp_servers`` list; the connection routes
are the operational surface used while installing and validating an external
connection:

* list the discovered tools and the last error of every active server,
* test a connection before saving it,
* force a rediscovery after the server or its credentials change.

The same router exposes codx-junior **as** an MCP server (``/api/mcp``). The
implementation lives in :mod:`codx.junior.mcp_server`; these routes stay thin so
the API can import the server lazily, only when an MCP request arrives.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from codx.junior.api import get_current_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["mcp"])


# ---------------------------------------------------------------------------
# codx-junior as an MCP server (inverse direction)
# ---------------------------------------------------------------------------


@router.post("/mcp", summary="MCP streamable-HTTP endpoint")
async def mcp_streamable_http(request: Request):
    """
    Accept one JSON-RPC message (or batch) from an MCP client.

    Authentication is the normal codx-junior credential (session JWT, workspace
    token or a personal access token with ``api:read``/``api:write``). Every
    tool runs as that identity, with its project permissions.
    """
    from codx.junior.mcp_server.server import process_http_post

    return await process_http_post(request)


@router.get("/mcp", summary="MCP transport capabilities")
def mcp_streamable_http_get():
    """
    Return 405 for GET: this server does not offer a server-initiated stream.

    The MCP streamable-HTTP spec explicitly allows a 405 here; clients use POST
    for every message and DELETE to end the session.
    """
    from codx.junior.mcp_server.server import process_http_get

    return process_http_get()


@router.delete("/mcp", summary="Close an MCP session")
async def mcp_streamable_http_delete(request: Request):
    """Terminate the session id sent in ``Mcp-Session-Id`` (idempotent)."""
    from codx.junior.mcp_server.server import process_http_delete

    return await process_http_delete(request)


@router.get("/mcp/info", summary="codx-junior MCP server metadata")
def mcp_server_info(request: Request) -> Dict[str, Any]:
    """
    Describe the MCP server and the tools the caller's credential can use.

    This is the discovery endpoint for the UI and for a quick connection test;
    the MCP protocol itself uses ``initialize`` + ``tools/list``.
    """
    from codx.junior.mcp_server import auth, server

    principal = auth.resolve_principal(request)
    return server.info_payload(principal)


class McpTestRequest(BaseModel):
    """A connection to probe before it is saved."""

    name: str = Field(default="mcp", description="Display name of the server")
    url: str = Field(description="Streamable HTTP MCP endpoint")
    api_key: str = Field(default="", description="Optional Bearer token")
    transport: str = Field(default="http", description="http (streamable HTTP)")
    headers: Dict[str, str] = Field(
        default_factory=dict, description="Extra HTTP headers"
    )
    timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    protocol_version: str = Field(default="2025-03-26")
    tool_allowlist: List[str] = Field(default_factory=list)


def _settings(request: Request) -> Any:
    """Return the project settings of the request session."""
    session = get_current_session(request)
    settings = getattr(session, "settings", None)
    if settings is None:
        raise HTTPException(
            status_code=400,
            detail="No project in the request: pass the codx_path of a project.",
        )
    return settings


def _server(settings: Any, name: str) -> Any:
    """Resolve one configured active server by name."""
    getter = getattr(settings, "get_mcp_server_by_name", None)
    server = getter(name) if callable(getter) else None
    if server is None:
        raise HTTPException(
            status_code=404, detail=f"MCP server '{name}' is not configured"
        )
    return server


@router.get("/mcp/servers", summary="MCP servers and their discovered tools")
def list_mcp_servers(request: Request) -> List[Dict[str, Any]]:
    """Return every active MCP server with its tools and last error."""
    from codx.junior.mcp.registry import McpRegistry

    return McpRegistry.server_report(_settings(request))


@router.get("/mcp/tools", summary="MCP tool names granted to profiles")
def list_mcp_tools(request: Request) -> Dict[str, Any]:
    """Return the namespaced names a profile can grant."""
    from codx.junior.mcp.registry import McpRegistry

    names = McpRegistry.tool_names(_settings(request))
    return {"tools": names, "count": len(names)}


@router.post("/mcp/servers/{name}/refresh", summary="Rediscover an MCP server")
def refresh_mcp_server(name: str, request: Request) -> Dict[str, Any]:
    """Force tool discovery and return the server report."""
    from codx.junior.mcp.registry import McpRegistry

    settings = _settings(request)
    _server(settings, name)
    McpRegistry.invalidate(settings)
    report = McpRegistry.server_report(settings, refresh=True)
    return next(
        (entry for entry in report if entry.get("name") == name),
        {"name": name, "tools": [], "error": "server is not active"},
    )


@router.post("/mcp/test", summary="Test an MCP connection")
def test_mcp_connection(payload: McpTestRequest, request: Request) -> Dict[str, Any]:
    """
    Initialize a connection and list its tools without saving it.

    This is the "does my CRM MCP work?" button: it validates the URL, auth and
    protocol before the server is added to the project settings.
    """
    from codx.junior.mcp.client import McpError, McpHTTPClient
    from codx.junior.mcp.registry import mcp_tool_name

    _settings(request)  # require a project session
    try:
        with McpHTTPClient(
            payload.url,
            api_key=payload.api_key,
            headers=payload.headers,
            timeout_seconds=payload.timeout_seconds,
            protocol_version=payload.protocol_version,
            transport=payload.transport,
        ) as client:
            result = client.probe()
    except McpError as ex:
        raise HTTPException(status_code=502, detail=str(ex))
    except Exception as ex:  # pragma: no cover - defensive
        raise HTTPException(status_code=502, detail=f"MCP test failed: {ex}")

    allowlist = {str(name) for name in payload.tool_allowlist if str(name).strip()}
    tools = [
        tool
        for tool in result.get("tools") or []
        if not allowlist or str(tool.get("name")) in allowlist
    ]
    return {
        "ok": True,
        "server": result.get("server") or {},
        "protocol_version": result.get("protocol_version") or "",
        "tools": [
            {
                "name": str(tool.get("name") or ""),
                "exposed_name": mcp_tool_name(payload.name, str(tool.get("name") or "")),
                "description": str(tool.get("description") or ""),
            }
            for tool in tools
        ],
    }


# Made with ❤️ by codx-junior
