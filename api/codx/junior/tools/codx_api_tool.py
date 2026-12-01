"""
``codx_api``: let a profile automate codx-junior as the signed-in user.

The codx-junior harness can already manipulate the project's files and its
board through the agent tools, but those tools run with the *process's* identity.
When the user asks "create a board called Delivery with Backlog/Doing/Done",
the operation must be authorized as **that user**: their project permissions,
not an implicit administrator.

This tool routes the operation through the codx-junior **MCP server**:

```
ChatEngine (user U, project P)
  └─ codx_api(action=create_board, ...)
       ├─ mint a short-lived delegation token for U bound to P
       └─ POST /api/mcp  tools/call codx_create_board
            └─ MCP server authenticates the delegation, resolves P,
               checks U's permission on P and runs the same board code as the UI
```

The delegation token never reaches the model. If the loopback HTTP endpoint is
not reachable from the process running the agent, the tool falls back to the
in-process dispatcher with the same principal, so the authorization rules are
identical in both paths.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from .model import ToolResponse

logger = logging.getLogger(__name__)

#: Maximum characters returned to the model. Board/task payloads are small;
#: this is a guard against a huge task conversation being pasted into the turn.
MAX_RESPONSE_CHARS = 20_000

#: Canonical actions. Aliases below keep a model that uses a synonym working.
ACTIONS: Dict[str, str] = {
    "whoami": "codx_whoami",
    "list_projects": "codx_list_projects",
    "list_profiles": "codx_list_profiles",
    "list_boards": "codx_list_boards",
    "get_board": "codx_get_board",
    "create_board": "codx_create_board",
    "update_board": "codx_update_board",
    "delete_board": "codx_delete_board",
    "create_column": "codx_create_column",
    "delete_column": "codx_delete_column",
    "list_tasks": "codx_list_tasks",
    "get_task": "codx_get_task",
    "create_task": "codx_create_task",
    "update_task": "codx_update_task",
}

ACTION_ALIASES: Dict[str, str] = {
    "me": "whoami",
    "current_user": "whoami",
    "projects": "list_projects",
    "profiles": "list_profiles",
    "boards": "list_boards",
    "board": "get_board",
    "tasks": "list_tasks",
    "task": "get_task",
    "new_board": "create_board",
    "add_board": "create_board",
    "rename_board": "update_board",
    "remove_board": "delete_board",
    "new_column": "create_column",
    "add_column": "create_column",
    "remove_column": "delete_column",
    "new_task": "create_task",
    "add_task": "create_task",
    "move_task": "update_task",
}

#: Arguments each action accepts. Anything else is ignored so a model that sends
#: a superset of the parameters cannot reach an unrelated field.
ALLOWED_ARGS: Dict[str, set] = {
    "whoami": set(),
    "list_projects": set(),
    "list_profiles": set(),
    "list_boards": set(),
    "get_board": {"board"},
    "create_board": {"name", "description", "columns"},
    "update_board": {"board", "new_name", "description"},
    "delete_board": {"board", "force"},
    "create_column": {"board", "name", "color"},
    "delete_column": {"board", "name", "force"},
    "list_tasks": {
        "board", "column", "status", "query", "limit", "include_archived",
    },
    "get_task": {"task_id"},
    "create_task": {
        "name", "description", "board", "column", "profiles", "priority",
        "due_date", "assignees", "tags",
    },
    "update_task": {
        "task_id", "board", "column", "status", "priority", "due_date",
        "profiles", "assignees", "tags", "progress",
    },
}

REQUIRED_ARGS: Dict[str, tuple] = {
    "get_board": ("board",),
    "create_board": ("name",),
    "update_board": ("board",),
    "delete_board": ("board",),
    "create_column": ("board", "name"),
    "delete_column": ("board", "name"),
    "get_task": ("task_id",),
    "create_task": ("name", "description"),
    "update_task": ("task_id",),
}


def _resolve_action(action: str) -> str:
    """Normalize an action name and reject unknown values with a helpful list."""
    text = str(action or "").strip().lower()
    text = ACTION_ALIASES.get(text, text)
    if text not in ACTIONS:
        raise ValueError(
            f"unknown action '{action}'. Valid actions: "
            + ", ".join(sorted(ACTIONS))
        )
    return text


def _as_list(value: Any) -> Optional[List[str]]:
    """Normalize a list parameter that a model may send as a CSV string."""
    if value is None:
        return None
    if isinstance(value, str):
        value = [part.strip() for part in value.split(",")]
    try:
        items = [str(item).strip() for item in value if str(item).strip()]
    except TypeError:
        items = []
    return items or None


def _build_arguments(action: str, values: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only the arguments the MCP tool accepts and has values for."""
    allowed = ALLOWED_ARGS.get(action, set())
    list_fields = {"columns", "profiles", "assignees", "tags"}
    arguments: Dict[str, Any] = {}
    for name in allowed:
        value = values.get(name)
        if value is None:
            continue
        if name in list_fields and isinstance(value, str):
            # A model sometimes writes "Backlog, Doing" instead of an array;
            # normalize it here so the MCP schema (array) is not violated.
            value = [part.strip() for part in value.split(",") if part.strip()]
        if isinstance(value, (list, tuple)) and not value:
            continue
        arguments[name] = value
    for name in REQUIRED_ARGS.get(action, ()):
        if not str(arguments.get(name) or "").strip():
            raise ValueError(f"'{name}' is required for action '{action}'")
    if action == "update_board" and not (
        str(values.get("new_name") or "").strip()
        or str(values.get("description") or "").strip()
    ):
        raise ValueError(
            "update_board requires 'new_name' and/or 'description'"
        )
    if action == "update_task" and len(arguments) <= 1:
        raise ValueError(
            "update_task requires at least one field to change (board, column, "
            "status, priority, due_date, profiles, assignees, tags or progress)"
        )
    return arguments


