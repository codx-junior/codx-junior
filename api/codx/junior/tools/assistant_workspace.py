"""Workspace assistant tool: projects, tasks, screens and support by voice.

The voice assistant is not a second UI. It reads the same project/task services
the screens use and, when the user asks to open something, publishes the same
``codx-junior-ui-action`` intent the existing ``ui_action`` tool uses. This is
what makes "how is the payments project doing?" and "open the login task" work
from a call without duplicating either the board logic or the router.

One tool, many actions
----------------------
The schema stays small on purpose: a voice model that receives twelve nearly
identical tools spends its turn choosing a tool instead of answering. The
actions are the same verbs a person uses:

* ``overview`` / ``list_projects`` / ``project_status`` — talk about the workspace.
* ``list_tasks`` / ``get_task`` — read the board and one task.
* ``create_task`` / ``update_task`` — manage work; writes are validated by
  :func:`codx.junior.tools.project_manager_tools.project_manager`, exactly like
  the UI and the other agents.
* ``open_project`` / ``open_task`` / ``open_screen`` — show it to the user.
* ``support`` — search the bundled product docs.

Cross-project work
------------------
A voice call is attached to a chat in one project, but the assistant can read
and manage every project the user can see. Task operations are delegated to
``project_manager`` with the TARGET project's settings, so validation, event
notifications and the board manager stay identical.

Background work runs under the codx-junior profile
-------------------------------------------------
The call is conversational, the work is not: every task created here carries
the ``codx-junior`` profile (:data:`VOICE_TASK_PROFILES`), so the background
chat keeps the harness contract (tools, quality gate, delivery report) while
the user keeps talking. The model may add more profiles, never drop that one.

Created tasks are harness sessions
----------------------------------
``create_task`` does not leave a loose board card behind: it creates a
**harness session** through
:class:`~codx.junior.harness.sessions.HarnessSessionService`
(:func:`_harness_session`), so the task lands on the project's ``Harness`` board
with the harness tag/descriptor and the harness brief, and the user follows it
in harness mode like any other session. Only chats recognised by
``is_harness_chat`` are listed by ``GET /api/harness/sessions``, and a card
created by ``project_manager`` is not one of them.

Creating a task starts it
-------------------------
A profile only works when the engine runs, so ``create_task`` does not stop at
the card: it queues the first turn in the background right away
(:func:`_start_created_task`). The user says "create X" once and the work is
already running when the answer is spoken; ``start_task`` remains the explicit
verb for a task that already exists.

Work reports
------------
``report`` answers "how did the work evolve?" for a period (today, yesterday,
the last two days, a week, an explicit range or a number of days). It reads the
same cross-project rows as the Tasks screen, so the spoken recap and the board
can never disagree, and it separates what was **really delivered** from what was
written down or never started: a closed card with no turn behind it is reported
as closed without evidence, not as work done. Failed turns are listed with their
reason. An empty period is answered with "no data": the tool never fills the gap
with invented numbers.

UI navigation while a call is open
----------------------------------
Switching the active project clears the chat store the call is attached to, so
``open_project`` refuses while a voice call is active and tells the user to end
the call first. Reading and writing another project's tasks still works: only
the screen switch is blocked. ``open_task`` inside the current project is safe
and works during a call.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from codx.junior.project.project_discover import find_all_projects
from codx.junior.voice.store import VoiceSessionStore

from .model import ToolResponse
from .project_manager_tools import project_manager
from .ui_tools import ui_action

logger = logging.getLogger(__name__)

#: Actions accepted by the tool.
ASSISTANT_ACTIONS = [
    "overview",
    "list_projects",
    "project_status",
    "list_tasks",
    "get_task",
    "create_task",
    "update_task",
    "start_task",
    "open_project",
    "open_task",
    "open_screen",
    "support",
    "report",
]

#: Profiles every task created by the voice assistant carries. A spoken turn
#: delegates the work to the ``codx-junior`` profile instead of leaving an
#: anonymous card behind: the background chat is what actually executes.
VOICE_TASK_PROFILES = ("codx-junior",)

#: Where a task created by voice runs: the project checkout. The harness
#: composer lets the user cut an isolated worktree per ticket; a spoken "create a
#: task" must not cut a checkout behind their back, and the harness view follows
#: the run in the project tree exactly like a task started from the board.
VOICE_TASK_WORKSPACE = "current"

ACTION_ALIASES = {
    "status": "overview",
    "workspace": "overview",
    "projects": "list_projects",
    "project": "project_status",
    "tasks": "list_tasks",
    "task": "get_task",
    "new_task": "create_task",
    "add_task": "create_task",
    "run_task": "start_task",
    "process_task": "start_task",
    "move_task": "update_task",
    "edit_task": "update_task",
    "show_project": "open_project",
    "show_task": "open_task",
    "navigate": "open_screen",
    "open": "open_screen",
    "help": "support",
    "docs": "support",
    "informe": "report",
    "reporte": "report",
    "daily_report": "report",
    "evolution": "report",
    "work_report": "report",
    "summary": "report",
}

#: Periods understood by ``report``. A spoken "informe de hoy" has to land on a
#: real window, so the aliases cover the Spanish and English tokens people use.
REPORT_PERIOD_ALIASES = {
    "today": "today",
    "hoy": "today",
    "day": "today",
    "1d": "today",
    "yesterday": "yesterday",
    "ayer": "yesterday",
    "last_2_days": "last_2_days",
    "last_2d": "last_2_days",
    "last2days": "last_2_days",
    "2d": "last_2_days",
    "dos_dias": "last_2_days",
    "week": "week",
    "semana": "week",
    "7d": "week",
    "last_7_days": "week",
}

#: Default report period: the daily report covers today and yesterday.
REPORT_DEFAULT_PERIOD = "last_2_days"
REPORT_PERIOD_DAYS = {"today": 1, "yesterday": 1, "last_2_days": 2, "week": 7}
REPORT_PERIOD_LABELS = {
    "today": "today",
    "yesterday": "yesterday",
    "last_2_days": "the last 2 days",
    "week": "the last 7 days",
}
#: Hard bounds: a spoken report must stay cheap and readable.
REPORT_MAX_DAYS = 90
REPORT_MAX_ROWS = 40
REPORT_MAX_COMMITS = 3

#: Statuses that close a task (mirrors ``task_board.DONE_STATUSES``; duplicated
#: here to keep the tool importable without the whole read model).
REPORT_DONE_STATUSES = {"done", "closed", "completed", "released"}

#: Documentation roots searched by ``support``. The first existing folder wins.
DOCS_ROOTS = (
    os.environ.get("CODX_JUNIOR_DOCS_PATH", ""),
    str(Path(__file__).resolve().parents[4] / "docs"),
    str(Path(__file__).resolve().parents[3] / "docs"),
)

MAX_SUPPORT_FILES = 400
MAX_SUPPORT_RESULTS = 4
MAX_SUPPORT_SNIPPET = 700

ASSISTANT_WORKSPACE_TOOL_JSON = {
    "type": "function",
    "function": {
        "name": "assistant_workspace",
        "description": (
            "The user's codx-junior workspace by voice: projects, tasks, screens "
            "and support. Actions:\n"
            "- 'overview': projects + active project summary (start here).\n"
            "- 'list_projects': every project the user can see.\n"
            "- 'project_status': task counts/status for one project "
            "(`project` defaults to the active one).\n"
            "- 'list_tasks': filter tasks by `project`, `board`, `column`, "
            "`status`, `query`.\n"
            "- 'get_task': read one task by id/name (`project`, `task`).\n"
            "- 'create_task': create a task (`project`, `name`, `description`, "
            "optional `board`/`column`/`priority`/`assignees`/`profiles`) and "
            "start it immediately: the task always carries the `codx-junior` "
            "profile and its first turn runs in the background right away, so "
            "tell the user it is already running. `profiles` only adds more.\n"
            "- 'update_task': move/update a task (`project`, `task`, optional "
            "`status`/`board`/`column`/`priority`/`progress`).\n"
            "- 'start_task': run an existing task now (`task`). With "
            "`name`+`description` it creates the task and starts it, exactly "
            "like `create_task`.\n"
            "- 'open_project': show a project on screen. Refused while a voice "
            "call is active (it would detach the call); read/update it instead.\n"
            "- 'open_task': open a task/chat on screen.\n"
            "- 'open_screen': open an app screen (`screen`: tasks, chat, "
            "projects, settings, global-settings, calendar, team, meetings, "
            "infra, logs...).\n"
            "- 'support': search the bundled codx-junior docs for how-to help.\n"
            "- 'report': evolution/daily work report of a period (`period`: "
            "'today', 'yesterday', 'last_2_days' (default), 'week', an explicit "
            "'YYYY-MM-DD..YYYY-MM-DD' range or a single date; `days`: N overrides "
            "it). Use it for \"hazme el informe de hoy\" or \"informe de los "
            "últimos dos días\". It returns what was really delivered versus what "
            "was only written down or never started, the failed turns with their "
            "reason, per project and per status, plus a 3-5 sentence recap to say "
            "aloud; when the period has no data it says so instead of inventing.\n"
            "Prefer the active project when `project` is omitted. Never invent "
            "task ids or statuses: call this tool first."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ASSISTANT_ACTIONS,
                    "description": "Operation to perform.",
                },
                "project": {
                    "type": "string",
                    "description": (
                        "Project name or id. Omit for the project of this call."
                    ),
                },
                "task": {
                    "type": "string",
                    "description": "Task id or (distinctive) task name.",
                },
                "board": {
                    "type": "string",
                    "description": "Board name (task filter or destination).",
                },
                "column": {
                    "type": "string",
                    "description": "Column/status name (task filter or destination).",
                },
                "status": {
                    "type": "string",
                    "description": "Task status filter/update value.",
                },
                "query": {
                    "type": "string",
                    "description": "Free-text task filter.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "description": "Maximum tasks/projects to return (default 10).",
                },                "name": {
                    "type": "string",
                    "description": "Task name for create_task.",
                },
                "description": {
                    "type": "string",
                    "description": "Task description for create_task.",
                },
                "priority": {
                    "type": "string",
                    "enum": ["high", "medium", "low"],
                    "description": "Task priority.",
                },
                "progress": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 100,
                    "description": "Completion percentage on update_task.",
                },
                "assignees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Usernames assigned to the task.",
                },
                "profiles": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Extra profiles for a task created by voice. The "
                        "'codx-junior' profile, the one that runs the "
                        "background work, is always added and cannot be removed."
                    ),
                },
                "screen": {
                    "type": "string",
                    "description": "App key for open_screen (tasks, settings...).",
                },
            },
            "required": ["action"],
        },
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _json(payload: Any) -> str:
    """JSON for the model, safe for datetimes/models."""
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str)


def _settings_of(kwargs: Dict[str, Any]) -> Any:
    """Project settings injected by the runtime."""
    settings = kwargs.get("settings")
    if settings is None:
        settings = getattr(kwargs.get("session"), "settings", None)
    return settings


def _project_name(settings: Any) -> str:
    return str(getattr(settings, "project_name", "") or "")


def _project_id(settings: Any) -> str:
    return str(getattr(settings, "project_id", "") or "")


def _catalog(user: Any = None, settings: Any = None) -> Dict[str, Any]:
    """Projects the user can see, keyed by project id.

    The voice assistant runs with the signed-in user's identity, so a member
    must not be able to talk about a project they cannot open in the UI.
    Admins resolve every project through the same permission walk.

    When the turn runs inside a project (*settings*) the catalogue is narrowed
    to that project's isolation scope: itself, its descendants and the projects
    linked to it. Anything else is invisible here even for an admin, because
    the rule protects the PROJECT, not the user — a voice turn in
    ``codx-junior-it`` must never report on an unrelated project.
    """
    try:
        if user is not None:
            from codx.junior.project.project_discover import find_all_user_projects

            catalog = {
                _project_id(project): project
                for project in find_all_user_projects(user)
            }
        else:
            catalog = dict(find_all_projects() or {})
        return _narrow_to_isolation_scope(catalog, settings)
    except Exception as ex:  # noqa: BLE001 - discovery is best effort
        logger.warning("assistant_workspace: project discovery failed: %s", ex)
        return {}


def _isolation_project_ids(settings: Any) -> List[str]:
    """Ids of the projects the active project may see (its isolation scope).

    Empty when there is no project context, so a project-less turn keeps the
    previous behaviour instead of silently reporting on nothing.
    """
    if settings is None:
        return []
    getter = getattr(settings, "get_isolation_project_ids", None)
    if callable(getter):
        try:
            ids = getter()
            if ids:
                return [str(value) for value in ids]
        except Exception as ex:  # noqa: BLE001 - never break a report
            logger.warning("assistant_workspace: isolation ids failed: %s", ex)
    project_id = _project_id(settings)
    return [project_id] if project_id else []


def _narrow_to_isolation_scope(
    catalog: Dict[str, Any], settings: Any = None
) -> Dict[str, Any]:
    """Keep the projects inside *settings*' isolation scope.

    The active project is always present in the result, so a turn never loses
    its own context when discovery lags behind (a project created seconds ago).
    """
    if settings is None:
        return dict(catalog)
    try:
        from codx.junior.project.project_discover import scope_to_isolation_scope

        scoped = scope_to_isolation_scope(settings, list(catalog.values()))
    except Exception as ex:  # noqa: BLE001 - fail closed on the active project
        logger.warning("assistant_workspace: isolation scope failed: %s", ex)
        scoped = []
    narrowed = {_project_id(project): project for project in scoped}
    active_id = _project_id(settings)
    if active_id and active_id not in narrowed:
        narrowed[active_id] = settings
    return narrowed


def _resolve_project(
    reference: str = "", settings: Any = None, user: Any = None
) -> Any:
    """Resolve a project the user can see; defaults to the injected settings."""
    wanted = str(reference or "").strip()
    if not wanted:
        return settings
    lowered = wanted.lower()
    current = settings if settings is not None else None
    if current is not None and lowered in {
        _project_id(current).lower(),
        _project_name(current).lower(),
    }:
        return current
    # Only the visible catalogue is considered: a project the user cannot open
    # in the UI is not a valid voice destination either.
    for project in _catalog(user, settings).values():
        values = {
            _project_id(project).lower(),
            _project_name(project).lower(),
            str(getattr(project, "abs_project_path", "") or "").lower(),
            str(getattr(project, "project_path", "") or "").lower(),
        }
        if lowered in values:
            return project
    return None


def _project_ref(settings: Any, active: Any = None) -> Dict[str, Any]:
    """Compact project reference for the model."""
    return {
        "id": _project_id(settings),
        "name": _project_name(settings),
        "path": str(getattr(settings, "abs_project_path", "") or ""),
        "active": bool(
            active is not None
            and _project_id(active)
            and _project_id(active) == _project_id(settings)
        ),
    }


def _chat_manager(settings: Any):
    from codx.junior.chat_manager import ChatManager

    return ChatManager(settings=settings)


def _tasks(settings: Any) -> List[Any]:
    """Task chats of a project (assistant/template cards excluded)."""
    try:
        chats = _chat_manager(settings).list_chats() or []
    except Exception as ex:  # noqa: BLE001 - one broken project must not kill the call
        logger.warning(
            "assistant_workspace: cannot list tasks of '%s': %s",
            _project_name(settings),
            ex,
        )
        return []
    tasks = []
    for chat in chats:
        if getattr(chat, "is_template", False):
            continue
        if str(getattr(chat, "board", "") or "") == "codx-junior":
            continue
        if str(getattr(chat, "column", "") or "") == "assistant":
            continue
        tasks.append(chat)
    return tasks


def _task_counts(tasks: List[Any]) -> Dict[str, Any]:
    """Counts by board/column/status plus the running/attention signals."""
    by_column: Dict[str, int] = {}
    by_board: Dict[str, int] = {}
    running = 0
    errors = 0
    for task in tasks:
        column = str(getattr(task, "column", "") or "unassigned")
        board = str(getattr(task, "board", "") or "unassigned")
        by_column[column] = by_column.get(column, 0) + 1
        by_board[board] = by_board.get(board, 0) + 1
        state = str(getattr(task, "task_process_state", "") or "")
        if state == "running" or (getattr(task, "pending_count", 0) or 0) > 0:
            running += 1
        if state == "error" or getattr(task, "task_process_error", None):
            errors += 1
    return {
        "total": len(tasks),
        "by_column": dict(sorted(by_column.items(), key=lambda item: (-item[1], item[0]))),
        "by_board": dict(sorted(by_board.items(), key=lambda item: (-item[1], item[0]))),
        "running": running,
        "errors": errors,
    }


def _recent_tasks(tasks: List[Any], limit: int = 8) -> List[Dict[str, Any]]:
    """Most recently updated tasks, compact."""
    ordered = sorted(
        tasks,
        key=lambda task: str(getattr(task, "updated_at", "") or ""),
        reverse=True,
    )
    return [
        {
            "id": task.id,
            "name": task.name,
            "status": task.status,
            "board": task.board,
            "column": task.column,
            "updated_at": task.updated_at,
            "priority": getattr(task, "priority", None),
        }
        for task in ordered[: max(1, int(limit or 8))]
    ]


def _task_match(tasks: List[Any], reference: str) -> List[Any]:
    """Match a task by id, exact name or distinctive name fragment."""
    wanted = str(reference or "").strip().lower()
    if not wanted:
        return []
    by_id = [task for task in tasks if str(task.id or "").lower() == wanted]
    if by_id:
        return by_id
    exact = [
        task for task in tasks if str(getattr(task, "name", "") or "").strip().lower() == wanted
    ]
    if exact:
        return exact
    return [
        task
        for task in tasks
        if wanted in str(getattr(task, "name", "") or "").lower()
    ]


def _voice_profiles(extra: Any = None) -> List[str]:
    """Profiles of a task created by voice: ``codx-junior`` first, then extras.

    The voice assistant never creates an unassigned task, because the work does
    not happen in the call: it happens in the task chat, and that chat must run
    with the harness profile. Extra profiles requested by the model are kept
    (de-duplicated, case-insensitively, without a leading ``@``) after it, so
    ``codx-junior`` both drives the background turn and can never be dropped.
    """
    names: List[str] = []
    seen = set()
    requested = extra if isinstance(extra, (list, tuple, set)) else [extra]
    for name in list(VOICE_TASK_PROFILES) + list(requested):
        cleaned = str(name or "").strip().lstrip("@")
        if cleaned and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            names.append(cleaned)
    return names


def _voice_call_active(settings: Any) -> bool:
    """True when a voice call is attached to the current chat/project."""
    try:
        store = VoiceSessionStore.for_settings(settings)
        return bool(store.list_sessions(status="active", limit=1))
    except Exception:  # noqa: BLE001 - a missing store is simply "no call"
        return False


def _support_docs(query: str, limit: int = MAX_SUPPORT_RESULTS) -> Dict[str, Any]:
    """Search the bundled markdown docs for a support answer."""
    needle = str(query or "").strip()
    if not needle:
        return {"query": needle, "documents": [], "results": []}
    roots = [Path(root) for root in DOCS_ROOTS if root and Path(root).is_dir()]
    if not roots:
        return {
            "query": needle,
            "documents": [],
            "results": [],
            "reason": "no bundled docs found",
        }
    terms = [term for term in needle.lower().split() if len(term) > 2]
    scored = []
    for root in roots:
        for path in sorted(root.rglob("*.md"))[:MAX_SUPPORT_FILES]:
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            lowered = text.lower()
            score = sum(lowered.count(term) for term in terms)
            if not score:
                continue
            index = lowered.find(terms[0]) if terms else -1
            snippet = text[max(0, index - 180): max(0, index - 180) + MAX_SUPPORT_SNIPPET]
            scored.append(
                {
                    "title": path.stem.replace("-", " "),
                    "path": str(path.relative_to(root)),
                    "score": score,
                    "snippet": " ".join(snippet.split()),
                }
            )
    scored.sort(key=lambda item: item["score"], reverse=True)
    return {
        "query": needle,
        "documents": [str(root) for root in roots],
        "results": scored[: max(1, int(limit or MAX_SUPPORT_RESULTS))],
    }


def _emit_ui(payload: Dict[str, Any]) -> None:
    """Publish one UI intent on the channel the web client listens to."""
    from codx.junior.sio.session_channel import SessionChannel
    from codx.junior.sio.sio import sio

    SessionChannel(sio).send_event("codx-junior-ui-action", dict(payload))


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------


def _overview(settings: Any, session: Any, limit: int) -> ToolResponse:
    user = getattr(session, "user", None)
    catalog = _catalog(user, settings)
    active = settings or next(iter(catalog.values()), None)
    projects = [
        _project_ref(project, active)
        for project in sorted(
            catalog.values(), key=lambda item: _project_name(item).lower()
        )[: max(1, min(int(limit or 10), 25))]
    ]
    active_tasks = _tasks(active) if active is not None else []
    body = {
        "ok": True,
        "active_project": _project_ref(active, active) if active is not None else None,
        "projects": projects,
        "project_count": len(catalog) or (1 if active is not None else 0),
        "active_tasks": _task_counts(active_tasks),
        "recent_tasks": _recent_tasks(active_tasks, limit=6),
        "voice_call_active": _voice_call_active(active) if active is not None else False,
        "scope_project_ids": _isolation_project_ids(settings),
        "user": getattr(getattr(session, "user", None), "username", None),
    }
    summary = (
        f"Workspace: {body['project_count']} project(s); active "
        f"{body['active_project']['name'] if body['active_project'] else 'none'}; "
        f"{body['active_tasks']['total']} task(s) in the active project."
    )
    return ToolResponse(summary, _json(body))


def _list_projects(settings: Any, limit: int, session: Any = None) -> ToolResponse:
    catalog = _catalog(getattr(session, "user", None), settings)
    if settings is not None and _project_id(settings) not in catalog:
        catalog[_project_id(settings)] = settings
    projects = [
        _project_ref(project, settings)
        for project in sorted(
            catalog.values(), key=lambda item: _project_name(item).lower()
        )[: max(1, min(int(limit or 50), 100))]
    ]
    body = {
        "ok": True,
        "count": len(catalog),
        "projects": projects,
        "scope_project_ids": _isolation_project_ids(settings),
    }
    scope_note = ""
    if settings is not None:
        scope_note = " in the scope of “%s”" % _project_name(settings)
    return ToolResponse(
        f"I can see {len(catalog)} project(s){scope_note}.", _json(body)
    )

def _project_status(
    settings: Any, project_ref: str, limit: int, session: Any = None
) -> ToolResponse:
    project = _resolve_project(
        project_ref, settings=settings, user=getattr(session, "user", None)
    )
    if project is None:
        return ToolResponse(
            f"I could not find a project called “{project_ref}”.",
            _json({"ok": False, "reason": "project_not_found", "project": project_ref}),
        )
    tasks = _tasks(project)
    body = {
        "ok": True,
        "project": _project_ref(project, settings),
        "tasks": _task_counts(tasks),
        "recent_tasks": _recent_tasks(tasks, limit=limit or 10),
        "voice_call_active": _voice_call_active(project),
    }
    counts = body["tasks"]
    summary = (
        f"{body['project']['name']}: {counts['total']} task(s), "
        f"{counts['running']} running, {counts['errors']} with errors."
    )
    return ToolResponse(summary, _json(body))


def _report_day(value: Any) -> Optional[date]:
    """Return the day of an ISO timestamp or of an explicit ``YYYY-MM-DD``."""
    text = str(value or "").strip()
    if len(text) < 8:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _report_window_payload(
    key: str, label: str, since: date, until: date
) -> Dict[str, Any]:
    """One report window: the dates used to filter plus the spoken label."""
    return {
        "period": key,
        "label": label,
        "days": (until - since).days + 1,
        "since": since,
        "until": until,
        "since_iso": since.isoformat(),
        "until_iso": until.isoformat(),
    }


def _report_window(period: str = "", days: int = 0) -> Dict[str, Any]:
    """Resolve the spoken period of a report into an inclusive date window.

    The assistant is *talked to*, so the filter accepts what a person says: a
    number of days, an explicit range (``2026-04-01..2026-04-03``), a single
    day, or one of the named periods (today, yesterday, last two days, week).
    An unrecognised value falls back to the daily default instead of silently
    reporting on an unrelated period.
    """
    today = date.today()
    wanted = str(period or "").strip().lower()
    try:
        number_of_days = int(days or 0)
    except (TypeError, ValueError):
        number_of_days = 0

    # 1. An explicit number of days wins: "informe de los últimos 5 días".
    if number_of_days > 0:
        length = max(1, min(number_of_days, REPORT_MAX_DAYS))
        return _report_window_payload(
            "custom",
            "the last %s day(s)" % length,
            today - timedelta(days=length - 1),
            today,
        )

    if wanted:
        text = wanted.replace("/", "..")
        # 2. An explicit range or a single day.
        if ".." in text:
            parts = [part.strip() for part in text.split("..") if part.strip()]
            start = _report_day(parts[0]) if parts else None
            end = _report_day(parts[-1]) if len(parts) > 1 else start
            if start is not None and end is not None:
                if end < start:
                    start, end = end, start
                return _report_window_payload(
                    "custom",
                    "%s to %s" % (start.isoformat(), end.isoformat()),
                    start,
                    end,
                )
        single = _report_day(wanted)
        if single is not None:
            is_today = single == today
            return _report_window_payload(
                "today" if is_today else "custom",
                "today" if is_today else single.isoformat(),
                single,
                single,
            )

    # 3. A named period.
    key = REPORT_PERIOD_ALIASES.get(wanted, REPORT_DEFAULT_PERIOD)
    if key == "yesterday":
        yesterday = today - timedelta(days=1)
        return _report_window_payload("yesterday", "yesterday", yesterday, yesterday)
    length = REPORT_PERIOD_DAYS.get(key, 2)
    return _report_window_payload(
        key,
        REPORT_PERIOD_LABELS.get(key, "the last %s day(s)" % length),
        today - timedelta(days=length - 1),
        today,
    )


def _task_board_service(user: Any = None, settings: Any = None) -> Any:
    """Task read model: the rows the Tasks screen shows, project-scoped.

    *settings* is the turn's project context: the service then never leaves
    that project's isolation scope.
    """
    from codx.junior.task_board import TaskBoardService

    return TaskBoardService(user=user, settings=settings)


def _report_evidence(row: Dict[str, Any]) -> str:
    """Classify what one row *proves*; the report must never inflate the period.

    A closed card is not proof of work and a card that was only talked about is
    not a delivery. Only observable fields are used:

    * ``failed`` - the turn or the process ended with an error.
    * ``delivered`` - closed AND at least one finished assistant turn (or 100%).
    * ``closed_without_evidence`` - closed with no assistant turn and no progress.
    * ``not_started`` - open, idle, no message and no progress.
    * ``in_progress`` - anything else that is still open.
    """
    status = str(row.get("status") or "").lower()
    message = row.get("latest_message") or {}
    error = str(row.get("process_error") or message.get("error") or "").strip()
    answered = str(message.get("role") or "") == "assistant" and bool(
        str(message.get("content") or "").strip()
    )
    try:
        progress = int(row.get("progress") or 0)
    except (TypeError, ValueError):
        progress = 0
    if error:
        return "failed"
    if status in REPORT_DONE_STATUSES:
        return "delivered" if (answered or progress >= 100) else "closed_without_evidence"
    if (
        not answered
        and progress == 0
        and str(row.get("process_state") or "idle") in ("idle", "")
    ):
        return "not_started"
    return "in_progress"


def _report_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Compact, voice-friendly view of one report row."""
    message = row.get("latest_message") or {}
    try:
        progress = int(row.get("progress") or 0)
    except (TypeError, ValueError):
        progress = 0
    return {
        "id": row.get("id"),
        "name": row.get("name") or "",
        "project_id": row.get("project_id") or "",
        "project_name": row.get("project_name") or "",
        "board": row.get("board") or "",
        "column": row.get("column") or "",
        "status": row.get("status") or "",
        "priority": row.get("priority") or "",
        "progress": progress,
        "process_state": row.get("process_state") or "idle",
        "process_error": row.get("process_error") or None,
        "last_activity_at": row.get("last_activity_at") or row.get("updated_at") or "",
        "latest_message": {
            "role": message.get("role") or "",
            "error": message.get("error") or None,
            "content": str(message.get("content") or "")[:200],
        },
    }


