"""
Tool catalogue of the codx-junior MCP server.

The server exposes codx-junior's own control plane as typed MCP tools: projects,
boards, columns, tasks and profiles. Every tool goes through
:mod:`codx.junior.mcp_server.auth`, so the identity that invoked the MCP request
is the identity the operation runs as.

Board/task writes intentionally delegate to the same
:func:`codx.junior.tools.project_manager_tools.project_manager` used by the
agents. There is one implementation of "create a board with these columns",
not a second one that drifts.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import inspect
import json
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Union

from codx.junior.mcp_server.auth import (
    McpPrincipal,
    accessible_projects,
    project_permission,
    project_summary,
    require_scope,
    resolve_project,
)
from codx.junior.mcp_server.errors import McpProtocolError, McpToolError
from codx.junior.security.pat import SCOPE_API_READ, SCOPE_API_WRITE

logger = logging.getLogger(__name__)

#: Hard limit for one text argument (a task description is the biggest one).
MAX_TEXT_CHARS = 30_000

#: Hard limit for a list argument (columns, profiles, tags, assignees).
MAX_LIST_ITEMS = 200

#: Fields returned by ``codx_list_profiles``; prompts and knowledge files are
#: never exposed.
PROFILE_FIELDS = ("name", "description", "category", "tags")


# ---------------------------------------------------------------------------
# Results and tool specifications
# ---------------------------------------------------------------------------


@dataclass
class ToolResult:
    """A finished ``tools/call`` result."""

    text: str = ""
    structured: Optional[Dict[str, Any]] = None
    is_error: bool = False

    def as_mcp_result(self) -> Dict[str, Any]:
        """Return the MCP ``tools/call`` result object."""
        text = str(self.text or "").strip()
        if not text:
            text = (
                json.dumps(self.structured, ensure_ascii=False, indent=2)
                if self.structured is not None
                else "Done."
            )
        result: Dict[str, Any] = {
            "content": [{"type": "text", "text": text}],
            "isError": bool(self.is_error),
        }
        if isinstance(self.structured, dict):
            result["structuredContent"] = self.structured
        return result


ToolHandler = Callable[[McpPrincipal, Dict[str, Any]], Union[ToolResult, Awaitable[ToolResult]]]


@dataclass(frozen=True)
class McpToolSpec:
    """One advertised MCP tool."""

    name: str
    title: str
    description: str
    input_schema: Dict[str, Any]
    access: str
    handler: ToolHandler
    destructive: bool = False

    @property
    def scope(self) -> str:
        """PAT scope required to call this tool."""
        return SCOPE_API_WRITE if self.access == "write" else SCOPE_API_READ

    def as_mcp_tool(self) -> Dict[str, Any]:
        """Return the MCP ``tools/list`` entry."""
        read_only = self.access != "write"
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {
                "readOnlyHint": read_only,
                "destructiveHint": bool(self.destructive),
                "idempotentHint": read_only,
                "openWorldHint": False,
            },
        }


# ---------------------------------------------------------------------------
# Argument helpers
# ---------------------------------------------------------------------------


def _schema(
    properties: Dict[str, Any], required: Sequence[str] = ()
) -> Dict[str, Any]:
    """Build a JSON Schema object with no unknown properties."""
    return {
        "type": "object",
        "properties": properties,
        "required": [name for name in required if name],
        "additionalProperties": False,
    }


def _project_property() -> Dict[str, Any]:
    """The shared ``project_id`` argument description."""
    return {
        "type": "string",
        "description": (
            "Project id or name. Optional when the credential is bound to a "
            "project or the user can access exactly one."
        ),
    }


def _require_text(arguments: Dict[str, Any], name: str) -> str:
    """Return a required non-empty string argument."""
    value = arguments.get(name)
    text = str(value or "").strip()
    if not text:
        raise McpToolError(f"'{name}' is required.", code="invalid_arguments")
    if len(text) > MAX_TEXT_CHARS:
        raise McpToolError(
            f"'{name}' is longer than {MAX_TEXT_CHARS} characters.",
            code="invalid_arguments",
        )
    return text


def _optional_text(arguments: Dict[str, Any], name: str) -> Optional[str]:
    """Return an optional string argument (``None`` when absent)."""
    if name not in arguments or arguments.get(name) is None:
        return None
    text = str(arguments.get(name)).strip()
    if len(text) > MAX_TEXT_CHARS:
        raise McpToolError(
            f"'{name}' is longer than {MAX_TEXT_CHARS} characters.",
            code="invalid_arguments",
        )
    return text


def _optional_list(arguments: Dict[str, Any], name: str) -> Optional[List[str]]:
    """Return an optional list of strings (accepts a comma separated string)."""
    if name not in arguments or arguments.get(name) is None:
        return None
    value = arguments.get(name)
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",")]
    if not isinstance(value, (list, tuple)):
        raise McpToolError(
            f"'{name}' must be a list of strings.", code="invalid_arguments"
        )
    result: List[str] = []
    for item in value:
        text = str(item or "").strip()
        if text and text not in result:
            result.append(text[:MAX_TEXT_CHARS])
    if len(result) > MAX_LIST_ITEMS:
        raise McpToolError(
            f"'{name}' accepts at most {MAX_LIST_ITEMS} items.",
            code="invalid_arguments",
        )
    return result


def _optional_bool(arguments: Dict[str, Any], name: str, default: bool = False) -> bool:
    """Return an optional boolean argument (tolerates ``"true"``/``"1"``)."""
    if name not in arguments or arguments.get(name) is None:
        return default
    value = arguments.get(name)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _optional_int(
    arguments: Dict[str, Any], name: str, default: Optional[int] = None
) -> Optional[int]:
    """Return an optional integer argument (tolerates numeric strings)."""
    if name not in arguments or arguments.get(name) is None:
        return default
    value = arguments.get(name)
    try:
        return int(value)
    except (TypeError, ValueError) as ex:
        raise McpToolError(
            f"'{name}' must be an integer.", code="invalid_arguments"
        ) from ex


# ---------------------------------------------------------------------------
# Project / board helpers
# ---------------------------------------------------------------------------


def _chat_manager(project: Any):
    """Build a fresh ChatManager for *project* (no cross-call state)."""
    from codx.junior.chat_manager import ChatManager

    return ChatManager(settings=project)


def _kanban(project: Any) -> Dict[str, Any]:
    """Load the project's kanban catalogue, tolerating an empty/missing file."""
    try:
        kanban = _chat_manager(project).load_kanban()
    except Exception as ex:
        raise McpToolError(
            f"Cannot read the boards of this project: {ex}",
            code="project_read_failed",
            status=500,
        ) from ex
    return kanban if isinstance(kanban, dict) else {}


