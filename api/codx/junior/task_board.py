"""
Cross-project task table service.

The **Tasks** screen used to open a single board. Product-wise the task list is
now the general working queue of the installation: the latest tasks of **every
board of every project** the user can see, in one paged table. Each row carries
the board and column it belongs to, so the table itself is the navigation
surface: clicking a board opens that board in its project.

Board ownership
---------------
Boards are managed by teams. A board may carry ``team_id`` explicitly (set from
the board settings); when it does not, the owning team of the project is used.
The team lead is the person responsible for the board, exactly as the product
rule states, and is resolved live from the company document so a lead change is
reflected immediately.

The service is intentionally read-only and independent from the removed
management dashboard: it does not compute budgets, forecasts or attention
queues, it just serves the table.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time

from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

from codx.junior.model.tasks import (
    GlobalTask,
    GlobalTaskPage,
    TaskBoardRef,
    TaskMetrics,
    TaskOverview,
    TaskOverviewBoard,
    TaskOverviewPoint,
    TaskOverviewStatus,
    TaskOverviewTotals,
    TaskPlan,
    TaskPlanAlarm,
    TaskPlanBucket,
    TaskPlanBoard,
    TaskPlanColumn,
    TaskPlanPerson,
    TaskPlanPrediction,
)

logger = logging.getLogger(__name__)

#: Stable colours used by the project chip of the table.
PROJECT_COLORS = (
    "#e2419f",
    "#6366f1",
    "#0ea5e9",
    "#10b981",
    "#f59e0b",
    "#ef4444",
    "#8b5cf6",
    "#14b8a6",
)

#: Default page size of the task table.
DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100

#: A task inactive for this many days is clearly marked as old in Follow-up.
OLD_TASK_DAYS = 7

#: Statuses that close a task: they never appear in the open backlog.
CLOSED_STATUSES = {"done", "closed", "completed", "released", "rejected", "cancelled"}

#: A deadline this many days away (or closer) raises an early alarm.
DUE_SOON_DAYS = 3

#: Statuses that mean "being worked on" (a task in flight).
ACTIVE_STATUSES = {"doing", "in_progress", "in progress", "progress", "review", "in_review"}

#: Statuses that mean the work is stopped and needs a decision.
BLOCKED_STATUSES = {"onhold", "on_hold", "on hold", "hold", "blocked", "paused"}

#: How many alarms the Planning view receives (counters cover the whole set).
MAX_PLAN_ALARMS = 40

#: Severity order used to sort alarms (lower = more urgent).
ALARM_SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}

#: Statuses that mean the work is DONE. `rejected` / `cancelled` close a task
#: without being work delivered, so they stay out of every completion figure.
DONE_STATUSES = {"done", "closed", "completed", "released"}

#: Display label of each status in the Work overview distribution.
OVERVIEW_STATUS_LABELS = {
    "todo": "To do",
    "backlog": "Backlog",
    "doing": "In progress",
    "in_progress": "In progress",
    "in progress": "In progress",
    "progress": "In progress",
    "review": "In review",
    "in_review": "In review",
    "onhold": "On hold",
    "on_hold": "On hold",
    "on hold": "On hold",
    "blocked": "Blocked",
    "done": "Done",
    "closed": "Closed",
    "completed": "Completed",
    "released": "Released",
    "rejected": "Rejected",
    "cancelled": "Cancelled",
}

# ---------------------------------------------------------------------------
# Short-lived read cache
#
# Building the table means: discover the projects, read the board document of
# every project and list every chat. On a real installation that is seconds of
# work (measured: ~0.7 s project discovery, ~1.9 s board catalogue, ~5.6 s task
# load) and it was paid again on every page, filter change and view switch —
# which is why the Tasks and Board-management screens felt slow.
#
# The read model is therefore cached for a few seconds and invalidated as a
# whole whenever a board is written (version bump, so a stale entry can never
# be served after a mutation).
# ---------------------------------------------------------------------------

#: How long a built read model stays valid.
CACHE_TTL_SECONDS = 20.0

_CACHE_LOCK = threading.Lock()
_CACHE: Dict[str, Tuple[int, float, Any]] = {}
_CACHE_VERSION = 0
#: Bounded so a pathological key space cannot grow without limit.
_CACHE_MAX_ENTRIES = 96


def invalidate_task_cache() -> None:
    """Invalidate every cached read model (call after any task/board write)."""
    global _CACHE_VERSION
    with _CACHE_LOCK:
        _CACHE_VERSION += 1
        _CACHE.clear()


def _cache_get(key: str) -> Any:
    """Return the cached value of ``key``, or ``None`` when missing/stale."""
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
    if entry is None:
        return None
    version, expires_at, value = entry
    if version != _CACHE_VERSION or expires_at < time.time():
        return None
    return value


def _cache_put(key: str, value: Any, ttl: float = CACHE_TTL_SECONDS) -> Any:
    """Store ``value`` under ``key`` and return it (call sites stay one-liners)."""
    with _CACHE_LOCK:
        if len(_CACHE) >= _CACHE_MAX_ENTRIES:
            _CACHE.clear()
        _CACHE[key] = (_CACHE_VERSION, time.time() + ttl, value)
    return value


def _scope_key(user: Any) -> str:
    """Cache namespace of a user (admins share one, others stay isolated)."""
    username = getattr(user, "username", "") or ""
    role = getattr(user, "role", "") or ""
    if not username or role == "admin":
        return "admin"
    return f"user:{username}"


def _clean(value: Any) -> str:
    """Return *value* as a trimmed string."""
    return "" if value is None else str(value).strip()


def _iso(value: Any) -> str:
    """Render a datetime/string task timestamp as an ISO-ish string."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    return _clean(value)


def _timestamp(value: Any) -> float:
    """Parse a task timestamp into a comparable number (0 when invalid)."""
    if isinstance(value, datetime):
        return value.timestamp()
    text = _clean(value)
    if not text:
        return 0.0
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        try:
            return datetime.strptime(text, "%Y-%m-%d %H:%M:%S.%f").timestamp()
        except ValueError:
            try:
                return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").timestamp()
            except ValueError:
                return 0.0


def _date(value: Any) -> Optional[date]:
    """Parse a date-ish value (or None)."""
    text = _clean(value)[:10]
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