def _git_activity(project_path: str, since: str, until: str) -> Dict[str, Any]:
    """Commits of the project inside the period: the verifiable code/docs work.

    This is the honest counterweight of the task list: a closed card with no
    commit behind it is reported as "no commit recorded" instead of being
    presented as delivered code. A non-git project reports unavailable.
    """
    path = str(project_path or "")
    if not path or not os.path.isdir(os.path.join(path, ".git")):
        return {"available": False, "commits": 0, "recent": []}
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                path,
                "log",
                "--since=%sT00:00:00" % since,
                "--until=%sT23:59:59" % until,
                "--pretty=%h %s",
                "-n",
                "50",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as ex:
        logger.debug("assistant_workspace: git log failed for '%s': %s", path, ex)
        return {"available": False, "commits": 0, "recent": []}
    if result.returncode != 0:
        return {"available": False, "commits": 0, "recent": []}
    lines = [line.strip() for line in (result.stdout or "").splitlines() if line.strip()]
    return {
        "available": True,
        "commits": len(lines),
        "recent": lines[:REPORT_MAX_COMMITS],
    }


def _report_summary(
    window: Dict[str, Any], totals: Dict[str, Any], body: Dict[str, Any]
) -> str:
    """3-5 spoken sentences: what really happened, or that nothing happened."""
    label = window["label"]
    if not totals["has_data"]:
        return (
            "I have no data for %s: no task moved in that period, so I am not "
            "going to invent a report. Widen the period and ask me again." % label
        )
    sentences = [
        "In %s %s task(s) moved in %s project(s)."
        % (label, totals["tasks_in_period"], totals["projects"]),
        "%s closed: %s with delivered work and %s with no evidence of work."
        % (
            totals["closed"],
            totals["delivered"],
            totals["closed_without_evidence"],
        ),
    ]
    if totals["in_progress"] or totals["failed"]:
        sentences.append(
            "%s still in progress and %s failed or blocked."
            % (totals["in_progress"], totals["failed"])
        )
    if body["failed_tasks"]:
        first = body["failed_tasks"][0]
        reason = str(
            first.get("process_error")
            or (first.get("latest_message") or {}).get("error")
            or ""
        ).strip()
        sentences.append(
            "The first failure is \u201c%s\u201d%s"
            % (
                first.get("name") or "(unnamed)",
                ": %s." % reason[:120] if reason else ".",
            )
        )
    if totals["commits"]:
        sentences.append(
            "The projects recorded %s commit(s) in that period." % totals["commits"]
        )
    else:
        sentences.append(
            "No commit was recorded in the period, so check the closed tasks "
            "before calling them done."
        )
    if totals["not_started"]:
        sentences.append("%s task(s) were never started." % totals["not_started"])
    return " ".join(sentences[:5])


