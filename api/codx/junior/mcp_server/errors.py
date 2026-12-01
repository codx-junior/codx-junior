"""
Errors shared by the codx-junior MCP server.

The MCP transport is JSON-RPC 2.0: protocol problems are JSON-RPC errors,
while a tool that cannot do its job (permission denied, missing project,
invalid arguments) is a normal ``tools/call`` result with ``isError: true`` so
the calling model can read the reason and correct itself.

Made with ❤️ by codx-junior
"""

from __future__ import annotations


class McpToolError(Exception):
    """A tool call that failed for a reason the caller can act on."""

    def __init__(self, message: str, *, code: str = "tool_error", status: int = 400):
        super().__init__(str(message))
        self.message = str(message)
        self.code = str(code or "tool_error")
        self.status = int(status or 400)


class McpProtocolError(Exception):
    """A JSON-RPC request that cannot be processed as sent."""

    def __init__(self, code: int, message: str, data: object = None):
        super().__init__(str(message))
        self.code = int(code)
        self.message = str(message)
        self.data = data


# Made with ❤️ by codx-junior