class TaskBoardService:
    """
    Read model of the cross-project task table.

    Args:
        user: Authenticated user. Non-admins only see their projects.
        settings: Project context. When present the read model is confined to
            that project's isolation scope (itself + descendants + linked
            projects), so a Tasks screen opened from a project can never show
            another project's cards.
    """

    def __init__(self, user: Any = None, settings: Any = None):
        self.user = user
        self.settings = settings
        self._projects: Optional[List[Any]] = None
        self._company_teams: Optional[Dict[str, Dict[str, Any]]] = None
        self._project_teams: Optional[Dict[str, str]] = None
        self._boards: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._tasks: Optional[List[Dict[str, Any]]] = None
        # Task rows already built for one project scope, keyed by the scope.
        self._scoped_tasks: Dict[str, List[Dict[str, Any]]] = {}
        # Lower-case names of the AI profiles of each project (_profile_names).
        self._profile_names_by_project: Dict[str, set] = {}

    # ------------------------------------------------------------------
    # Catalogs
    # ------------------------------------------------------------------
    def _load_projects(self) -> List[Any]:
        """Resolve the projects visible to the user (admin = every project)."""
        if self._projects is not None:
            return self._projects
        cache_key = f"projects::{_scope_key(self.user)}"
        if self.settings is not None:
            # A scoped instance must never reuse the cross-project cache.
            cache_key = f"{cache_key}::isolation::{_scope_key(self.settings)}"
        cached = _cache_get(cache_key)
        if cached is not None:
            self._projects = cached
            return cached
        try:
            # Lazy import: the project/settings stack pulls the AI configuration,
            # and the read model must stay importable from small tests and
            # scripts that only exercise the table.
            from codx.junior.project.project_discover import (
                find_all_projects,
                find_all_user_projects,
            )

            if self.user is not None and getattr(self.user, "role", "") != "admin":
                projects = list(find_all_user_projects(self.user))
            else:
                projects = list((find_all_projects() or {}).values())
        except Exception as ex:  # noqa: BLE001 - discovery must never break the table
            logger.exception("task table: project discovery failed: %s", ex)
            projects = []
        self._projects = [
            settings for settings in projects
            if getattr(settings, "codx_path", None) and getattr(settings, "project_id", None)
        ]
        if self.settings is not None:
            # Project isolation: a turn/screen working on one project only ever
            # sees that project, its descendants and the projects linked to it.
            from codx.junior.project.project_discover import scope_to_isolation_scope

            self._projects = scope_to_isolation_scope(self.settings, self._projects)
        return _cache_put(cache_key, self._projects)

    def project_dicts(self) -> List[Dict[str, Any]]:
        """Projects offered by the table filters."""
        return [
            {
                "id": settings.project_id,
                "name": getattr(settings, "project_name", "") or settings.project_id,
                "color": PROJECT_COLORS[index % len(PROJECT_COLORS)],
            }
            for index, settings in enumerate(self._load_projects())
        ]

    def _load_company_catalog(self) -> None:
        """
        Load team names/leads and the owning team of each company project.

        The company is the top-level entity, so this is where a board's
        responsibility comes from. Failures are tolerated: a task table without
        company data is still usable.
        """
        if self._company_teams is not None:
            return
        teams: Dict[str, Dict[str, Any]] = {}
        project_teams: Dict[str, str] = {}
        try:
            from codx.junior.company.manager import CompanyManager

            manager = CompanyManager()
            for company_id in manager.store.list_ids():
                try:
                    company = manager.get_company(company_id)
                except Exception:
                    continue
                for team in company.teams:
                    teams.setdefault(
                        team.id,
                        {
                            "id": team.id,
                            "name": team.name,
                            "lead_kind": team.lead_kind,
                            "lead_name": team.lead_name,
                            "company_id": company.id,
                            "company_name": company.name,
                        },
                    )
                for project in company.projects:
                    if project.team_id and project.project_id not in project_teams:
                        project_teams[project.project_id] = project.team_id
        except Exception as ex:  # noqa: BLE001 - optional context
            logger.debug("task table: company catalog unavailable: %s", ex)
        self._company_teams = teams
        self._project_teams = project_teams

    def _board_catalog(self, settings: Any) -> Dict[str, Dict[str, Any]]:
        """Load the board documents of one project, keyed by lower-case title."""
        project_id = settings.project_id
        cached = self._boards.get(project_id)
        if cached is not None:
            return cached
        # The board document of a big installation is expensive to parse and it
        # is shared by every request: cache it by project.
        cache_key = f"catalog::{project_id}"
        shared = _cache_get(cache_key)
        if shared is not None:
            self._boards[project_id] = shared
            return shared
        boards: Dict[str, Dict[str, Any]] = {}
        try:
            from codx.junior.chat_manager import ChatManager

            manager = ChatManager(settings=settings)
            kanban = manager.load_kanban() or {}
            for title, entry in (kanban.get("boards") or {}).items():
                if not isinstance(entry, dict) or entry is None:
                    continue
                board = {**entry, "title": _clean(entry.get("title") or title)}
                boards[board["title"].lower()] = board
        except Exception as ex:  # noqa: BLE001 - a broken catalogue must not hide tasks
            logger.warning(
                "task table: cannot load boards of '%s': %s",
                settings.project_id,
                ex,
            )
        self._boards[project_id] = boards
        return _cache_put(cache_key, boards)

    # ------------------------------------------------------------------
    # Ownership
    # ------------------------------------------------------------------
    @staticmethod
    def _find_board(
        boards: Optional[Dict[str, Dict[str, Any]]], reference: Any
    ) -> Optional[Dict[str, Any]]:
        """Find a board by id, title or folder (case insensitive)."""
        wanted = _clean(reference).lower()
        if not wanted or not boards:
            return None
        direct = boards.get(wanted)
        if direct is not None:
            return direct
        for board in boards.values():
            if not isinstance(board, dict):
                continue
            keys = {
                _clean(board.get("id")).lower(),
                _clean(board.get("title")).lower(),
                _clean(board.get("folder")).lower(),
                _clean(board.get("name")).lower(),
            }
            if wanted in keys:
                return board
        return None

    def _responsible_for(
        self,
        board: Optional[Dict[str, Any]],
        boards: Optional[Dict[str, Dict[str, Any]]],
        lead_kind: str = "",
        lead_name: str = "",
        seen: Optional[set] = None,
    ) -> Dict[str, str]:
        """
        Resolve the effective responsible of a board.

        Order:
        1. the board's own ``responsible_kind``/``responsible_name``,
        2. the nearest ANCESTOR board with a responsible (children without an
           explicit responsible are managed by their parent's responsible),
        3. the legacy board assistant (``assignee``, a profile),
        4. the owning team lead,
        5. the default ``ProjectManager`` profile (so every board always has a
           responsible, as the product rule requires).
        """
        board = board or {}
        seen = set(seen or set())
        identity = _clean(board.get("id") or board.get("title") or id(board))
        if identity in seen:
            return {}
        seen.add(identity)

        own_name = _clean(board.get("responsible_name"))
        if own_name:
            return {
                "responsible_kind": _clean(board.get("responsible_kind")) or "profile",
                "responsible_name": own_name,
                "responsible_source": "board",
            }

        parent = self._find_board(boards, board.get("parent_id"))
        if parent is not None:
            inherited = self._responsible_for(
                parent, boards, seen=seen
            )
            if inherited.get("responsible_name"):
                inherited["responsible_source"] = "parent"
                return inherited

        assignee = _clean(board.get("assignee"))
        if assignee:
            return {
                "responsible_kind": "profile",
                "responsible_name": assignee,
                "responsible_source": "assignee",
            }

        if lead_name:
            return {
                "responsible_kind": lead_kind or "profile",
                "responsible_name": lead_name,
                "responsible_source": "team",
            }

        return {
            "responsible_kind": "profile",
            "responsible_name": "ProjectManager",
            "responsible_source": "default",
        }

    def _board_owner(
        self,
        project_id: str,
        board: Optional[Dict[str, Any]],
        boards: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, str]:
        """Resolve the owning team, team lead and effective responsible."""
        self._load_company_catalog()
        teams = self._company_teams or {}
        project_teams = self._project_teams or {}
        board = board or {}
        team_id = _clean(board.get("team_id")) or project_teams.get(project_id, "")
        team = teams.get(team_id) or {}
        lead_kind = _clean(team.get("lead_kind"))
        lead_name = _clean(team.get("lead_name"))
        responsible = self._responsible_for(
            board, boards, lead_kind=lead_kind, lead_name=lead_name
        )
        return {
            "team_id": team_id,
            "team_name": _clean(team.get("name") or board.get("team_name")),
            "lead_kind": lead_kind,
            "lead_name": lead_name,
            "responsible": _clean(responsible.get("responsible_name") or lead_name),
            "responsible_kind": _clean(responsible.get("responsible_kind")),
            "responsible_name": _clean(responsible.get("responsible_name")),
            "own_responsible_kind": _clean(board.get("responsible_kind")),
            "own_responsible_name": _clean(board.get("responsible_name")),
            "responsible_source": _clean(responsible.get("responsible_source")),
            "flow": _clean(board.get("flow")) or "agile",
            "parent_id": _clean(board.get("parent_id")),
        }

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------
    @staticmethod
    def _is_task(chat: Any) -> bool:
        """Whether a chat belongs in the task table."""
        if getattr(chat, "is_template", False):
            return False
        if _clean(getattr(chat, "mode", "")).lower() == "channel":
            return False
        if _clean(getattr(chat, "mode", "")).lower() == "task":
            return True
        if (
            _clean(getattr(chat, "board", ""))
            or _clean(getattr(chat, "column", ""))
            or bool(getattr(chat, "sprints", None))
        ):
            return True
        return bool(
            _clean(getattr(chat, "status", ""))
            or _clean(getattr(chat, "priority", ""))
            or _clean(getattr(chat, "due_date", ""))
            or (getattr(chat, "assignees", None) or [])
        )

    def _project_meta(self) -> Dict[str, Dict[str, Any]]:
        """Index the project refs by id."""
        return {project["id"]: project for project in self.project_dicts()}

    def _task_from_chat(
        self,
        chat: Any,
        project: Dict[str, Any],
        boards: Dict[str, Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """Build one row of the table from a chat."""
        task_id = _clean(getattr(chat, "id", ""))
        if not task_id:
            return None

        board_title = _clean(getattr(chat, "board", ""))
        legacy_sprints = [
            _clean(value)
            for value in (getattr(chat, "sprints", None) or [])
            if _clean(value)
        ]
        # Legacy data: a task created by the removed "sprint board" feature may
        # only carry its board in ``sprints``. It is shown on the first board
        # instead of being hidden after the concept is gone.
        legacy_board = ""
        if not board_title and legacy_sprints:
            legacy_board = legacy_sprints[0]
            board_title = legacy_board

        board = boards.get(board_title.lower()) if board_title else None
        column = _clean(getattr(chat, "column", ""))
        if not column and legacy_board:
            # The removed sprint boards grouped tasks by status. Map that status
            # to the real board column (case-insensitive) so the table shows the
            # column of the converted board, not the raw status token.
            status_key = _clean(getattr(chat, "status", "")).lower()
            columns = board.get("columns") if board else []
            matched = next(
                (
                    item for item in columns or []
                    if isinstance(item, dict) and (
                        _clean(item.get("title")).lower() == status_key
                        or _clean(item.get("status")).lower() == status_key
                    )
                ),
                None,
            )
            column = _clean((matched or {}).get("title")) or _clean(
                getattr(chat, "status", "")
            )
        if not column and board:
            first_columns = board.get("columns") or []
            if first_columns and isinstance(first_columns[0], dict):
                column = _clean(first_columns[0].get("title"))
        owner = self._board_owner(project["id"], board, boards)

        status = _clean(getattr(chat, "status", "")) or "todo"
        priority = _clean(getattr(chat, "priority", "")).lower() or "low"
        assignees = [
            _clean(value)
            for value in (getattr(chat, "assignees", None) or [])
            if _clean(value)
        ]

        latest_message = getattr(chat, "task_latest_message", None)
        if not latest_message:
            visible = [
                message for message in (getattr(chat, "messages", None) or [])
                if not getattr(message, "hide", False)
                and not getattr(message, "unsent", False)
            ]
            if visible:
                message = visible[-1]
                content = " ".join(str(getattr(message, "content", "") or "").split())
                latest_message = {
                    "doc_id": getattr(message, "doc_id", None),
                    "role": getattr(message, "role", "") or "",
                    "user": getattr(message, "user", "") or "",
                    "content": content[:280],
                    "created_at": getattr(message, "created_at", None),
                    "updated_at": getattr(message, "updated_at", None),
                    "done": getattr(message, "done", True),
                    "error": getattr(message, "error", None),
                    "read_by": list(getattr(message, "read_by", None) or []),
                }
        last_activity_at = (
            getattr(chat, "task_last_activity_at", None)
            or (latest_message or {}).get("created_at")
            or (latest_message or {}).get("updated_at")
            or _clean(getattr(chat, "updated_at", ""))
        )
        activity_date = _date(last_activity_at)
        age_days = max(0, (date.today() - activity_date).days) if activity_date else 0

        return {
            "id": task_id,
            "name": _clean(getattr(chat, "name", "")),
            "description": _clean(getattr(chat, "description", ""))[:1000] or None,
            "project_id": project["id"],
            "owner_project_id": project["id"],
            "project_name": project["name"],
            "project_color": project["color"],
            "board": board_title,
            "board_id": f"{project['id']}::{board_title}" if board_title else "",
            "column": column,
            "status": status,
            "priority": priority,
            "due_date": _clean(getattr(chat, "due_date", "")) or None,
            "wake_at": _iso(getattr(chat, "wake_at", "")) or None,
            "progress": int(getattr(chat, "progress", 0) or 0),
            "assignees": assignees,
            "tags": [_clean(value) for value in (getattr(chat, "tags", None) or []) if _clean(value)],
            "mode": _clean(getattr(chat, "mode", "")),
            "run_status": _clean(getattr(chat, "run_status", "")) or None,
            "process_state": _clean(getattr(chat, "task_process_state", "")) or "idle",
            "process_error": _clean(getattr(chat, "task_process_error", "")) or None,
            "latest_message": latest_message,
            "unread_count": int(getattr(chat, "task_unread_count", 0) or 0),
            "last_activity_at": _iso(last_activity_at),
            "age_days": age_days,
            "is_old": age_days >= OLD_TASK_DAYS,
            "created_at": _iso(getattr(chat, "created_at", "")),
            "updated_at": _iso(getattr(chat, "updated_at", "")),
            **owner,
        }

    def load_tasks(
        self, project_ids: Optional[Iterable[str]] = None
    ) -> List[Dict[str, Any]]:
        """Load the visible tasks, newest first.

        Args:
            project_ids: Only build the tasks of these projects. When omitted
                (or empty) every visible project is loaded.

        Loading is the expensive half of the read model (one chat listing per
        project), so a scoped request only visits the projects it asked for and
        is cached per scope. That is what keeps the Tasks / Planning screens
        fast on an installation with many projects: the screen is scoped to the
        active project, so one project is read instead of the whole catalogue.
        """
        scope = [_clean(value) for value in (project_ids or []) if _clean(value)]
        scope_key = ",".join(sorted(set(scope)))

        # A dataset already built on this instance (tests inject it, and a
        # request may query twice) is narrowed, never rebuilt.
        if self._tasks is not None:
            return self._narrow_tasks(self._tasks, scope)
        if scope_key and scope_key in self._scoped_tasks:
            return self._scoped_tasks[scope_key]

        cache_key = f"tasks::{_scope_key(self.user)}"
        if scope_key:
            cache_key = f"{cache_key}::{scope_key}"
        cached = _cache_get(cache_key)
        if cached is not None:
            if scope_key:
                self._scoped_tasks[scope_key] = cached
            else:
                self._tasks = cached
            return cached

        project_meta = self._project_meta()
        projects = self._load_projects()
        if scope_key:
            wanted = set(scope)
            projects = [
                settings for settings in projects if settings.project_id in wanted
            ]
        tasks: List[Dict[str, Any]] = []
        for settings in projects:
            project = project_meta.get(settings.project_id)
            if project is None:
                continue
            boards = self._board_catalog(settings)
            try:
                from codx.junior.chat_manager import ChatManager

                unread_for = getattr(self.user, "username", None)
                chats = ChatManager(settings=settings).list_chats(
                    unread_for=unread_for
                ) or []
            except Exception as ex:  # noqa: BLE001 - one project must not win
                logger.warning(
                    "task table: cannot list tasks of '%s': %s",
                    settings.project_id,
                    ex,
                )
                continue
            for chat in chats:
                if not self._is_task(chat):
                    continue
                task = self._task_from_chat(chat, project, boards)
                if task:
                    tasks.append(task)
        tasks.sort(
            key=lambda task: (
                _timestamp(task.get("updated_at")),
                task.get("id") or "",
            ),
            reverse=True,
        )
        logger.info(
            "task table: loaded %d task(s) from %d project(s)",
            len(tasks),
            len(projects),
        )
        if scope_key:
            self._scoped_tasks[scope_key] = tasks
        else:
            self._tasks = tasks
        return _cache_put(cache_key, tasks)

    @staticmethod
    def _narrow_tasks(
        tasks: List[Dict[str, Any]], project_ids: Iterable[str]
    ) -> List[Dict[str, Any]]:
        """Filter an already built dataset by project scope (empty = all)."""
        wanted = {_clean(value) for value in (project_ids or []) if _clean(value)}
        if not wanted:
            return tasks
        return [
            task for task in tasks if _clean(task.get("project_id")) in wanted
        ]

    def _scoped_project_ids(
        self, project_ids: Optional[Iterable[str]], project_id: str = ""
    ) -> List[str]:
        """Normalize a project scope: explicit list first, single id second."""
        scope = [_clean(value) for value in (project_ids or []) if _clean(value)]
        if not scope and _clean(project_id):
            scope = [_clean(project_id)]
        return scope

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @staticmethod
    def _matches(task: Dict[str, Any], filters: Dict[str, Any]) -> bool:
        """Apply the table filters (case-insensitive, exact where suitable)."""
        project_ids = filters.get("project_ids") or []
        if project_ids and task.get("project_id") not in project_ids:
            return False
        board_ids = [str(value) for value in (filters.get("board_ids") or []) if str(value)]
        if board_ids and str(task.get("board_id") or "") not in board_ids:
            return False
        for key, values in (
            ("column", filters.get("columns")),
            ("status", filters.get("statuses")),
            ("priority", filters.get("priorities")),
        ):
            wanted_values = {str(value).strip().lower() for value in (values or []) if str(value).strip()}
            if wanted_values and str(task.get(key) or "").strip().lower() not in wanted_values:
                return False
        wanted_assignees = {
            str(value).strip().lower()
            for value in (filters.get("assignees") or [])
            if str(value).strip()
        }
        if wanted_assignees:
            current = {
                str(name).strip().lower() for name in (task.get("assignees") or [])
            }
            if not current.intersection(wanted_assignees):
                return False
        assignee = (filters.get("assignee") or "").strip()
        if assignee and not any(
            assignee.lower() == str(name).strip().lower()
            for name in (task.get("assignees") or [])
        ):
            return False
        from_date = _date(filters.get("from_date"))
        to_date = _date(filters.get("to_date"))
        if from_date or to_date:
            activity = _date(task.get("last_activity_at") or task.get("updated_at"))
            if activity is None:
                return False
            if from_date and activity < from_date:
                return False
            if to_date and activity > to_date:
                return False
        query = (filters.get("q") or "").strip().lower()
        if query:
            haystack = " ".join(
                [
                    task.get("name") or "",
                    task.get("description") or "",
                    task.get("board") or "",
                    task.get("column") or "",
                    " ".join(task.get("tags") or []),
                    " ".join(task.get("assignees") or []),
                ]
            ).lower()
            if not all(term in haystack for term in query.split()):
                return False
        for key in ("project_id", "board", "column", "status", "priority", "team_id"):
            wanted = (filters.get(key) or "").strip()
            if not wanted:
                continue
            value = task.get(key)
            if isinstance(value, str) and value.lower() != wanted.lower():
                return False
        if not filters.get("include_done", True):
            if (task.get("status") or "").lower() in {"done", "rejected", "cancelled"}:
                return False
        return True

    def tasks(
        self,
        *,
        q: str = "",
        project_id: str = "",
        project_ids: Optional[List[str]] = None,
        board: str = "",
        board_ids: Optional[List[str]] = None,
        column: str = "",
        columns: Optional[List[str]] = None,
        status: str = "",
        statuses: Optional[List[str]] = None,
        priority: str = "",
        priorities: Optional[List[str]] = None,
        assignee: str = "",
        assignees: Optional[List[str]] = None,
        team_id: str = "",
        from_date: str = "",
        to_date: str = "",
        include_done: bool = True,
        page: int = 1,
        page_size: int = DEFAULT_PAGE_SIZE,
        sort: str = "updated_at",
        direction: str = "desc",
    ) -> GlobalTaskPage:
        """
        Return one page of the cross-project task table.

        Args:
            q: Free text; every whitespace-separated term must match.
            project_id: Restrict to one project.
            board: Restrict to one board title (case-insensitive).
            column: Restrict to one column title.
            status: Restrict to one task status.
            priority: Restrict to one priority.
            team_id: Restrict to the boards owned by one team.
            from_date: Only tasks with activity on/after this date (YYYY-MM-DD).
            to_date: Only tasks with activity on/before this date (YYYY-MM-DD).
            include_done: Include closed tasks (default true).
            page: 1-based page number.
            page_size: Rows per page (max :data:`MAX_PAGE_SIZE`).
            sort: ``updated_at`` (default), ``created_at``, ``name``,
                ``due_date``, ``priority``, ``status``, ``board`` or
                ``project``.
            direction: ``asc`` or ``desc``.

        Returns:
            A :class:`~codx.junior.model.tasks.GlobalTaskPage`.
        """
        scope_ids = self._scoped_project_ids(project_ids, project_id)
        # Load ONLY the projects of the request: scanning every project of the
        # installation is what made the screen fail once there were many tasks.
        rows = self.load_tasks(scope_ids)
        filters = {
            "q": q,
            "project_id": "" if scope_ids else project_id,
            "project_ids": scope_ids,
            "board": board,
            "board_ids": board_ids or [],
            "column": column,
            "columns": columns or [],
            "status": status,
            "statuses": statuses or [],
            "priority": priority,
            "priorities": priorities or [],
            "assignee": assignee,
            "assignees": assignees or [],
            "team_id": team_id,
            "from_date": from_date,
            "to_date": to_date,
            "include_done": include_done,
        }
        filtered = [task for task in rows if self._matches(task, filters)]

        sort_field = (sort or "updated_at").strip().lower()
        reverse = (direction or "desc").strip().lower() != "asc"
        sort_keys = {
            "updated_at": lambda task: (_timestamp(task.get("updated_at")), task.get("id") or ""),
            "created_at": lambda task: (_timestamp(task.get("created_at")), task.get("id") or ""),
            "name": lambda task: (task.get("name") or "").lower(),
            "due_date": lambda task: (_date(task.get("due_date")) or date.max, task.get("id") or ""),
            "priority": lambda task: (task.get("priority") or ""),
            "status": lambda task: (task.get("status") or ""),
            "board": lambda task: (task.get("board") or "").lower(),
            "project": lambda task: (task.get("project_name") or "").lower(),
        }
        key = sort_keys.get(sort_field, sort_keys["updated_at"])
        filtered.sort(key=key, reverse=reverse)

        safe_size = max(1, min(int(page_size or DEFAULT_PAGE_SIZE), MAX_PAGE_SIZE))
        total = len(filtered)
        total_pages = max(1, (total + safe_size - 1) // safe_size)
        safe_page = max(1, min(int(page or 1), total_pages))
        start = (safe_page - 1) * safe_size
        page_rows = filtered[start:start + safe_size]

        return GlobalTaskPage(
            tasks=[GlobalTask(**task) for task in page_rows],
            metrics=self.metrics(filtered),
            total=total,
            page=safe_page,
            page_size=safe_size,
            total_pages=total_pages,
            has_next=safe_page < total_pages,
            has_prev=safe_page > 1,
            projects=self.project_dicts(),
            boards=self.board_refs(scope_ids or None),
            columns=_unique(task.get("column") for task in rows),
            assignees=_unique(
                assignee for task in rows for assignee in (task.get("assignees") or [])
            ),
            statuses=_unique(task.get("status") for task in rows),
            priorities=_unique(task.get("priority") for task in rows),
            sort=sort_field,
            direction="desc" if reverse else "asc",
        )

    @staticmethod
    def metrics(tasks: List[Dict[str, Any]]) -> TaskMetrics:
        """Compute the Follow-up style headline numbers for *tasks*."""
        today = date.today()
        total = len(tasks)
        done = sum(1 for task in tasks if (task.get("status") or "").lower() in {"done", "released"})
        active = sum(
            1 for task in tasks
            if (task.get("status") or "").lower() in {"todo", "doing", "in-progress", "running"}
        )
        on_hold = sum(1 for task in tasks if (task.get("status") or "").lower() in {"onhold", "blocked", "paused"})
        overdue = sum(
            1 for task in tasks
            if (task.get("status") or "").lower() not in {"done", "rejected", "cancelled"}
            and (due := _date(task.get("due_date"))) is not None
            and due < today
        )
        due_today = sum(
            1 for task in tasks
            if (task.get("status") or "").lower() not in {"done", "rejected", "cancelled"}
            and _date(task.get("due_date")) == today
        )
        unassigned = sum(1 for task in tasks if not (task.get("assignees") or []))
        return TaskMetrics(
            total=total,
            active=active,
            done=done,
            on_hold=on_hold,
            overdue=overdue,
            due_today=due_today,
            unassigned=unassigned,
            completion=round((done / total) * 100) if total else 0,
        )

    # ------------------------------------------------------------------
    # Planning: the flow of every board and sprint
    # ------------------------------------------------------------------
    def _profile_names(self, settings: Any) -> set:
        """Lower-case names of the AI profiles of one project (cached).

        A board is worked by a hybrid team: human users and AI profiles. The
        profile catalogue is what tells them apart, so it is read once per
        project and kept in the shared read cache. A project without a
        catalogue simply has no AI assignee (nothing is guessed from names).
        """
        project_id = _clean(getattr(settings, "project_id", ""))
        if not project_id:
            return set()
        if project_id in self._profile_names_by_project:
            return self._profile_names_by_project[project_id]
        cached = _cache_get(f"profiles::{project_id}")
        if cached is None:
            names: set = set()
            codx_path = _clean(getattr(settings, "codx_path", ""))
            if codx_path and os.path.isdir(codx_path):
                try:
                    from codx.junior.profiles.profile_manager import ProfileManager

                    for profile in ProfileManager(settings=settings).list_profiles() or []:
                        name = _clean(getattr(profile, "name", ""))
                        if name:
                            names.add(name.lower())
                except Exception as ex:  # noqa: BLE001 - optional context
                    logger.debug(
                        "task plan: profiles of '%s' unavailable: %s",
                        project_id,
                        ex,
                    )
            cached = sorted(names)
            _cache_put(f"profiles::{project_id}", cached)
        names = set(cached)
        self._profile_names_by_project[project_id] = names
        return names

    def _plan_boards(
        self,
        scope_ids: List[str],
        rows: List[Dict[str, Any]],
        *,
        today: date,
        window: int,
        window_start: date,
        at_risk_ids: Optional[set] = None,
    ) -> List[TaskPlanBoard]:
        """Describe every board and sprint of the scope for a manager.

        A manager does not read the task list: it follows the BOARDS. Every
        board is therefore returned with two faces:

          * its FLOW — the columns of the board design with the work in
            progress per column, what is in flight, blocked, overdue and how
            fast it closes, and
          * its TEAM — who carries the work, separating the AI profiles from
            the humans of a hybrid team.

        ``id`` is the board identity the board canvas opens
        (``<project_id>::<title>``), so the Planning view is also the navigator
        to the Kanban boards and to the boards used as sprints.
        """
        at_risk_ids = at_risk_ids or set()
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for task in rows:
            board_id = _clean(task.get("board_id"))
            if board_id:
                grouped.setdefault(board_id, []).append(task)

        project_meta = self._project_meta()
        projects = self._load_projects()
        if scope_ids:
            wanted = set(scope_ids)
            projects = [s for s in projects if s.project_id in wanted]

        def status_of(task: Dict[str, Any]) -> str:
            return _clean(task.get("status")).lower()

        def is_open(task: Dict[str, Any]) -> bool:
            return status_of(task) not in CLOSED_STATUSES

        def due_of(task: Dict[str, Any]) -> Optional[date]:
            return _date(task.get("due_date"))

        def is_overdue(task: Dict[str, Any]) -> bool:
            due = due_of(task)
            return due is not None and due < today

        def completed_in_window(task: Dict[str, Any]) -> bool:
            closed_on = _date(
                _clean(task.get("last_activity_at")) or task.get("updated_at")
            )
            return closed_on is not None and closed_on >= window_start

        plan_boards: List[TaskPlanBoard] = []
        seen: set = set()
        for settings in projects:
            project = project_meta.get(settings.project_id) or {
                "id": settings.project_id,
                "name": getattr(settings, "project_name", "") or settings.project_id,
                "color": None,
            }
            catalog = self._board_catalog(settings)
            profiles = self._profile_names(settings)
            # The board design first (its columns are the flow), then any board a
            # task still points at although it is no longer declared.
            titles = [
                _clean(board.get("title")) for board in catalog.values()
                if _clean(board.get("title"))
            ]
            for board_id, members in grouped.items():
                if not board_id.startswith(f"{settings.project_id}::"):
                    continue
                orphan = _clean((members[0] if members else {}).get("board"))
                if orphan and orphan not in titles:
                    titles.append(orphan)

            for title in titles:
                board_id = f"{settings.project_id}::{title}"
                key = board_id.lower()
                if key in seen:
                    continue
                seen.add(key)
                doc = catalog.get(title.lower()) or {"title": title}
                owner = self._board_owner(settings.project_id, doc, catalog)
                members = grouped.get(board_id, [])
                parent = self._find_board(catalog, owner.get("parent_id"))
                parent_title = _clean((parent or {}).get("title"))

                open_tasks = [task for task in members if is_open(task)]
                done_window = [
                    task for task in members
                    if not is_open(task) and completed_in_window(task)
                ]
                blocked = [task for task in open_tasks if status_of(task) in BLOCKED_STATUSES]
                in_flight = [task for task in open_tasks if status_of(task) in ACTIVE_STATUSES]
                overdue = [task for task in open_tasks if is_overdue(task)]
                unassigned = [task for task in open_tasks if not (task.get("assignees") or [])]
                stale = [
                    task for task in open_tasks
                    if int(task.get("age_days") or 0) >= OLD_TASK_DAYS
                ]
                at_risk = [
                    task for task in open_tasks
                    if _clean(task.get("id")) in at_risk_ids
                ]

                # ── Flow: the work in progress per column of the design ────
                column_titles: List[str] = []
                for column in doc.get("columns") or []:
                    label = (
                        _clean(column.get("title"))
                        if isinstance(column, dict)
                        else _clean(column)
                    )
                    if label and label not in column_titles:
                        column_titles.append(label)
                for task in members:
                    label = _clean(task.get("column"))
                    if label and label not in column_titles:
                        column_titles.append(label)
                by_column: Dict[str, List[Dict[str, Any]]] = {}
                for task in members:
                    by_column.setdefault(_clean(task.get("column")).lower(), []).append(task)
                columns: List[TaskPlanColumn] = []
                for label in column_titles:
                    cells = by_column.get(label.lower(), [])
                    column_open = [task for task in cells if is_open(task)]
                    columns.append(
                        TaskPlanColumn(
                            title=label,
                            open=len(column_open),
                            done=len([task for task in cells if not is_open(task)]),
                            overdue=len([task for task in column_open if is_overdue(task)]),
                            blocked=len(
                                [
                                    task for task in column_open
                                    if status_of(task) in BLOCKED_STATUSES
                                    or label.lower() in BLOCKED_STATUSES
                                ]
                            ),
                            share=(
                                round(len(column_open) / len(open_tasks) * 100)
                                if open_tasks
                                else 0
                            ),
                        )
                    )

                # ── Team: who is carrying the work (AI profiles vs humans) ─
                people: Dict[str, TaskPlanPerson] = {}
                ai_open: set = set()
                human_open: set = set()
                for task in members:
                    assignees = [
                        _clean(name)
                        for name in (task.get("assignees") or [])
                        if _clean(name)
                    ]
                    if not assignees:
                        continue
                    for name in assignees:
                        kind = "profile" if name.lower() in profiles else "user"
                        person = people.get(name)
                        if person is None:
                            person = TaskPlanPerson(name=name, kind=kind)
                            people[name] = person
                        elif kind == "profile":
                            person.kind = "profile"
                        if is_open(task):
                            person.open += 1
                            if kind == "profile":
                                ai_open.add(_clean(task.get("id")))
                            else:
                                human_open.add(_clean(task.get("id")))
                            if is_overdue(task):
                                person.overdue += 1
                        elif completed_in_window(task):
                            person.done += 1
                for person in people.values():
                    person.load = (
                        round(person.open / len(open_tasks) * 100) if open_tasks else 0
                    )
                people_list = sorted(
                    people.values(), key=lambda person: (-person.open, person.name.lower())
                )
                load_total = len(ai_open) + len(human_open)
                ai_share = round(len(ai_open) / load_total * 100) if load_total else 0

                if overdue:
                    health = "critical"
                elif at_risk or blocked or stale or (open_tasks and not done_window):
                    health = "at_risk"
                else:
                    health = "on_track"

                if not members:
                    headline = "Empty board: nothing planned yet"
                elif overdue:
                    headline = f"{len(overdue)} past the deadline · {len(open_tasks)} open"
                elif blocked:
                    headline = f"{len(blocked)} blocked · {len(open_tasks)} open"
                elif open_tasks and not done_window:
                    headline = (
                        f"No completion in {window} day(s) · {len(open_tasks)} open"
                    )
                else:
                    headline = (
                        f"{len(done_window)} done in {window} day(s) · {len(open_tasks)} open"
                    )

                plan_boards.append(
                    TaskPlanBoard(
                        id=board_id,
                        project_id=settings.project_id,
                        project_name=_clean(project.get("name")),
                        project_color=project.get("color"),
                        title=title,
                        parent_title=parent_title,
                        is_sprint=bool(parent_title),
                        flow=_clean(owner.get("flow")) or "agile",
                        team_name=_clean(owner.get("team_name")),
                        lead_name=_clean(owner.get("lead_name")),
                        responsible=_clean(owner.get("responsible")),
                        responsible_kind=_clean(owner.get("responsible_kind")),
                        columns=columns,
                        total=len(members),
                        open=len(open_tasks),
                        in_flight=len(in_flight),
                        blocked=len(blocked),
                        done=len([task for task in members if not is_open(task)]),
                        done_in_window=len(done_window),
                        overdue=len(overdue),
                        at_risk=len(at_risk),
                        unassigned=len(unassigned),
                        stale=len(stale),
                        throughput_per_day=round(len(done_window) / window, 2),
                        oldest_open_days=max(
                            (int(task.get("age_days") or 0) for task in open_tasks),
                            default=0,
                        ),
                        ai_open=len(ai_open),
                        human_open=len(human_open),
                        ai_share=ai_share,
                        people=people_list,
                        health=health,
                        headline=headline,
                    )
                )

        health_order = {"critical": 0, "at_risk": 1, "on_track": 2}
        plan_boards.sort(
            key=lambda board: (
                health_order.get(board.health, 3),
                -board.open,
                (board.project_name or "").lower(),
                (board.title or "").lower(),
            )
        )
        return plan_boards

    # ------------------------------------------------------------------
    # Planning: roadmap, prediction and early alarms
    # ------------------------------------------------------------------
    def plan(
        self,
        *,
        project_ids: Optional[List[str]] = None,
        project_id: str = "",
        horizon_days: int = 14,
        velocity_window_days: int = 14,
    ) -> TaskPlan:
        """Build the real-time roadmap, the pace prediction and the early alarms.

        The Planning screen answers three questions without opening a card:

        * where the work sits on the roadmap (buckets built around the
          deadlines),
        * whether the current pace reaches those deadlines (prediction), and
        * which task is about to go wrong (early alarms).

        Everything is deterministic and derived from the **same rows** as the
        task table, so the roadmap can never disagree with the list.

        Args:
            project_ids: Projects in scope. Empty = every visible project.
            project_id: Single project shortcut for ``project_ids``.
            horizon_days: How far ahead the roadmap and the alarms look.
            velocity_window_days: Window used to measure the completed pace.
        """
        scope_ids = self._scoped_project_ids(project_ids, project_id)
        rows = self.load_tasks(scope_ids)
        today = date.today()
        horizon = max(1, min(int(horizon_days or 14), 120))
        window = max(1, min(int(velocity_window_days or 14), 120))
        window_start = today - timedelta(days=window)

        def is_open(task: Dict[str, Any]) -> bool:
            return _clean(task.get("status")).lower() not in CLOSED_STATUSES

        def due_of(task: Dict[str, Any]) -> Optional[date]:
            return _date(task.get("due_date"))

        def days_left(task: Dict[str, Any]) -> Optional[int]:
            due = due_of(task)
            return (due - today).days if due else None

        open_tasks = [task for task in rows if is_open(task)]

        # Pace: tasks completed inside the window, per day. It is the only
        # honest source of a prediction, so a scope without completions is
        # reported as stalled instead of "on track".
        completed_in_window = 0
        for task in rows:
            if _clean(task.get("status")).lower() not in {
                "done", "closed", "completed", "released"
            }:
                continue
            completed_on = _date(task.get("last_activity_at") or task.get("updated_at"))
            if completed_on is not None and completed_on >= window_start:
                completed_in_window += 1
        velocity = round(completed_in_window / window, 2)

        projected_days: Optional[int] = None
        projected_date: Optional[date] = None
        if velocity > 0:
            projected_days = int(math.ceil(len(open_tasks) / velocity))
            projected_date = today + timedelta(days=projected_days)

        overdue_rows = [
            task for task in open_tasks
            if (left := days_left(task)) is not None and left < 0
        ]
        due_today_rows = [task for task in open_tasks if days_left(task) == 0]
        due_soon_rows = [
            task for task in open_tasks
            if (left := days_left(task)) is not None and 0 < left <= DUE_SOON_DAYS
        ]
        due_in_horizon_rows = [
            task for task in open_tasks
            if (left := days_left(task)) is not None and 0 <= left <= horizon
        ]
        # A deadline the current pace cannot reach: due before the projected
        # backlog clear date (already-overdue tasks are reported separately).
        at_risk_rows = [
            task for task in open_tasks
            if (left := days_left(task)) is not None
            and left > 0
            and projected_date is not None
            and due_of(task) < projected_date
        ]
        at_risk_ids = {_clean(task.get("id")) for task in at_risk_rows}

        if overdue_rows:
            health = "critical"
        elif at_risk_rows or (open_tasks and velocity <= 0):
            health = "at_risk"
        else:
            health = "on_track"

        if health == "critical":
            headline = f"{len(overdue_rows)} deadline(s) already missed"
            detail = (
                f"{len(overdue_rows)} of {len(open_tasks)} open task(s) are past "
                f"their deadline and {len(at_risk_rows)} more will not make it at "
                f"the current pace."
            )
        elif health == "at_risk" and velocity <= 0:
            headline = "No progress in the reporting window"
            detail = (
                f"No task was completed in the last {window} day(s) and "
                f"{len(open_tasks)} remain open: the roadmap cannot be met "
                f"without progress."
            )
        elif health == "at_risk":
            headline = f"{len(at_risk_rows)} task(s) at risk"
            detail = (
                f"At {velocity:.2f} task(s)/day the open backlog clears on "
                f"{projected_date.isoformat()}, after {len(at_risk_rows)} "
                f"deadline(s)."
            )
        else:
            headline = "On track"
            detail = (
                f"At {velocity:.2f} task(s)/day the open backlog clears on "
                f"{projected_date.isoformat()}."
                if projected_date
                else "Nothing is open: the roadmap is clear."
            )

        prediction = TaskPlanPrediction(
            horizon_days=horizon,
            velocity_window_days=window,
            completed_in_window=completed_in_window,
            velocity_per_day=velocity,
            open_tasks=len(open_tasks),
            overdue_tasks=len(overdue_rows),
            at_risk_tasks=len(at_risk_rows),
            due_soon_tasks=len(due_soon_rows),
            due_in_horizon=len(due_in_horizon_rows),
            projected_days_to_clear=projected_days,
            projected_clear_date=projected_date.isoformat() if projected_date else None,
            status=health,
            headline=headline,
            detail=detail,
        )

        # ── Roadmap: one bucket per period around the deadlines ────────────
        periods = (
            ("overdue", "Overdue", None, today - timedelta(days=1)),
            ("today", "Today", today, today),
            ("this_week", "Next 7 days", today + timedelta(days=1), today + timedelta(days=7)),
            ("next_week", "Next 14 days", today + timedelta(days=8), today + timedelta(days=14)),
            ("later", "Later", today + timedelta(days=15), None),
            ("no_due_date", "No deadline", None, None),
        )
        buckets: List[TaskPlanBucket] = []
        for key, label, start, end in periods:
            if key == "no_due_date":
                members = [task for task in rows if due_of(task) is None]
            else:
                members = []
                for task in rows:
                    due = due_of(task)
                    if due is None:
                        continue
                    if start is not None and due < start:
                        continue
                    if end is not None and due > end:
                        continue
                    members.append(task)
            done = sum(
                1 for task in members
                if _clean(task.get("status")).lower() in {"done", "closed", "completed", "released"}
            )
            buckets.append(
                TaskPlanBucket(
                    key=key,
                    label=label,
                    from_date=start.isoformat() if start else None,
                    to_date=end.isoformat() if end else None,
                    total=len(members),
                    open=sum(1 for task in members if is_open(task)),
                    done=done,
                    overdue=sum(
                        1 for task in members
                        if is_open(task)
                        and (left := days_left(task)) is not None
                        and left < 0
                    ),
                    at_risk=sum(
                        1 for task in members if _clean(task.get("id")) in at_risk_ids
                    ),
                    due_soon=sum(
                        1 for task in members
                        if (left := days_left(task)) is not None and 0 <= left <= DUE_SOON_DAYS
                    ),
                    completion=round((done / len(members)) * 100) if members else 0,
                )
            )

        # ── Early alarms: the most urgent problem of every open task ───────
        alarms: List[TaskPlanAlarm] = []
        for task in open_tasks:
            left = days_left(task)
            age = int(task.get("age_days") or 0)
            priority = _clean(task.get("priority")).lower() or "low"
            status_value = _clean(task.get("status")).lower()
            task_id = _clean(task.get("id"))
            kind = ""
            severity = ""
            message = ""
            if left is not None and left < 0:
                kind, severity = "overdue", "critical"
                message = f"Missed the deadline by {abs(left)} day(s)"
            elif left == 0:
                kind, severity = "due_today", "high"
                message = "Deadline is today"
            elif (
                status_value in {"onhold", "blocked", "paused"}
                and left is not None
                and left <= horizon
            ):
                kind, severity = "blocked", "high"
                message = f"Blocked with the deadline in {left} day(s)"
            elif left is not None and left <= DUE_SOON_DAYS:
                kind = "due_soon"
                severity = "high" if priority == "high" else "medium"
                message = f"Deadline in {left} day(s)"
            elif task_id in at_risk_ids:
                kind, severity = "at_risk", "high"
                message = (
                    f"At {velocity:.2f} task(s)/day it will not be ready by "
                    f"{_clean(task.get('due_date'))[:10]}"
                )
            elif (
                priority == "high"
                and not (task.get("assignees") or [])
                and left is not None
                and left <= horizon
            ):
                kind, severity = "unassigned", "medium"
                message = "High priority, nobody assigned and the deadline is close"
            elif priority == "high" and age >= OLD_TASK_DAYS:
                kind, severity = "stale", "low"
                message = f"No activity for {age} day(s)"
            if not kind:
                continue
            alarms.append(
                TaskPlanAlarm(
                    id=f"{kind}::{task_id}",
                    kind=kind,
                    severity=severity,
                    title=_clean(task.get("name")) or task_id,
                    message=message,
                    task_id=task_id,
                    task_name=_clean(task.get("name")),
                    project_id=_clean(task.get("project_id")),
                    project_name=_clean(task.get("project_name")),
                    board=_clean(task.get("board")),
                    column=_clean(task.get("column")),
                    priority=priority,
                    status=status_value,
                    due_date=_clean(task.get("due_date"))[:10] or None,
                    days_left=left,
                    responsible=_clean(task.get("responsible")),
                )
            )
        alarm_counts: Dict[str, int] = {}
        for alarm in alarms:
            alarm_counts[alarm.severity] = alarm_counts.get(alarm.severity, 0) + 1
        alarms.sort(
            key=lambda alarm: (
                ALARM_SEVERITY_ORDER.get(alarm.severity, 9),
                alarm.days_left if alarm.days_left is not None else 9999,
                (alarm.task_name or "").lower(),
            )
        )

        # ── Boards and sprints: the flow a manager follows, board by board ──
        plan_boards = self._plan_boards(
            scope_ids,
            rows,
            today=today,
            window=window,
            window_start=window_start,
            at_risk_ids=at_risk_ids,
        )

        return TaskPlan(
            generated_at=datetime.now().isoformat(timespec="seconds"),
            today=today.isoformat(),
            horizon_days=horizon,
            velocity_window_days=window,
            scope_project_ids=scope_ids,
            projects=self.project_dicts(),
            prediction=prediction,
            buckets=buckets,
            boards=plan_boards,
            alarms=alarms[:MAX_PLAN_ALARMS],
            alarm_counts=alarm_counts,
            total=len(rows),
        )

    # ------------------------------------------------------------------
    # Work overview: what the team did in the last X days
    # ------------------------------------------------------------------
    def overview(
        self,
        *,
        project_ids: Optional[List[str]] = None,
        project_id: str = "",
        days: int = 3,
        limit: int = 40,
    ) -> TaskOverview:
        """Build the period recap of the Work overview screen.

        The overview is the entry point of the work area: it answers "what did
        the hybrid team do in the last X days?" and then hands the manager over
        to Planning (forward-looking roadmap, prediction and alarms), which is
        in turn the door to the boards and sprints.

        The recap and the roadmap are derived from the **same rows** (and the
        same scope), so a task counted as completed here is a task Planning can
        also see: the two screens can never disagree.

        Args:
            project_ids: Projects in scope. Empty = every visible project.
            project_id: Single project shortcut for ``project_ids``.
            days: Length of the period in days (default 3, clamped to 1..90).
            limit: How many recap rows the response carries (default 40).
        """
        scope_ids = self._scoped_project_ids(project_ids, project_id)
        rows = self.load_tasks(scope_ids)
        today = date.today()
        window = max(1, min(int(days or 3), 90))
        limit = max(1, min(int(limit or 40), 200))
        since = today - timedelta(days=window - 1)
        previous_start = since - timedelta(days=window)

        def status_of(task: Dict[str, Any]) -> str:
            return _clean(task.get("status")).lower()

        def created_on(task: Dict[str, Any]) -> Optional[date]:
            return _date(task.get("created_at"))

        def touched_on(task: Dict[str, Any]) -> Optional[date]:
            return _date(task.get("last_activity_at") or task.get("updated_at"))

        def due_of(task: Dict[str, Any]) -> Optional[date]:
            return _date(task.get("due_date"))

        def is_done(task: Dict[str, Any]) -> bool:
            return status_of(task) in DONE_STATUSES

        def is_open(task: Dict[str, Any]) -> bool:
            return status_of(task) not in CLOSED_STATUSES

        def board_key(task: Dict[str, Any]) -> str:
            return _clean(task.get("board_id")) or (
                f"{_clean(task.get('project_id'))}::{_clean(task.get('board'))}"
            )

        # ── The period: completed, created and touched ─────────────────────
        completed_rows: List[Dict[str, Any]] = []
        touched_rows: List[Dict[str, Any]] = []
        created_in_window = 0
        completed_previous = 0
        created_previous = 0
        completed_late = 0
        ai_completed = 0
        human_completed = 0
        created_by_day: Dict[date, int] = {}
        completed_by_day: Dict[date, int] = {}
        activity_by_day: Dict[date, int] = {}

        for task in rows:
            created = created_on(task)
            touched = touched_on(task)
            done = is_done(task)

            if created is not None and previous_start <= created <= today:
                created_by_day[created] = created_by_day.get(created, 0) + 1
            if created is not None and previous_start <= created < since:
                created_previous += 1
            if created is not None and since <= created <= today:
                created_in_window += 1

            if touched is not None and previous_start <= touched <= today:
                activity_by_day[touched] = activity_by_day.get(touched, 0) + 1
            if done and touched is not None and previous_start <= touched < since:
                completed_previous += 1

            moved = (created is not None and since <= created <= today) or (
                touched is not None and since <= touched <= today
            )
            if not moved:
                continue
            touched_rows.append(task)

            if not (done and touched is not None and since <= touched <= today):
                continue
            # A completion is counted on the day of the LAST activity: that is
            # the day the task really left the board.
            completed_rows.append(task)
            completed_by_day[touched] = completed_by_day.get(touched, 0) + 1
            if _clean(task.get("responsible_kind")) == "profile":
                ai_completed += 1
            else:
                human_completed += 1
            due = due_of(task)
            if due is not None and due < touched:
                completed_late += 1

        series = []
        cursor = since
        while cursor <= today:
            series.append(
                TaskOverviewPoint(
                    day=cursor.isoformat(),
                    label=cursor.strftime("%a %d"),
                    created=created_by_day.get(cursor, 0),
                    completed=completed_by_day.get(cursor, 0),
                    activity=activity_by_day.get(cursor, 0),
                )
            )
            cursor += timedelta(days=1)

        # ── Distribution by status inside the period ───────────────────────
        status_counts: Dict[str, int] = {}
        for task in touched_rows:
            key = status_of(task) or "todo"
            status_counts[key] = status_counts.get(key, 0) + 1
        moved_total = len(touched_rows)
        statuses = [
            TaskOverviewStatus(
                status=key,
                label=OVERVIEW_STATUS_LABELS.get(
                    key, key.replace("_", " ").capitalize()
                ),
                total=count,
                share=round((count / moved_total) * 100) if moved_total else 0,
                closed=key in CLOSED_STATUSES,
            )
            for key, count in sorted(
                status_counts.items(), key=lambda item: (-item[1], item[0])
            )
        ]

        # ── Boards that moved work, with their current backlog ────────────
        refs = {ref.id: ref for ref in self.board_refs(scope_ids)}
        overview_boards: Dict[str, TaskOverviewBoard] = {}
        for task in touched_rows:
            key = board_key(task)
            entry = overview_boards.get(key)
            if entry is None:
                ref = refs.get(key)
                entry = TaskOverviewBoard(
                    id=key,
                    title=_clean(task.get("board")),
                    project_id=_clean(task.get("project_id")),
                    project_name=_clean(task.get("project_name")),
                    is_sprint=bool(ref and (ref.parent_id or ref.parent_title)),
                )
                overview_boards[key] = entry
            if is_done(task) and (
                (touched := touched_on(task)) is not None and since <= touched <= today
            ):
                entry.completed += 1
            created = created_on(task)
            if created is not None and since <= created <= today:
                entry.created += 1

        open_rows: List[Dict[str, Any]] = []
        overdue = blocked = due_soon = unassigned = 0
        for task in rows:
            if not is_open(task):
                continue
            open_rows.append(task)
            due = due_of(task)
            left = (due - today).days if due is not None else None
            if left is not None and left < 0:
                overdue += 1
            elif left is not None and left <= DUE_SOON_DAYS:
                due_soon += 1
            if status_of(task) in BLOCKED_STATUSES:
                blocked += 1
            if not (task.get("assignees") or _clean(task.get("responsible_name"))):
                unassigned += 1
            entry = overview_boards.get(board_key(task))
            if entry is not None:
                entry.open += 1
                if left is not None and left < 0:
                    entry.overdue += 1

        for entry in overview_boards.values():
            entry.throughput_per_day = round(entry.completed / window, 2)

        # ── Recap rows: the last X days, newest first ─────────────────────
        def recency(task: Dict[str, Any]) -> float:
            return _timestamp(
                task.get("last_activity_at")
                or task.get("updated_at")
                or task.get("created_at")
            )

        touched_rows.sort(
            key=lambda task: (recency(task), task.get("id") or ""), reverse=True
        )

        totals = TaskOverviewTotals(
            completed=len(completed_rows),
            created=created_in_window,
            updated=len(touched_rows),
            completed_previous=completed_previous,
            created_previous=created_previous,
            completed_late=completed_late,
            ai_completed=ai_completed,
            human_completed=human_completed,
            open=len(open_rows),
            overdue=overdue,
            blocked=blocked,
            due_soon=due_soon,
            unassigned=unassigned,
            throughput_per_day=round(len(completed_rows) / window, 2),
        )

        headline = (
            f"{totals.completed} completed in the last {window} day(s)"
            f" · {totals.created} created"
        )
        if overdue:
            headline += f" · {overdue} overdue now"
        elif totals.open:
            headline += f" · {totals.open} open"

        return TaskOverview(
            generated_at=datetime.now().isoformat(timespec="seconds"),
            today=today.isoformat(),
            days=window,
            since=since.isoformat(),
            until=today.isoformat(),
            scope_project_ids=scope_ids,
            projects=self.project_dicts(),
            headline=headline,
            totals=totals,
            series=series,
            statuses=statuses,
            boards=sorted(
                overview_boards.values(),
                key=lambda board: (-board.completed, -board.created, board.title),
            ),
            tasks=touched_rows[:limit],
            recap_total=len(touched_rows),
        )

    def board_refs(
        self, project_ids: Optional[Iterable[str]] = None
    ) -> List[TaskBoardRef]:
        """Return every visible board with its management responsibility.

        Args:
            project_ids: Only describe the boards of these projects. When
                omitted (or empty) every visible project is described.
        """
        scope = [_clean(value) for value in (project_ids or []) if _clean(value)]
        scope_key = ",".join(sorted(set(scope)))
        cache_key = f"boards::{_scope_key(self.user)}"
        if scope_key:
            cache_key = f"{cache_key}::{scope_key}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return list(cached)
        refs: List[TaskBoardRef] = []
        seen = set()
        project_meta = self._project_meta()
        today = date.today()
        tasks_by_board: Dict[str, List[Dict[str, Any]]] = {}
        for task in self.load_tasks(scope):
            board_id = _clean(task.get("board_id"))
            if board_id:
                tasks_by_board.setdefault(board_id, []).append(task)
        projects = self._load_projects()
        if scope_key:
            wanted = set(scope)
            projects = [
                settings for settings in projects if settings.project_id in wanted
            ]
        for settings in projects:
            project = project_meta.get(settings.project_id)
            if project is None:
                continue
            boards = self._board_catalog(settings)
            for board in boards.values():
                title = _clean(board.get("title"))
                if not title:
                    continue
                board_id = f"{settings.project_id}::{title}"
                key = board_id.lower()
                if key in seen:
                    continue
                seen.add(key)
                owner = self._board_owner(settings.project_id, board, boards)
                columns = board.get("columns") or []
                board_tasks = tasks_by_board.get(board_id, [])
                open_tasks = [
                    task for task in board_tasks
                    if _clean(task.get("status")).lower() not in {"done", "closed", "completed", "rejected", "cancelled"}
                ]
                overdue = [
                    task for task in open_tasks
                    if (due := _date(task.get("due_date"))) is not None and due < today
                ]
                unassigned = [
                    task for task in open_tasks if not (task.get("assignees") or [])
                ]
                last_activity = max(
                    (_clean(task.get("last_activity_at")) for task in board_tasks),
                    default="",
                ) or ""
                parent = self._find_board(boards, board.get("parent_id"))
                refs.append(
                    TaskBoardRef(
                        id=board_id,
                        project_id=settings.project_id,
                        project_name=project["name"],
                        title=title,
                        project_color=project["color"],
                        parent_title=_clean((parent or {}).get("title")),
                        column_count=len(columns) if isinstance(columns, list) else 0,
                        task_count=len(board_tasks),
                        open_tasks=len(open_tasks),
                        overdue_tasks=len(overdue),
                        unassigned_tasks=len(unassigned),
                        last_activity_at=last_activity,
                        **owner,
                    )
                )
        refs.sort(
            key=lambda ref: (
                (ref.project_name or "").lower(),
                (ref.title or "").lower(),
            )
        )
        return list(_cache_put(cache_key, refs))

    def update_board(
        self,
        board_id: str,
        *,
        flow: Optional[str] = None,
        responsible_kind: Optional[str] = None,
        responsible_name: Optional[str] = None,
        propagate_children: bool = False,
    ) -> TaskBoardRef:
        """
        Update the management declaration of one board.

        Args:
            board_id: ``<project_id>::<board title>`` (the id returned by
                :meth:`board_refs`).
            flow: Board flow; ``None`` keeps the stored value.
            responsible_kind: ``user``, ``profile`` or empty to clear.
            responsible_name: Display name of the responsible.
            propagate_children: Also write the same responsibility to every
                descendant board that has no explicit responsible. Inheritance
                already covers them; this is for teams that prefer explicit
                assignments.

        Returns:
            The refreshed :class:`TaskBoardRef`.
        """
        raw_id = _clean(board_id)
        if "::" not in raw_id:
            raise ValueError("board_id must be '<project_id>::<board title>'")
        project_id, title = raw_id.split("::", 1)
        project_id, title = _clean(project_id), _clean(title)
        if not project_id or not title:
            raise ValueError("board_id must be '<project_id>::<board title>'")

        from codx.junior.chat_manager import ChatManager
        from codx.junior.project.project_discover import find_project_by_id

        settings = find_project_by_id(project_id)
        if settings is None:
            raise ValueError(f"project '{project_id}' not found")
        manager = ChatManager(settings=settings)
        kanban = manager.load_kanban() or {}
        boards = kanban.get("boards") or {}
        board_key = None
        board = None
        for key, value in boards.items():
            if not isinstance(value, dict):
                continue
            if (
                _clean(key).lower() == title.lower()
                or _clean(value.get("title")).lower() == title.lower()
                or _clean(value.get("id")).lower() == title.lower()
            ):
                board_key, board = key, value
                break
        if board is None:
            raise ValueError(f"board '{title}' not found in project '{project_id}'")

        board = dict(board)
        if flow is not None:
            value = _clean(flow).lower() or "agile"
            board["flow"] = value[:40]
        if responsible_kind is not None or responsible_name is not None:
            kind = _clean(responsible_kind).lower()
            name = _clean(responsible_name)
            if name and kind not in {"user", "profile"}:
                kind = "profile"
            board["responsible_kind"] = kind if name else ""
            board["responsible_name"] = name
        boards[board_key] = board

        if propagate_children:
            def _walk(parent: Dict[str, Any], seen: set) -> None:
                parent_id = _clean(parent.get("id") or parent.get("title"))
                if not parent_id or parent_id in seen:
                    return
                seen.add(parent_id)
                for key, child in boards.items():
                    if not isinstance(child, dict):
                        continue
                    reference = _clean(child.get("parent_id"))
                    if reference.lower() not in {
                        parent_id.lower(),
                        _clean(parent.get("title")).lower(),
                    }:
                        continue
                    child = dict(child)
                    if not _clean(child.get("responsible_name")):
                        child["responsible_kind"] = board.get("responsible_kind", "")
                        child["responsible_name"] = board.get("responsible_name", "")
                        child["flow"] = board.get("flow", "agile")
                        boards[key] = child
                    _walk(child, seen)
            _walk(board, set())

        kanban["boards"] = boards
        manager.save_kanban(kanban)
        # The read model caches the board catalogue and the task rows; drop
        # both so the response reflects the write immediately.
        self._boards.pop(project_id, None)
        self._tasks = None
        try:
            from codx.junior.events.collection_events import (
                ACTION_UPDATED,
                COLLECTION_BOARDS,
                emit_collection_event,
            )
            emit_collection_event(
                COLLECTION_BOARDS,
                ACTION_UPDATED,
                {"project_id": project_id, "board": title},
                codx_path=getattr(settings, "codx_path", ""),
                project_id=project_id,
                source="board-management",
            )
        except Exception:  # noqa: BLE001 - a UI refresh hint is optional
            logger.debug("task table: cannot emit the board update", exc_info=True)

        refs = self.board_refs()
        return next(
            (ref for ref in refs if ref.id == f"{project_id}::{title}"),
            next((ref for ref in refs if ref.project_id == project_id and ref.title == title), None),
        )

    def team_refs(self) -> List[Dict[str, Any]]:
        """Teams offered by the task table filter and the board owner picker."""
        cache_key = f"teams::{_scope_key(self.user)}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return list(cached)
        self._load_company_catalog()
        teams = sorted(
            (self._company_teams or {}).values(),
            key=lambda team: (team.get("name") or "").lower(),
        )
        return _cache_put(cache_key, teams)


def _unique(values: Iterable[Any]) -> List[str]:
    """Return unique, non-empty strings preserving the first spelling."""
    seen = set()
    result: List[str] = []
    for value in values:
        text = _clean(value)
        if not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        result.append(text)
    return result


# Made with ❤️ by codx-junior
