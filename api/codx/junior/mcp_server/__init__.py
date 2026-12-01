"""
codx-junior as an MCP **server**.

This package exposes codx-junior's control plane (projects, boards, columns,
tasks and profiles) through the Model Context Protocol, with per-request
authentication and the invoking user's permissions. It is the inverse of
:mod:`codx.junior.mcp`, which lets codx-junior consume external MCP servers.

Modules
-------
* :mod:`codx.junior.mcp_server.auth` — credentials (PAT, delegation, session)
  and project authorization.
* :mod:`codx.junior.mcp_server.tools` — the typed tool catalogue and the
  board/task operations.
* :mod:`codx.junior.mcp_server.server` — the streamable-HTTP JSON-RPC
  transport (``POST/GET/DELETE /api/mcp``).
* :mod:`codx.junior.mcp_server.client` — loopback client used by the
  ``codx_api`` agent tool.

The HTTP routes live in :mod:`codx.junior.api.mcp`; the agent tool in
:mod:`codx.junior.tools.codx_api_tool`.

Made with ❤️ by codx-junior
"""

#: Name advertised in the MCP ``initialize`` result.
SERVER_NAME = "codx-junior"

__all__ = ["SERVER_NAME"]