def _resolve_context(user: Any, session: Any) -> tuple:
    """Return ``(user, project_id)`` for the current turn."""
    effective_user = user or getattr(session, "user", None)
    if effective_user is None or not str(getattr(effective_user, "username", "") or "").strip():
        raise ValueError(
            "this action needs a signed-in user: codx_api impersonates the user "
            "who started the turn and cannot run for an anonymous/background task"
        )
    settings = getattr(session, "settings", None) if session is not None else None
    project_id = str(getattr(settings, "project_id", "") or "").strip()
    if not project_id:
        raise ValueError(
            "the current session has no project; codx_api only acts inside a project"
        )
    return effective_user, project_id


async def _run_over_http(
    user: Any,
    project_id: str,
    chat_id: Optional[str],
    tool_name: str,
    arguments: Dict[str, Any],
) -> tuple:
    """Execute the MCP tool over the loopback HTTP endpoint."""
    from codx.junior.mcp_server import client as mcp_client
    from codx.junior.security.delegation import create_mcp_delegation_token

    token = create_mcp_delegation_token(
        user, project_id=project_id, chat_id=str(chat_id or "")
    )
    result = await asyncio.to_thread(
        mcp_client.call_tool_result, token, tool_name, arguments
    )
    user_text = mcp_client.render_result(
        tool_name, result, include_structured=False
    )
    llm_text = user_text
    structured = result.get("structuredContent")
    if structured is not None:
        import json

        llm_text = user_text + "\n\n" + json.dumps(
            structured, ensure_ascii=False
        )
    return user_text, llm_text, bool(result.get("isError"))


async def _run_in_process(
    user: Any,
    project_id: str,
    chat_id: Optional[str],
    tool_name: str,
    arguments: Dict[str, Any],
) -> tuple:
    """Execute the MCP tool through the in-process dispatcher."""
    from codx.junior.mcp_server import tools as mcp_tools
    from codx.junior.mcp_server.auth import delegated_principal

    principal = delegated_principal(
        user, project_id=project_id, chat_id=str(chat_id or "")
    )
    result = await mcp_tools.call_tool(principal, tool_name, arguments)
    user_text = result.text
    llm_text = user_text
    if result.structured is not None:
        import json

        structured = json.dumps(result.structured, ensure_ascii=False)
        llm_text = (user_text + "\n\n" + structured).strip()
        if not user_text:
            user_text = str(result.structured.get("status") or "Done.")
    return user_text or "Done.", llm_text or "Done.", bool(result.is_error)