def _board_entries(kanban: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return the raw board entries of a kanban document."""
    boards = kanban.get("boards") if isinstance(kanban, dict) else None
    if isinstance(boards, dict):
        return [entry for entry in boards.values() if isinstance(entry, dict)]
    if isinstance(boards, list):
        return [entry for entry in boards if isinstance(entry, dict)]
    return []


def _board_payload(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Return the MCP representation of one board."""
    raw_columns = entry.get("columns") or []
    columns: List[Dict[str, Any]] = []
    for column in raw_columns:
        if isinstance(column, dict):
            columns.append({
                "title": str(column.get("title") or column.get("name") or ""),
                "folder": str(column.get("folder") or ""),
                "status": str(column.get("status") or ""),
                "color": str(column.get("color") or ""),
                "order": column.get("order"),
            })
        elif str(column or "").strip():
            columns.append({"title": str(column), "folder": "", "status": "", "color": ""})
    return {
        "id": str(entry.get("id") or ""),
        "title": str(entry.get("title") or entry.get("name") or ""),
        "description": str(entry.get("description") or ""),
        "type": str(entry.get("type") or "kanban"),
        "parent_id": entry.get("parent_id"),
        "flow": str(entry.get("flow") or ""),
        "responsible_kind": str(entry.get("responsible_kind") or ""),
        "responsible_name": str(entry.get("responsible_name") or ""),
        "columns": columns,
    }


def _boards_payload(project: Any) -> List[Dict[str, Any]]:
    """Return every board of *project* in MCP shape."""
    return [
        _board_payload(entry)
        for entry in _board_entries(_kanban(project))
        if str(entry.get("title") or entry.get("name") or "").strip()
    ]


def _find_board(project: Any, wanted: str) -> Dict[str, Any]:
    """Find one board by title or id (case-insensitive)."""
    text = str(wanted or "").strip().lower()
    boards = _boards_payload(project)
    for board in boards:
        if text in {board["title"].lower(), board["id"].lower()}:
            return board
    names = ", ".join(board["title"] for board in boards) or "none"
    raise McpToolError(
        f"Board '{wanted}' does not exist. Available boards: {names}.",
        code="board_not_found",
        status=404,
    )


def _boards_markdown(project: Any, boards: List[Dict[str, Any]]) -> str:
    """Render the board list as Markdown."""
    if not boards:
        return (
            f"Project **{project.project_name}** has no boards yet. "
            "Create one with `codx_create_board`."
        )
    lines = ["**Board** | **Columns**", "---|---"]
    for board in boards:
        columns = ", ".join(
            column["title"] for column in board["columns"] if column["title"]
        ) or "-"
        lines.append(f"`{board['title']}` | {columns}")
    return "\n".join(lines)


class _ProjectToolSession:
    """
    Minimal session shape expected by ``project_manager``.

    The agent tool uses a full ``CODXJuniorSession``. For an MCP call we only
    need the project, the acting user and a chat manager; building the whole
    engine here would add cost for no behaviour.
    """

    def __init__(self, project: Any, principal: McpPrincipal):
        self.settings = project
        self.user = principal.user
        # A board/task change made from an external MCP client should reach the
        # UI like a change made by an agent. The event manager is best effort:
        # in a worker process it cannot reach the API's Socket.IO server, and
        # that must never fail the MCP call.
        try:
            from codx.junior.events.event_manager import EventManager

            self.event_manager = EventManager(codx_path=project.codx_path)
        except Exception:  # pragma: no cover - notification is optional
            self.event_manager = None
        self._current_chat = None

    def get_chat_manager(self):
        """Return a fresh chat manager for the project."""
        return _chat_manager(self.settings)


def _project_manager_result(response: Any) -> ToolResult:
    """Translate ``project_manager``'s dual response into an MCP result."""
    user_response = str(getattr(response, "user_response", "") or "")
    llm_response = str(getattr(response, "llm_response", "") or "")
    failed = user_response.lstrip().startswith("❌") or (
        llm_response.startswith("project_manager action") and " failed:" in llm_response
    )
    structured: Optional[Dict[str, Any]] = None
    if not failed:
        try:
            parsed = json.loads(llm_response)
            if isinstance(parsed, dict):
                structured = parsed
        except (TypeError, ValueError):
            structured = None
    if failed:
        return ToolResult(
            text=user_response or llm_response or "The operation failed.",
            is_error=True,
        )
    return ToolResult(
        text=user_response or llm_response,
        structured=structured,
    )


async def _call_project_manager(
    project: Any, principal: McpPrincipal, **params: Any
) -> ToolResult:
    """Run one ``project_manager`` action as the MCP principal."""
    from codx.junior.tools.project_manager_tools import project_manager

    response = await project_manager(
        session=_ProjectToolSession(project, principal),
        settings=project,
        **params,
    )
    return _project_manager_result(response)


def _project_payload(principal: McpPrincipal, project: Any) -> Dict[str, Any]:
    """Return the project header used by most tool results."""
    return project_summary(project, project_permission(principal, project))


# ---------------------------------------------------------------------------
# Read tools
# ---------------------------------------------------------------------------


def _whoami(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Return the identity and the projects the credential can reach."""
    projects: List[Dict[str, Any]] = []
    for project in accessible_projects(principal):
        projects.append(
            project_summary(project, project_permission(principal, project))
        )
    user = principal.user
    payload = {
        "username": principal.username or None,
        "role": str(getattr(user, "role", "") or "") if user is not None else "token",
        "email": str(getattr(user, "email", "") or "") if user is not None else "",
        "credential": principal.credential,
        "scopes": list(principal.pat.scopes) if principal.pat is not None else [],
        "bound_project_id": principal.project_id or None,
        "chat_id": principal.chat_id or None,
        "projects": projects,
    }
    lines = [
        f"**User:** `{principal.username or '(global token)'}`",
        f"**Credential:** {principal.credential}",
        f"**Projects:** {len(projects)}",
    ]
    if principal.pat is not None:
        lines.append(f"**Scopes:** {', '.join(principal.pat.scopes) or '-'}")
    return ToolResult(text="\n".join(lines), structured=payload)


def _list_projects(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """List the projects this credential can access."""
    projects = [
        project_summary(project, project_permission(principal, project))
        for project in accessible_projects(principal)
    ]
    payload = {"count": len(projects), "projects": projects}
    if not projects:
        text = "No project is accessible with this credential."
    else:
        lines = ["**Project** | **Permissions**", "---|---"]
        for project in projects:
            lines.append(
                f"`{project['project_name']}` ({project['project_id']}) | "
                f"{project.get('permissions') or '-'}"
            )
        text = "\n".join(lines)
    return ToolResult(text=text, structured=payload)


def _list_profiles(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """List the agent profiles of a project (no prompts or knowledge files)."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    from codx.junior.profiles.profile_manager import ProfileManager

    try:
        profiles = ProfileManager(settings=project).list_all_profiles()
    except Exception as ex:
        raise McpToolError(
            f"Cannot list the profiles of this project: {ex}",
            code="profile_read_failed",
            status=500,
        ) from ex

    entries: List[Dict[str, Any]] = []
    for profile in profiles:
        entry = {
            "name": str(getattr(profile, "name", "") or ""),
            "description": str(getattr(profile, "description", "") or ""),
            "category": str(getattr(profile, "category", "") or ""),
            "tags": [str(tag) for tag in (getattr(profile, "tags", None) or [])],
            "api_active": bool(
                getattr(getattr(profile, "api_settings", None), "active", False)
            ),
        }
        entries.append(entry)
    entries.sort(key=lambda entry: entry["name"].lower())
    payload = {
        "project": _project_payload(principal, project),
        "count": len(entries),
        "profiles": entries,
    }
    lines = ["**Profile** | **Description**", "---|---"]
    for entry in entries:
        description = entry["description"].replace("|", "/")[:160] or "-"
        lines.append(f"`{entry['name']}` | {description}")
    return ToolResult(text="\n".join(lines), structured=payload)


def _list_boards(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """List the boards, columns and ids of a project."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    boards = _boards_payload(project)
    try:
        from codx.junior.planning_manager import STATUS_ORDER

        states = list(STATUS_ORDER)
    except Exception:  # pragma: no cover - planning module is optional here
        states = []
    payload = {
        "project": _project_payload(principal, project),
        "count": len(boards),
        "boards": boards,
        "states": states,
    }
    text = _boards_markdown(project, boards)
    if states:
        text += f"\n\n**Valid task states:** {', '.join(states)}"
    return ToolResult(text=text, structured=payload)


def _get_board(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Return one board with its columns."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    board = _find_board(project, _require_text(arguments, "board"))
    payload = {
        "project": _project_payload(principal, project),
        "board": board,
    }
    columns = ", ".join(column["title"] for column in board["columns"]) or "-"
    text = f"**{board['title']}** (`{board['id']}`)\n- Columns: {columns}"
    if board["description"]:
        text += f"\n- Description: {board['description']}"
    return ToolResult(text=text, structured=payload)


async def _list_tasks(
    principal: McpPrincipal, arguments: Dict[str, Any]
) -> ToolResult:
    """List/filter the tasks of a project."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    params: Dict[str, Any] = {"action": "list_tasks"}
    for name in ("board", "column", "status", "query"):
        value = _optional_text(arguments, name)
        if value is not None:
            params[name] = value
    limit = _optional_int(arguments, "limit")
    if limit is not None:
        params["limit"] = max(1, min(limit, 500))
    params["include_archived"] = _optional_bool(arguments, "include_archived", False)
    return await _call_project_manager(project, principal, **params)


async def _get_task(
    principal: McpPrincipal, arguments: Dict[str, Any]
) -> ToolResult:
    """Read one task (status, location and conversation)."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    return await _call_project_manager(
        project,
        principal,
        action="get_task",
        chat_id=_require_text(arguments, "task_id"),
    )


# ---------------------------------------------------------------------------
# Write tools
# ---------------------------------------------------------------------------


async def _create_board(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Create a board with its columns."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    params: Dict[str, Any] = {
        "action": "create_board",
        "name": _require_text(arguments, "name"),
    }
    description = _optional_text(arguments, "description")
    if description:
        params["description"] = description
    columns = _optional_list(arguments, "columns")
    if columns:
        params["columns"] = columns
    return await _call_project_manager(project, principal, **params)


async def _update_board(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Rename a board or change its description."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    params: Dict[str, Any] = {
        "action": "update_board",
        "board": _require_text(arguments, "board"),
    }
    new_name = _optional_text(arguments, "new_name")
    description = _optional_text(arguments, "description")
    if new_name is None and description is None:
        raise McpToolError(
            "Provide 'new_name' and/or 'description'.",
            code="invalid_arguments",
        )
    if new_name is not None:
        params["new_name"] = new_name
    if description is not None:
        params["description"] = description
    return await _call_project_manager(project, principal, **params)


async def _delete_board(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Delete a board (``force`` also deletes its tasks)."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    return await _call_project_manager(
        project,
        principal,
        action="delete_board",
        board=_require_text(arguments, "board"),
        force=_optional_bool(arguments, "force", False),
    )


async def _create_column(
    principal: McpPrincipal, arguments: Dict[str, Any]
) -> ToolResult:
    """Add a column to a board."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    params: Dict[str, Any] = {
        "action": "create_column",
        "board": _require_text(arguments, "board"),
        "name": _require_text(arguments, "name"),
    }
    color = _optional_text(arguments, "color")
    if color:
        params["color"] = color
    return await _call_project_manager(project, principal, **params)


async def _delete_column(
    principal: McpPrincipal, arguments: Dict[str, Any]
) -> ToolResult:
    """Remove a column from a board (``force`` moves/deletes its tasks)."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    return await _call_project_manager(
        project,
        principal,
        action="delete_column",
        board=_require_text(arguments, "board"),
        name=_require_text(arguments, "name"),
        force=_optional_bool(arguments, "force", False),
    )


async def _create_task(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Create a task on a board/column."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    params: Dict[str, Any] = {
        "action": "create_task",
        "name": _require_text(arguments, "name"),
        "description": _require_text(arguments, "description"),
    }
    for name in ("board", "column", "priority", "due_date"):
        value = _optional_text(arguments, name)
        if value:
            params[name] = value
    for name in ("profiles", "assignees", "tags"):
        value = _optional_list(arguments, name)
        if value:
            params[name] = value
    return await _call_project_manager(project, principal, **params)


async def _update_task(principal: McpPrincipal, arguments: Dict[str, Any]) -> ToolResult:
    """Update or move one task."""
    project = resolve_project(principal, str(arguments.get("project_id") or ""))
    params: Dict[str, Any] = {
        "action": "update_task",
        "chat_id": _require_text(arguments, "task_id"),
    }
    for name in ("board", "column", "status", "priority", "due_date"):
        value = _optional_text(arguments, name)
        if value:
            params[name] = value
    for name in ("profiles", "assignees", "tags"):
        value = _optional_list(arguments, name)
        if value:
            params[name] = value
    progress = _optional_int(arguments, "progress")
    if progress is not None:
        params["progress"] = progress
    if len(params) <= 2:
        raise McpToolError(
            "Nothing to update: provide at least one of board, column, status, "
            "priority, due_date, profiles, assignees, tags or progress.",
            code="invalid_arguments",
        )
    return await _call_project_manager(project, principal, **params)


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------


MCP_TOOLS: List[McpToolSpec] = [
    McpToolSpec(
        name="codx_whoami",
        title="Who am I in codx-junior",
        description=(
            "Return the codx-junior identity behind this MCP credential: user, "
            "role, credential type, scopes and the projects it can access. Call "
            "it first when the client is unsure which project to use."
        ),
        input_schema=_schema({}),
        access="read",
        handler=_whoami,
    ),
    McpToolSpec(
        name="codx_list_projects",
        title="List codx-junior projects",
        description=(
            "List the codx-junior projects the authenticated user can access, "
            "with the effective permission on each one."
        ),
        input_schema=_schema({}),
        access="read",
        handler=_list_projects,
    ),
    McpToolSpec(
        name="codx_list_profiles",
        title="List agent profiles",
        description=(
            "List the agent profiles of a project (name, description, category "
            "and tags). Prompts and knowledge files are never exposed."
        ),
        input_schema=_schema({"project_id": _project_property()}),
        access="read",
        handler=_list_profiles,
    ),
    McpToolSpec(
        name="codx_list_boards",
        title="List boards and columns",
        description=(
            "List the boards of a project with their columns and ids, plus the "
            "valid task states. Use it before creating a task or choosing a "
            "destination column."
        ),
        input_schema=_schema({"project_id": _project_property()}),
        access="read",
        handler=_list_boards,
    ),
    McpToolSpec(
        name="codx_get_board",
        title="Read one board",
        description="Return one board of a project with its columns.",
        input_schema=_schema(
            {
                "board": {
                    "type": "string",
                    "description": "Board title or id.",
                },
                "project_id": _project_property(),
            },
            required=["board"],
        ),
        access="read",
        handler=_get_board,
    ),
    McpToolSpec(
        name="codx_create_board",
        title="Create a board",
        description=(
            "Create a board in a project with the given columns. This is the "
            "same catalogue the UI and the project_manager agent tool write: "
            "the board can receive tasks immediately."
        ),
        input_schema=_schema(
            {
                "name": {
                    "type": "string",
                    "description": "New board title.",
                },
                "description": {
                    "type": "string",
                    "description": "Optional board description.",
                },
                "columns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Column titles, in order. Defaults to a single 'tasks' "
                        "column when omitted."
                    ),
                },
                "project_id": _project_property(),
            },
            required=["name"],
        ),
        access="write",
        handler=_create_board,
    ),
    McpToolSpec(
        name="codx_update_board",
        title="Update a board",
        description=(
            "Rename a board or change its description. Renaming also moves the "
            "board folder and retargets its tasks, exactly like the UI."
        ),
        input_schema=_schema(
            {
                "board": {
                    "type": "string",
                    "description": "Current board title or id.",
                },
                "new_name": {
                    "type": "string",
                    "description": "New board title.",
                },
                "description": {
                    "type": "string",
                    "description": "New board description.",
                },
                "project_id": _project_property(),
            },
            required=["board"],
        ),
        access="write",
        handler=_update_board,
    ),
    McpToolSpec(
        name="codx_delete_board",
        title="Delete a board",
        description=(
            "Delete a board from the catalogue. Without 'force' the board must "
            "be empty; with 'force' its tasks are deleted too. This cannot be "
            "undone."
        ),
        input_schema=_schema(
            {
                "board": {
                    "type": "string",
                    "description": "Board title or id.",
                },
                "force": {
                    "type": "boolean",
                    "description": "Also delete the tasks stored on the board.",
                    "default": False,
                },
                "project_id": _project_property(),
            },
            required=["board"],
        ),
        access="write",
        handler=_delete_board,
        destructive=True,
    ),
    McpToolSpec(
        name="codx_create_column",
        title="Add a board column",
        description="Add one column to an existing board.",
        input_schema=_schema(
            {
                "board": {
                    "type": "string",
                    "description": "Board title or id.",
                },
                "name": {
                    "type": "string",
                    "description": "New column title.",
                },
                "color": {
                    "type": "string",
                    "description": "Optional CSS color for the column.",
                },
                "project_id": _project_property(),
            },
            required=["board", "name"],
        ),
        access="write",
        handler=_create_column,
    ),
    McpToolSpec(
        name="codx_delete_column",
        title="Remove a board column",
        description=(
            "Remove one column from a board. Use 'force' when the column still "
            "contains tasks; the operation is refused otherwise."
        ),
        input_schema=_schema(
            {
                "board": {
                    "type": "string",
                    "description": "Board title or id.",
                },
                "name": {
                    "type": "string",
                    "description": "Column title.",
                },
                "force": {
                    "type": "boolean",
                    "description": "Delete/move the tasks stored in the column.",
                    "default": False,
                },
                "project_id": _project_property(),
            },
            required=["board", "name"],
        ),
        access="write",
        handler=_delete_column,
        destructive=True,
    ),
    McpToolSpec(
        name="codx_list_tasks",
        title="List tasks",
        description=(
            "List the tasks of a project, optionally filtered by board, column, "
            "status or a free-text query."
        ),
        input_schema=_schema(
            {
                "board": {"type": "string", "description": "Only this board."},
                "column": {"type": "string", "description": "Only this column."},
                "status": {"type": "string", "description": "Only this task state."},
                "query": {
                    "type": "string",
                    "description": "Case-insensitive substring on name/description.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "description": "Maximum number of tasks (default 100).",
                },
                "include_archived": {
                    "type": "boolean",
                    "description": "Also include archived tasks.",
                    "default": False,
                },
                "project_id": _project_property(),
            },
        ),
        access="read",
        handler=_list_tasks,
    ),
    McpToolSpec(
        name="codx_get_task",
        title="Read one task",
        description=(
            "Read one task: status, board/column, sprints, metadata and its "
            "conversation."
        ),
        input_schema=_schema(
            {
                "task_id": {
                    "type": "string",
                    "description": "Task/chat id returned by codx_list_tasks.",
                },
                "project_id": _project_property(),
            },
            required=["task_id"],
        ),
        access="read",
        handler=_get_task,
    ),
    McpToolSpec(
        name="codx_create_task",
        title="Create a task",
        description=(
            "Create a task (a Kanban card) on a board/column. Name and "
            "description are required; task creation never invents content."
        ),
        input_schema=_schema(
            {
                "name": {"type": "string", "description": "Task title."},
                "description": {
                    "type": "string",
                    "description": "Complete task request and acceptance criteria.",
                },
                "board": {
                    "type": "string",
                    "description": "Destination board (defaults to the catalogue default).",
                },
                "column": {
                    "type": "string",
                    "description": "Destination column (defaults to the board default).",
                },
                "profiles": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Profiles/roles that should work the task.",
                },
                "priority": {
                    "type": "string",
                    "description": "Task priority (high/medium/low).",
                },
                "due_date": {
                    "type": "string",
                    "description": "Due date (ISO YYYY-MM-DD).",
                },
                "assignees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Usernames assigned to the task.",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Tags for the task.",
                },
                "project_id": _project_property(),
            },
            required=["name", "description"],
        ),
        access="write",
        handler=_create_task,
    ),
    McpToolSpec(
        name="codx_update_task",
        title="Update or move a task",
        description=(
            "Update one task: move it to another board/column, change its "
            "status, priority, due date, profiles, assignees, tags or progress."
        ),
        input_schema=_schema(
            {
                "task_id": {
                    "type": "string",
                    "description": "Task/chat id.",
                },
                "board": {"type": "string", "description": "New board."},
                "column": {"type": "string", "description": "New column."},
                "status": {"type": "string", "description": "New task state."},
                "priority": {"type": "string", "description": "New priority."},
                "due_date": {"type": "string", "description": "New due date."},
                "profiles": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Replacement profile list.",
                },
                "assignees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Replacement assignee list.",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Replacement tag list.",
                },
                "progress": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 100,
                    "description": "Completion percentage.",
                },
                "project_id": _project_property(),
            },
            required=["task_id"],
        ),
        access="write",
        handler=_update_task,
    ),
]

#: Lookup by tool name.
MCP_TOOLS_BY_NAME: Dict[str, McpToolSpec] = {tool.name: tool for tool in MCP_TOOLS}


def visible_tools(principal: McpPrincipal) -> List[McpToolSpec]:
    """Return the tools the credential is allowed to see and call."""
    return [tool for tool in MCP_TOOLS if principal.has_scope(tool.scope)]


def tools_list_payload(principal: McpPrincipal) -> Dict[str, Any]:
    """Return the MCP ``tools/list`` result."""
    return {"tools": [tool.as_mcp_tool() for tool in visible_tools(principal)]}


async def call_tool(
    principal: McpPrincipal, name: str, arguments: Optional[Dict[str, Any]] = None
) -> ToolResult:
    """
    Execute one MCP tool as *principal*.

    Raises:
        McpProtocolError: when the tool does not exist or the arguments are not
            an object (JSON-RPC errors).
        McpToolError: when the credential/authorization/validation rejects the
            call. The transport turns it into a readable ``isError`` result.
    """
    tool = MCP_TOOLS_BY_NAME.get(str(name or "").strip())
    if tool is None:
        raise McpProtocolError(-32601, f"Unknown tool: {name}")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise McpProtocolError(-32602, "'arguments' must be an object")
    require_scope(principal, tool.scope)

    result = tool.handler(principal, arguments)
    if inspect.isawaitable(result):
        result = await result  # type: ignore[assignment]
    if not isinstance(result, ToolResult):
        raise McpProtocolError(
            -32603, f"Tool '{tool.name}' returned an unsupported result"
        )
    return result


# Made with ❤️ by codx-junior