def _report(
    settings: Any,
    session: Any,
    period: str = "",
    days: int = 0,
    project_ref: str = "",
    limit: int = 10,
) -> ToolResponse:
    """Daily/evolution report: what was really done in a period, by project.

    The rows come from the cross-project task read model, so the numbers match
    the Tasks screen. Each row is classified by evidence
    (:func:`_report_evidence`) and every project contributes its commits in the
    period, the only way to tell delivered code/docs from a card somebody just
    moved to *done*.
    """
    window = _report_window(period, days)
    user = getattr(session, "user", None)
    scope: List[str] = []
    if str(project_ref or "").strip():
        project = _resolve_project(project_ref, settings=settings, user=user)
        if project is None:
            return ToolResponse(
                "I could not find a project called \u201c%s\u201d." % project_ref,
                _json(
                    {
                        "ok": False,
                        "reason": "project_not_found",
                        "project": project_ref,
                    }
                ),
            )
        scope = [_project_id(project)]

    if not scope:
        # No explicit project: the report is scoped to the project this turn
        # runs in (itself + descendants + linked projects), never to every
        # project of the installation. An empty settings means there is no
        # project context at all, and the previous behaviour is kept.
        scope = _isolation_project_ids(settings)

    try:
        rows = _task_board_service(user, settings).load_tasks(scope or None) or []
    except Exception as ex:  # noqa: BLE001 - a report must degrade, not kill the call
        logger.warning("assistant_workspace: report cannot load tasks: %s", ex)
        rows = []

    in_window: List[Dict[str, Any]] = []
    for row in rows:
        moment = _report_day(
            row.get("last_activity_at") or row.get("updated_at") or row.get("created_at")
        )
        if moment is None or moment < window["since"] or moment > window["until"]:
            continue
        in_window.append(row)

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "delivered": [],
        "closed_without_evidence": [],
        "in_progress": [],
        "failed": [],
        "not_started": [],
    }
    projects: Dict[str, Dict[str, Any]] = {}
    by_status: Dict[str, int] = {}
    for row in in_window:
        evidence = _report_evidence(row)
        buckets[evidence].append(row)
        status = str(row.get("status") or "todo").lower()
        by_status[status] = by_status.get(status, 0) + 1
        key = str(row.get("project_id") or "")
        entry = projects.setdefault(
            key,
            {
                "project_id": key,
                "project_name": row.get("project_name") or key,
                "tasks": 0,
                "by_status": {},
                "by_evidence": {name: 0 for name in buckets},
                "git": {"available": False, "commits": 0, "recent": []},
            },
        )
        entry["tasks"] += 1
        entry["by_status"][status] = entry["by_status"].get(status, 0) + 1
        entry["by_evidence"][evidence] += 1

    catalog = _catalog(user)
    for entry in projects.values():
        project_settings = catalog.get(entry["project_id"])
        if project_settings is None and _project_id(settings) == entry["project_id"]:
            project_settings = settings
        entry["git"] = _git_activity(
            str(getattr(project_settings, "abs_project_path", "") or ""),
            window["since_iso"],
            window["until_iso"],
        )

    closed = buckets["delivered"] + buckets["closed_without_evidence"]
    totals = {
        "tasks_in_period": len(in_window),
        "closed": len(closed),
        "delivered": len(buckets["delivered"]),
        "closed_without_evidence": len(buckets["closed_without_evidence"]),
        "in_progress": len(buckets["in_progress"]),
        "failed": len(buckets["failed"]),
        "not_started": len(buckets["not_started"]),
        "projects": len(projects),
        "commits": sum(
            int((entry.get("git") or {}).get("commits") or 0)
            for entry in projects.values()
        ),
        "has_data": bool(in_window),
    }

    rows_limit = max(1, min(int(limit or 10), REPORT_MAX_ROWS))

    def compact(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ordered = sorted(
            items,
            key=lambda item: str(
                item.get("last_activity_at") or item.get("updated_at") or ""
            ),
            reverse=True,
        )
        return [_report_row(item) for item in ordered[:rows_limit]]

    body = {
        "ok": True,
        "period": {
            "key": window["period"],
            "label": window["label"],
            "days": window["days"],
            "since": window["since_iso"],
            "until": window["until_iso"],
        },
        "totals": totals,
        "by_status": dict(
            sorted(by_status.items(), key=lambda item: (-item[1], item[0]))
        ),
        "projects": sorted(
            projects.values(),
            key=lambda entry: (-entry["tasks"], entry["project_name"]),
        ),
        "closed_tasks": compact(closed),
        "in_progress_tasks": compact(buckets["in_progress"]),
        "failed_tasks": compact(buckets["failed"]),
        "not_started_tasks": compact(buckets["not_started"]),
    }
    return ToolResponse(_report_summary(window, totals, body), _json(body))


def _payload_of(raw: Any) -> Dict[str, Any]:
    """Parse a tool ``llm_response`` into a dict, tolerating anything else."""
    try:
        payload = json.loads(raw or "")
    except (TypeError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _created_task_id(result: Any) -> str:
    """Id of the task inside a ``create_task`` response, or ``""``."""
    payload = _payload_of(getattr(result, "llm_response", ""))
    task = payload.get("task")
    if isinstance(task, dict) and task.get("id"):
        return str(task["id"])
    tasks = payload.get("tasks")
    if isinstance(tasks, list) and tasks and isinstance(tasks[0], dict):
        return str(tasks[0].get("id") or "")
    return ""


def _task_failed(result: Any) -> bool:
    """True when a ``project_manager`` response reports a failure."""
    return (getattr(result, "user_response", "") or "").startswith("❌") or str(
        getattr(result, "llm_response", "") or ""
    ).lower().startswith("error")


def _stamp_notification(project: Any, chat_id: str) -> None:
    """Mark a task created by voice so its completion reports back.

    The work runs in the task chat, not in the call: without this stamp the
    assistant would never learn that the task it created has finished. The stamp
    also records the project that owns the call, so the notification is written
    where the next call will look for it even for a cross-project task.
    """
    if not chat_id:
        return
    try:
        from codx.junior.voice.notifications import stamp_task_notification

        stamp_task_notification(project, chat_id)
    except Exception as ex:  # noqa: BLE001 - a stamp must never break the call
        logger.debug("assistant_workspace: notification stamp failed: %s", ex)


def _harness_session(
    project: Any, *, name: str = "", description: str = "", profiles: Any = None
) -> Dict[str, Any]:
    """Create the task as a harness session of *project*.

    A task created by voice is work the user follows in the harness view, so it
    is created by :class:`~codx.junior.harness.sessions.HarnessSessionService`
    and not by ``project_manager``: the session lands on the ``Harness`` board,
    carries the harness tag/descriptor and the harness brief, and the harness
    sidebar receives the created event. A plain board card is a task but NOT a
    harness session, so ``GET /api/harness/sessions`` never listed it and the
    work could not be followed in harness mode.

    Args:
        project: Settings of the project that must do the work.
        name: Task/session title.
        description: The ticket (the first user message of the session).
        profiles: Profiles for the session (``codx-junior`` first).

    Returns:
        The session summary of the created chat.
    """
    from codx.junior.harness.sessions import HarnessSessionService

    service = HarnessSessionService(
        settings=project, chat_manager=_chat_manager(project)
    )
    return service.create(
        str(description or "").strip() or str(name or "").strip(),
        name=str(name or "").strip() or None,
        profiles=list(profiles or []),
        workspace=VOICE_TASK_WORKSPACE,
    )


async def _apply_task_details(
    project: Any,
    chat_id: str,
    *,
    board: str = "",
    column: str = "",
    priority: str = "",
    assignees: Optional[List[str]] = None,
) -> str:
    """Honour an explicit destination/priority on the created session.

    The session is created on the ``Harness`` board; when the user names a
    board, a column, a priority or an assignee those fields are applied with the
    same ``project_manager`` validation the board UI uses. Membership of the
    harness list is the harness tag, never the board, so a moved session stays
    visible in harness mode.

    Returns:
        A warning line, or ``''`` when nothing had to be applied.
    """
    details = {
        "board": board or None,
        "column": column or None,
        "priority": priority or None,
        "assignees": assignees or None,
    }
    details = {key: value for key, value in details.items() if value}
    if not chat_id or not details:
        return ""
    try:
        result = await project_manager(
            action="update_task",
            chat_id=chat_id,
            settings=project,
            session=None,
            **details,
        )
    except Exception as ex:  # noqa: BLE001 - a move must never break the call
        logger.warning(
            "assistant_workspace: could not update task '%s': %s", chat_id, ex
        )
        return f"⚠️ Could not apply {', '.join(sorted(details))}: {ex}"
    if _task_failed(result):
        return f"⚠️ {result.user_response}"
    return ""


async def _create_harness_task(
    project: Any,
    *,
    name: str = "",
    description: str = "",
    board: str = "",
    column: str = "",
    priority: str = "",
    assignees: Optional[List[str]] = None,
    profiles: Optional[List[str]] = None,
    start: bool = False,
) -> ToolResponse:
    """Create a voice task AS a harness session and start it when asked.

    The answer states that the task lives in the harness, so a spoken "create a
    task for X" ends with the user knowing where to follow the work. With
    ``start=True`` the first turn is queued in the background
    (:func:`_start_created_task`) and the card is never left unworked.
    """
    text = str(description or "").strip() or str(name or "").strip()
    if not text:
        return ToolResponse(
            "I need a name and a description to create the task.",
            _json({"ok": False, "reason": "name_and_description_required"}),
        )
    selected = _voice_profiles(profiles)
    try:
        session = _harness_session(
            project, name=name, description=text, profiles=selected
        )
    except Exception as ex:  # noqa: BLE001 - report, never break the voice turn
        logger.warning(
            "assistant_workspace: cannot create the harness session: %s", ex
        )
        return ToolResponse(
            f"❌ I could not create the task: {ex}",
            _json({"ok": False, "reason": "create_failed", "error": str(ex)}),
        )

    chat_id = str(session.get("session_id") or "")
    task = {
        "id": chat_id,
        "name": session.get("name") or name,
        "board": session.get("board"),
        "column": session.get("column"),
        "status": session.get("status"),
        "phase": session.get("phase"),
        "harness": True,
        "profiles": selected,
    }
    created = ToolResponse(
        f"✅ Task created in the harness: **{task['name']}** "
        f"(`{task['board'] or 'Harness'}` / `{task['column'] or 'Working'}`) — "
        "follow it in the harness view.",
        _json({"status": "created", "task": task, "session": session}),
    )
    warning = await _apply_task_details(
        project,
        chat_id,
        board=board,
        column=column,
        priority=priority,
        assignees=assignees,
    )
    if warning:
        created = ToolResponse(
            f"{created.user_response}\n{warning}", created.llm_response
        )
    # The user must hear about it when the background work ends.
    _stamp_notification(project, chat_id)
    if not start:
        return created
    return await _start_created_task(project, created)


async def _queue_task_turn(
    project: Any, chat_id: str, comment: str = ""
) -> ToolResponse:
    """Run the first turn of ``chat_id`` in the background.

    Starting a task is the operation the board manager and the UI already use:
    ``request_changes`` with ``wait=False`` appends the instruction and lets the
    engine work in the background, so the voice turn answers immediately. A
    failure is returned as a ``ToolResponse`` instead of raising, because a task
    that could not be started must never break the call.
    """
    try:
        return await project_manager(
            action="request_changes",
            chat_id=chat_id,
            comment=(comment or "").strip() or "Please work on this task.",
            wait=False,
            settings=project,
        )
    except Exception as ex:  # noqa: BLE001 - never break the voice turn
        logger.warning("assistant_workspace: could not start task '%s': %s", chat_id, ex)
        return ToolResponse(f"❌ {ex}", _json({"status": "error", "error": str(ex)}))


async def _start_created_task(
    project: Any, created: ToolResponse, *, comment: str = ""
) -> ToolResponse:
    """Start the turn of a task the assistant has just created.

    ``create_task`` stamps :data:`VOICE_TASK_PROFILES` on the card, but a profile
    only works when the engine runs: a task created by voice must not wait for
    somebody to open it. The first turn is queued right away and the answer
    states it, so the model can tell the user the work has already started.
    """
    payload = _payload_of(created.llm_response)
    chat_id = _created_task_id(created)
    if not chat_id:
        payload.update({"started": False, "start_reason": "task_id_not_returned"})
        return ToolResponse(created.user_response, _json(payload))

    queued = await _queue_task_turn(project, chat_id, comment)
    if _task_failed(queued):
        payload.update(
            {"started": False, "start_reason": "start_failed", "task_id": chat_id}
        )
        return ToolResponse(
            f"{created.user_response}\n⚠️ The task was created but I could not "
            f"start it: {queued.user_response}",
            _json(payload),
        )
    payload.update(
        {
            "started": True,
            "task_id": chat_id,
            "project": _project_ref(project, None),
        }
    )
    return ToolResponse(
        f"{created.user_response}\n▶️ Started in the background under the "
        f"{VOICE_TASK_PROFILES[0]} profile: the work runs in the task chat, not "
        "in this call.",
        _json(payload),
    )


async def _task_action(
    action: str,
    project: Any,
    *,
    task: str = "",
    board: str = "",
    column: str = "",
    status: str = "",
    query: str = "",
    limit: int = 10,
    name: str = "",
    description: str = "",
    priority: str = "",
    progress: Optional[int] = None,
    assignees: Optional[List[str]] = None,
    profiles: Optional[List[str]] = None,
    start: bool = False,
) -> ToolResponse:
    """Delegate a read/write task operation to the project manager.

    A creation is never delegated to ``project_manager``: it becomes a harness
    session (:func:`_create_harness_task`) stamped with
    :data:`VOICE_TASK_PROFILES`, so the work is visible in the harness view and
    runs under the ``codx-junior`` profile. With ``start=True`` the first turn of
    the created task is queued immediately, so "create a task for X" also means
    "X is being worked on". Every other action (list/get/update) keeps using the
    project manager, which is what validates boards, columns and states.
    """
    if action == "create_task":
        return await _create_harness_task(
            project,
            name=name,
            description=description,
            board=board,
            column=column,
            priority=priority,
            assignees=assignees,
            profiles=profiles,
            start=start,
        )
    tasks = _tasks(project)
    chat_id = ""
    if action in ("get_task", "update_task"):
        matches = _task_match(tasks, task)
        if not matches:
            return ToolResponse(
                f"I could not find a task called “{task}” in {_project_name(project)}.",
                _json(
                    {
                        "ok": False,
                        "reason": "task_not_found",
                        "project": _project_name(project),
                        "task": task,
                        "available": [
                            {"id": item.id, "name": item.name} for item in tasks[:12]
                        ],
                    }
                ),
            )
        if len(matches) > 1:
            return ToolResponse(
                f"“{task}” matches more than one task: "
                + ", ".join(f"“{item.name}”" for item in matches[:5])
                + ". Which one?",
                _json(
                    {
                        "ok": False,
                        "reason": "ambiguous_task",
                        "candidates": [
                            {"id": item.id, "name": item.name} for item in matches[:10]
                        ],
                    }
                ),
            )
        chat_id = str(matches[0].id)

    kwargs: Dict[str, Any] = {
        "action": action,
        "settings": project,
        "session": None,
        "chat_id": chat_id or None,
        "name": name or None,
        "description": description or None,
        "board": board or None,
        "column": column or None,
        "status": status or None,
        "query": query or None,
        "limit": max(1, min(int(limit or 10), 50)),
        "priority": priority or None,
        "progress": progress,
        "assignees": assignees or None,
        "profiles": profiles or None,
    }
    result = await project_manager(**{k: v for k, v in kwargs.items() if v is not None})
    if action == "get_task" and result.llm_response:
        # A task conversation can be long. The voice model only needs the state
        # and the recent messages to answer a spoken question.
        try:
            payload = json.loads(result.llm_response)
            messages = payload.get("messages") or []
            payload["messages"] = [
                {
                    "role": str(item.get("role") or ""),
                    "content": str(item.get("content") or "")[:600],
                }
                for item in messages[-8:]
            ]
            payload["messages_total"] = len(messages)
            return ToolResponse(
                f"{payload.get('name') or 'The task'}: {payload.get('status') or '-'} "
                f"on {payload.get('board') or '-'}/{payload.get('column') or '-'}.",
                _json(payload),
            )
        except (ValueError, TypeError, AttributeError):
            pass
    return ToolResponse(result.user_response, result.llm_response)


async def _start_task(
    project: Any,
    *,
    task: str = "",
    name: str = "",
    description: str = "",
    board: str = "",
    column: str = "",
    priority: str = "",
    assignees: Optional[List[str]] = None,
    profiles: Optional[List[str]] = None,
) -> ToolResponse:
    """Create (when needed) and process a task through the project engine."""
    chat_id = ""
    if task:
        matches = _task_match(_tasks(project), task)
        if not matches:
            return ToolResponse(
                f"I could not find a task called “{task}” in {_project_name(project)}.",
                _json({"ok": False, "reason": "task_not_found", "task": task}),
            )
        if len(matches) > 1:
            return ToolResponse(
                f"“{task}” matches more than one task: "
                + ", ".join(f"“{item.name}”" for item in matches[:5])
                + ". Which one?",
                _json(
                    {
                        "ok": False,
                        "reason": "ambiguous_task",
                        "candidates": [
                            {"id": item.id, "name": item.name} for item in matches[:10]
                        ],
                    }
                ),
            )
        chat_id = str(matches[0].id)
        comment = description or "Please work on this task."
    else:
        if not name or not description:
            return ToolResponse(
                "To start a new task I need a name and a complete description.",
                _json({"ok": False, "reason": "name_and_description_required"}),
            )
        created = await _task_action(
            "create_task",
            project,
            name=name,
            description=description,
            board=board,
            column=column,
            priority=priority,
            assignees=assignees,
            profiles=profiles,
        )
        try:
            payload = json.loads(created.llm_response)
            chat_id = str((payload.get("task") or {}).get("id") or "")
        except (ValueError, TypeError):
            chat_id = ""
        if not chat_id:
            return created
        comment = description

    result = await _queue_task_turn(project, chat_id, comment)
    if _task_failed(result):
        return ToolResponse(
            "I could not start the task: %s" % result.user_response,
            result.llm_response or result.user_response,
        )
    body = {
        "ok": True,
        "started": True,
        "task_id": chat_id,
        "project": _project_ref(project, None),
        "note": result.llm_response or result.user_response,
    }
    return ToolResponse(
        "I started the task. It is running in the background; you can ask me for "
        "its status later.",
        _json(body),
    )


def _open_project(settings: Any, project_ref: str, session: Any) -> ToolResponse:
    project = _resolve_project(
        project_ref, settings=settings, user=getattr(session, "user", None)
    )
    if project is None:
        return ToolResponse(
            f"I could not find a project called “{project_ref}”.",
            _json({"ok": False, "reason": "project_not_found"}),
        )
    if _voice_call_active(settings):
        return ToolResponse(
            "I can read or change that project, but I cannot switch the screen "
            "while the voice call is open: the call is attached to this "
            "project. Tell me what to change, or end the call and ask me to open it.",
            _json(
                {
                    "ok": False,
                    "reason": "voice_call_active",
                    "project": _project_ref(project, settings),
                }
            ),
        )
    _emit_ui(
        {
            "action": "open_project",
            "target": _project_id(project) or _project_name(project),
            "project_id": _project_id(project),
            "project_name": _project_name(project),
            "chat_id": None,
            "codx_path": str(getattr(settings, "codx_path", "") or ""),
        }
    )
    return ToolResponse(
        f"Opening {_project_name(project)}.",
        _json({"ok": True, "dispatched": True, "project": _project_ref(project, settings)}),
    )


def _open_task(settings: Any, project: Any, task_ref: str) -> ToolResponse:
    if (
        _voice_call_active(settings)
        and _project_id(project)
        and _project_id(project) != _project_id(settings)
    ):
        return ToolResponse(
            "I can read or update that task, but opening another project's screen "
            "would detach this call. Tell me what to change here, or end the call "
            "and ask me to open it.",
            _json(
                {
                    "ok": False,
                    "reason": "voice_call_active",
                    "project": _project_ref(project, settings),
                }
            ),
        )
    tasks = _tasks(project)
    matches = _task_match(tasks, task_ref)
    if not matches:
        return ToolResponse(
            f"I could not find a task called “{task_ref}” in {_project_name(project)}.",
            _json({"ok": False, "reason": "task_not_found"}),
        )
    if len(matches) > 1:
        return ToolResponse(
            f"“{task_ref}” matches more than one task: "
            + ", ".join(f"“{item.name}”" for item in matches[:5])
            + ". Which one?",
            _json(
                {
                    "ok": False,
                    "reason": "ambiguous_task",
                    "candidates": [
                        {"id": item.id, "name": item.name} for item in matches[:10]
                    ],
                }
            ),
        )
    target = matches[0]
    _emit_ui(
        {
            "action": "open_chat",
            "target": str(target.id),
            "project_id": _project_id(project),
            "chat_name": target.name or "",
            "project_name": _project_name(project),
            "chat_id": None,
            "codx_path": str(getattr(settings, "codx_path", "") or ""),
        }
    )
    return ToolResponse(
        f"Opening “{target.name}”.",
        _json(
            {
                "ok": True,
                "dispatched": True,
                "task": {
                    "id": target.id,
                    "name": target.name,
                    "project_id": _project_id(project),
                },
            }
        ),
    )


def _open_screen(settings: Any, session: Any, screen: str) -> ToolResponse:
    destination = str(screen or "").strip()
    if not destination:
        return ToolResponse("Which screen should I open?", _json({"ok": False}))
    result = ui_action(
        action="navigate",
        target=destination,
        settings=settings,
        session=session,
    )
    payload = json.loads(result.llm_response) if result.llm_response else {}
    payload["screen"] = destination
    return ToolResponse(result.user_response, _json(payload))


async def assistant_workspace(
    action: str,
    project: str = "",
    task: str = "",
    board: str = "",
    column: str = "",
    status: str = "",
    query: str = "",
    limit: int = 10,
    period: str = "",
    days: int = 0,
    name: str = "",
    description: str = "",
    priority: str = "",
    progress: Optional[int] = None,
    assignees: Optional[List[str]] = None,
    profiles: Optional[List[str]] = None,
    screen: str = "",
    settings: Any = None,
    session: Any = None,
    **kwargs: Any,
) -> ToolResponse:
    """Inspect and manage the workspace for the voice assistant.

    Args:
        action: One of :data:`ASSISTANT_ACTIONS` (aliases accepted).
        project: Project name/id (defaults to the call's project).
        task: Task id/name for get/update/open.
        board: Board filter/destination.
        column: Column/status filter/destination.
        status: Task status filter/update.
        query: Free-text task filter, or the support question.
        limit: Maximum items.
        period: Time filter of `report`: 'today', 'yesterday', 'last_2_days'
            (default), 'week', 'YYYY-MM-DD..YYYY-MM-DD' or a single day.
        days: Length of the `report` period in days; overrides `period`.
        name: New/updated task name.
        description: New task description.
        priority: high/medium/low.
        progress: Completion percentage.
        assignees: Usernames.
        profiles: Extra profiles of a created task. The ``codx-junior`` profile,
            which does the background work, is always added.
        screen: App key for open_screen.
        settings: Project settings injected by the runtime.
        session: Project session injected by the runtime.
        **kwargs: Extra injected values (ignored).

    Returns:
        ToolResponse with a short spoken line and JSON for the model.
    """
    raw_action = str(action or "").strip().lower()
    resolved = ACTION_ALIASES.get(raw_action, raw_action)
    if resolved not in ASSISTANT_ACTIONS:
        return ToolResponse(
            f"I don't know how to do “{action}”.",
            _json(
                {
                    "ok": False,
                    "reason": "unknown_action",
                    "valid": ASSISTANT_ACTIONS,
                }
            ),
        )
    active_settings = settings
    if active_settings is None:
        active_settings = getattr(session, "settings", None)

    try:
        if resolved == "overview":
            return _overview(active_settings, session, limit)
        if resolved == "list_projects":
            return _list_projects(active_settings, limit, session)
        if resolved == "support":
            return ToolResponse(
                "Searching the codx-junior documentation.",
                _json({"ok": True, "support": _support_docs(query or name)}),
            )
        if resolved == "report":
            return _report(
                active_settings,
                session,
                period=period or str(kwargs.get("range") or ""),
                days=days,
                project_ref=project,
                limit=limit,
            )

        target_project = _resolve_project(
            project, settings=active_settings, user=getattr(session, "user", None)
        )
        if resolved in ("project_status", "list_tasks", "get_task", "create_task",
                        "update_task", "start_task", "open_task") and target_project is None:
            return ToolResponse(
                f"I could not find a project called “{project}”.",
                _json({"ok": False, "reason": "project_not_found", "project": project}),
            )

        if resolved == "project_status":
            return _project_status(active_settings, project, limit, session)
        if resolved == "list_tasks":
            return await _task_action(
                "list_tasks",
                target_project,
                board=board,
                column=column,
                status=status,
                query=query,
                limit=limit,
            )
        if resolved == "get_task":
            return await _task_action("get_task", target_project, task=task)
        if resolved == "create_task":
            if not name or not description:
                return ToolResponse(
                    "I need a name and a description to create the task.",
                    _json({"ok": False, "reason": "name_and_description_required"}),
                )
            return await _task_action(
                "create_task",
                target_project,
                name=name,
                description=description,
                board=board,
                column=column,
                priority=priority,
                assignees=assignees,
                profiles=profiles,
                start=True,
            )
        if resolved == "update_task":
            if not task:
                return ToolResponse(
                    "Which task should I update?",
                    _json({"ok": False, "reason": "task_required"}),
                )
            return await _task_action(
                "update_task",
                target_project,
                task=task,
                board=board,
                column=column,
                status=status,
                priority=priority,
                progress=progress,
                assignees=assignees,
            )
        if resolved == "start_task":
            return await _start_task(
                target_project,
                task=task,
                name=name,
                description=description,
                board=board,
                column=column,
                priority=priority,
                assignees=assignees,
                profiles=profiles,
            )
        if resolved == "open_project":
            return _open_project(active_settings, project, session)
        if resolved == "open_task":
            return _open_task(active_settings, target_project, task)
        if resolved == "open_screen":
            return _open_screen(active_settings, session, screen)
    except Exception as ex:  # noqa: BLE001 - a tool must never kill the call
        logger.warning("assistant_workspace '%s' failed: %s", action, ex, exc_info=True)
        return ToolResponse(
            "I could not complete that: %s" % ex,
            _json({"ok": False, "reason": "exception", "error": str(ex)}),
        )

    return ToolResponse(
        "I did not understand that workspace request.",
        _json({"ok": False, "reason": "unhandled_action", "action": resolved}),
    )