def _error(message: str, action: str) -> ToolResponse:
    """Return the dual error response the model and the user both understand."""
    text = str(message or "The operation failed.")
    return ToolResponse(
        user_response=f"❌ {text}",
        llm_response=f"codx_api action '{action}' failed: {text}",
    )


async def codx_api(
    action: str,
    board: Optional[str] = None,
    column: Optional[str] = None,
    name: Optional[str] = None,
    description: Optional[str] = None,
    columns: Optional[List[str]] = None,
    new_name: Optional[str] = None,
    color: Optional[str] = None,
    task_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    due_date: Optional[str] = None,
    profiles: Optional[List[str]] = None,
    assignees: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    progress: Optional[int] = None,
    query: Optional[str] = None,
    limit: Optional[int] = None,
    include_archived: Optional[bool] = None,
    force: Optional[bool] = None,
    user: Any = None,
    session: Any = None,
    chat_id: Optional[str] = None,
) -> ToolResponse:
    """
    Operate codx-junior itself as the signed-in user.

    The operation runs through the codx-junior MCP server with a short-lived
    delegation token, so the user's project permissions apply exactly as they
    would in the UI. Use it for boards, columns and tasks; use the normal file
    tools for code.

    Args:
        action: ``whoami``, ``list_projects``, ``list_profiles``,
            ``list_boards``, ``get_board``, ``create_board``, ``update_board``,
            ``delete_board``, ``create_column``, ``delete_column``,
            ``list_tasks``, ``get_task``, ``create_task`` or ``update_task``.
        board: Board title/id for board and task actions.
        column: Column title (task destination/filter).
        name: Board title, column title or task name (depends on the action).
        description: Board description or task description.
        columns: Column titles when creating a board.
        new_name: New board title (``update_board``).
        color: Optional column color (``create_column``).
        task_id: Task/chat id (``get_task`` / ``update_task``).
        status: Task state (``update_task`` / ``list_tasks``).
        priority: Task priority.
        due_date: ISO due date.
        profiles: Profiles that should work the task.
        assignees: Usernames assigned to the task.
        tags: Task tags.
        progress: Completion percentage (0-100).
        query: Free-text task filter.
        limit: Maximum number of tasks to list.
        include_archived: Include archived tasks in the listing.
        force: Force deletion of a non-empty board/column.
        user: Injected by the runtime; the authenticated user of the turn.
        session: Injected by the runtime; the current project session.
        chat_id: Injected by the runtime; the conversation that triggered this.

    Returns:
        ToolResponse: the MCP result for the user and the model.
    """
    raw_action = str(action or "").strip()
    try:
        resolved_action = _resolve_action(raw_action)
        arguments = _build_arguments(
            resolved_action,
            {
                "board": board,
                "column": column,
                "name": name,
                "description": description,
                "columns": _as_list(columns),
                "new_name": new_name,
                "color": color,
                "task_id": task_id,
                "status": status,
                "priority": priority,
                "due_date": due_date,
                "profiles": _as_list(profiles),
                "assignees": _as_list(assignees),
                "tags": _as_list(tags),
                "progress": progress,
                "query": query,
                "limit": limit,
                "include_archived": include_archived,
                "force": force,
            },
        )
        effective_user, project_id = _resolve_context(user=user, session=session)
    except ValueError as ex:
        return _error(str(ex), raw_action)

    tool_name = ACTIONS[resolved_action]
    try:
        try:
            text, llm_text, is_error = await _run_over_http(
                effective_user,
                project_id,
                chat_id,
                tool_name,
                arguments,
            )
        except Exception as ex:
            # A loopback connection failure is the only reason to take the
            # in-process path. A 4xx/5xx from the server is a real answer and
            # must be surfaced, not bypassed.
            message = str(ex)
            if "MCP request failed" not in message:
                raise
            logger.warning(
                "codx_api: loopback MCP unavailable (%s); using the in-process "
                "dispatcher for action=%s",
                message,
                resolved_action,
            )
            text, llm_text, is_error = await _run_in_process(
                effective_user,
                project_id,
                chat_id,
                tool_name,
                arguments,
            )
    except Exception as ex:
        logger.exception("codx_api action=%s failed", resolved_action)
        return _error(str(ex), resolved_action)

    text = str(text or "Done.")
    llm_text = str(llm_text or text)

    def _cap(value: str) -> str:
        if len(value) <= MAX_RESPONSE_CHARS:
            return value
        return value[:MAX_RESPONSE_CHARS] + "\n… (truncated)"

    text = _cap(text)
    llm_text = _cap(llm_text)
    if is_error:
        return ToolResponse(
            user_response=f"❌ {text}",
            llm_response=f"codx_api action '{resolved_action}' failed: {text}",
        )
    return ToolResponse(user_response=text, llm_response=llm_text)


