"""
Loopback client used by codx-junior agents to call their own MCP server.

A profile automating codx-junior should go through the same public MCP surface
an external app uses, not a private shortcut. The ``codx_api`` tool therefore
mints a short-lived delegation token for the current turn and POSTs it to
``/api/mcp`` on the loopback interface.

The HTTP hop is preferred because it exercises exactly the real contract
(authentication, JSON-RPC, tool dispatch, project authorization). When the API
is not reachable from the process that runs the agent (an unusual embedding, a
unit test), the caller may fall back to the in-process dispatcher; the fallback
builds the same principal from the already-authenticated turn, so it cannot
grant more than the HTTP path would.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

from codx.junior.mcp.client import McpHTTPClient

logger = logging.getLogger(__name__)

#: Full URL override for the loopback MCP endpoint.
ENV_MCP_URL = "CODX_JUNIOR_MCP_URL"

#: API port used to build the loopback URL when no explicit URL is configured.
ENV_API_PORT = "CODX_JUNIOR_API_PORT"
DEFAULT_API_PORT = 19980
MCP_PATH = "/api/mcp"

#: A tool call is a board write, not a model turn: a minute is plenty.
DEFAULT_TIMEOUT_SECONDS = 60.0


def mcp_server_url() -> str:
    """
    Return the URL the agent uses to reach the local MCP server.

    ``CODX_JUNIOR_MCP_URL`` wins (useful behind a proxy or in a test harness);
    otherwise the API loopback port is used. ``127.0.0.1`` is deliberate: the
    agent runs on the API host, and the public ingress may not route back.
    """
    configured = str(os.environ.get(ENV_MCP_URL) or "").strip()
    if configured:
        return configured.rstrip("/")
    port = str(os.environ.get(ENV_API_PORT) or "").strip() or str(DEFAULT_API_PORT)
    return f"http://127.0.0.1:{port}{MCP_PATH}"


def call_tool(
    token: str,
    name: str,
    arguments: Optional[Dict[str, Any]] = None,
    *,
    url: Optional[str] = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> str:
    """
    Call one MCP tool over the loopback HTTP endpoint and return its text.

    Args:
        token: Delegation token minted for this turn.
        name: MCP tool name (``codx_create_board``...).
        arguments: Tool arguments.
        url: Override the endpoint (tests).
        timeout_seconds: Per-request timeout.

    Returns:
        The tool text result.

    Raises:
        McpError: When the server cannot be reached or rejects the request.
    """
    result = call_tool_result(
        token,
        name,
        arguments,
        url=url,
        timeout_seconds=timeout_seconds,
    )
    return render_result(name, result)


def call_tool_result(
    token: str,
    name: str,
    arguments: Optional[Dict[str, Any]] = None,
    *,
    url: Optional[str] = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """
    Call one MCP tool and return the raw ``tools/call`` result.

    Raises:
        McpError: When the server cannot be reached or rejects the request.
    """
    endpoint = str(url or mcp_server_url()).strip()
    with McpHTTPClient(
        endpoint,
        api_key=str(token or ""),
        timeout_seconds=timeout_seconds,
    ) as client:
        client.initialize()
        return client.call_tool_result(name, arguments or {})


def render_result(
    name: str, result: Dict[str, Any], *, include_structured: bool = True
) -> str:
    """
    Render an MCP ``tools/call`` result as text.

    Lifted out of :class:`codx.junior.mcp.client.McpHTTPClient` so the internal
    tool can inspect ``isError`` and still keep the server's explanation.

    Args:
        name: Tool name (used in the fallback text only).
        result: Raw ``tools/call`` result.
        include_structured: Append ``structuredContent`` to the text. The
            internal tool sets it to ``False`` so the user-facing response is
            the clean Markdown block; the model still receives the JSON
            separately.
    """
    chunks: List[str] = []
    content = result.get("content")
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            text = block.get("text")
            if text:
                chunks.append(str(text))
            elif block.get("type") == "image":
                chunks.append("[image content omitted]")
            elif block.get("type") == "resource":
                resource = block.get("resource") or {}
                chunks.append(str(resource.get("text") or "[resource]"))
    structured = result.get("structuredContent")
    if include_structured and structured is not None:
        chunks.append(
            structured
            if isinstance(structured, str)
            else json.dumps(structured, ensure_ascii=False)
        )
    if not chunks:
        chunks.append(json.dumps(result, ensure_ascii=False))
    return "\n".join(chunks)


# Made with ❤️ by codx-junior