CODEX_API_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "codx_api",
        "description": (
            "Operate codx-junior itself as the signed-in user. Runs through the "
            "codx-junior MCP server with the user's identity, so their project "
            "permissions apply. Actions target the project of the current "
            "session. Use it when the user asks to manage the platform: "
            "create/rename/delete boards and columns, create or move tasks, "
            "list projects/profiles/boards/tasks. Actions: "
            "'whoami', 'list_projects', 'list_profiles', 'list_boards', "
            "'get_board', 'create_board' (name + optional columns), "
            "'update_board' (rename/description), 'delete_board', "
            "'create_column', 'delete_column', 'list_tasks', 'get_task', "
            "'create_task' (name and description required), 'update_task' "
            "(move/status/priority/assignees/tags/progress). "
            "Examples: a new board with columns -> action='create_board', "
            "name='Delivery', columns=['Backlog','Doing','Done']; add a column "
            "-> action='create_column', board='Delivery', name='Blocked'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": sorted(ACTIONS),
                    "description": "Operation to perform.",
                },
                "board": {
                    "type": "string",
                    "description": "Board title or id (board and task actions).",
                },
                "column": {
                    "type": "string",
                    "description": "Column title (task destination or filter).",
                },
                "name": {
                    "type": "string",
                    "description": (
                        "Board name (create_board), column name "
                        "(create_column) or task name (create_task)."
                    ),
                },
                "description": {
                    "type": "string",
                    "description": "Board description or task description.",
                },
                "columns": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Column titles when creating a board.",
                },
                "new_name": {
                    "type": "string",
                    "description": "New board name (update_board).",
                },
                "color": {
                    "type": "string",
                    "description": "Optional column color (create_column).",
                },
                "task_id": {
                    "type": "string",
                    "description": "Task/chat id (get_task / update_task).",
                },
                "status": {
                    "type": "string",
                    "description": "Task state (list filter or update).",
                },
                "priority": {
                    "type": "string",
                    "description": "Task priority (high/medium/low).",
                },
                "due_date": {
                    "type": "string",
                    "description": "Due date in ISO YYYY-MM-DD.",
                },
                "profiles": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Profiles that should work the task.",
                },
                "assignees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Usernames assigned to the task.",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Task tags.",
                },
                "progress": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 100,
                    "description": "Completion percentage (update_task).",
                },
                "query": {
                    "type": "string",
                    "description": "Free-text task filter (list_tasks).",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "description": "Maximum number of tasks to list.",
                },
                "include_archived": {
                    "type": "boolean",
                    "description": "Include archived tasks in the listing.",
                },
                "force": {
                    "type": "boolean",
                    "description": (
                        "Force deletion of a non-empty board or column."
                    ),
                },
            },
            "required": ["action"],
        },
    },
}


# Made with ❤️ by codx-junior
