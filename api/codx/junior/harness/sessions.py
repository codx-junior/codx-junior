"""
Harness sessions: the DSH-like unit of work of the codx-junior harness.

A **harness session** is a task chat, owned by the project, executed by the
built-in ``codx-junior`` profile in ``task`` mode. It is the object the harness
mode UI lists on the left and follows on the right:

* the chat is the single copy of the conversation (messages, tool events,
  lifecycle events, cost) — exactly like any other task;
* :mod:`codx.junior.harness.prompts` appends the closed-loop contract (survey,
  reproduce, analyse, implement, test, verify, report) to the first message, so
  the same agent runtime becomes a coding harness without a second engine;
* this service only **composes** existing pieces: it creates the task through
  :class:`~codx.junior.chat_manager.ChatManager`, reads the task tree's isolated
  worktree through :class:`~codx.junior.task_workspace.TaskWorkspaceManager` and
  reports the diff of the branch.

Nothing here executes an AI turn. Starting the turn stays on the existing
socket path (``codx-junior-chat``), so a harness session has the same crash
recovery, cancellation, budget and streaming behavior as every other chat.

Naming warning: a harness **session** (this module, `HarnessModeView`) is NOT the
board-native orchestration **run** (`codx/junior/orchestration`, `HarnessView`,
``orchestrator``/``delegate`` tools, ``run_id``), which splits a request into
plan steps executed in parallel in the background. See
``api/docs/harness-and-orchestration.md``.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import prompts
from .session_events import (
    SESSION_ACTION_CHANGED,
    SESSION_ACTION_CREATED,
    SESSION_ACTION_REMOVED,
    SESSION_ACTION_UPDATED,
    emit_session_event,
)

logger = logging.getLogger(__name__)

#: Bounded git call (the API must answer even on a huge repository).
GIT_TIMEOUT_SECONDS = 20

#: Statuses a session summary can report.
SESSION_RUNNING = "running"
SESSION_DONE = "done"
SESSION_FAILED = "failed"
SESSION_IDLE = "idle"

#: Where a session turn runs.
#:
#: * ``worktree`` (default): an isolated task worktree cut from the ticket
#:   branch; the main checkout is never modified and the turn is committed on
#:   the task branch.
#: * ``current``: the project checkout itself, on the ticket branch (the
#:   selected branch is checked out when needed). Changes stay in the working
#:   tree, exactly like an interactive chat.
WORKSPACE_WORKTREE = "worktree"
WORKSPACE_CURRENT = "current"
WORKSPACE_MODES = (WORKSPACE_WORKTREE, WORKSPACE_CURRENT)


def _workspace_mode(value: Any, default: str = WORKSPACE_WORKTREE) -> str:
    """Normalise a workspace mode (unknown/empty values use *default*)."""
    mode = str(value or "").strip().lower()
    return mode if mode in WORKSPACE_MODES else default


#: Tools whose arguments name files written by the session (diff fallback).
_WRITE_TOOLS = {
    "project_write_file",
    "project_apply_file_changes",
    "apply_file_changes",
    "code_writer",
    "project_create_file",
    "project_delete_file",
    "restore_changes",
}

_PATH_KEYS = ("file_path", "path", "file", "filename", "filepath")


def harness_descriptor(meta: Any) -> Dict[str, Any]:
    """
    Return the ``harness_mode`` descriptor of a chat ``meta_data``.

    Args:
        meta: ``Chat.meta_data`` (may be ``None``).

    Returns:
        The descriptor dict, empty when the chat is not a harness session.
    """
    if not isinstance(meta, dict):
        return {}
    descriptor = meta.get(prompts.HARNESS_META_KEY)
    if isinstance(descriptor, dict):
        return descriptor
    return {"enabled": True} if descriptor else {}


def project_checkout(settings: Any) -> str:
    """Absolute path of the project checkout the session turns run in."""
    path = str(getattr(settings, "abs_project_path", "") or "")
    if path and os.path.isdir(path):
        return path
    return str(getattr(settings, "project_path", "") or "")


def current_branch(path: str) -> str:
    """Name of the branch checked out in *path* ('' when unknown)."""
    if not path:
        return ""
    ok, output = _run_git(path, ["rev-parse", "--abbrev-ref", "HEAD"])
    name = str(output or "").strip()
    if not ok or not name or name == "HEAD":
        return ""
    return name


def branch_exists(path: str, branch: str) -> bool:
    """Tell whether *branch* is a local branch of the repository at *path*."""
    if not path or not branch:
        return False
    ok, _ = _run_git(
        path, ["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"]
    )
    return bool(ok)


def is_git_repository(path: str) -> bool:
    """Tell whether *path* is inside a git working tree."""
    if not path:
        return False
    ok, output = _run_git(path, ["rev-parse", "--is-inside-work-tree"])
    return bool(ok and str(output or "").strip().lower() == "true")


def checkout_branch(path: str, branch: str) -> Tuple[bool, str]:
    """
    Check out *branch* in the project checkout.

    Used by a ``current``-workspace session: a ticket bound to another branch is
    executed in this checkout, so the checkout follows the selected branch (and
    git refuses when the working tree would be overwritten). A ``worktree``
    session never calls this; it cuts its own checkout from the branch.
    """
    return _run_git(path, ["checkout", branch])


class HarnessSessionError(RuntimeError):
    """A harness session request is invalid or the session does not exist."""


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    """Return the current UTC instant as ISO-8601."""
    return datetime.now(timezone.utc).isoformat()


def _parse_time(value: Any) -> Optional[datetime]:
    """Parse an ISO timestamp (naive values are treated as UTC)."""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _seconds_between(start: Any, end: Any) -> int:
    """Return the non-negative number of seconds between two timestamps."""
    first, last = _parse_time(start), _parse_time(end)
    if first is None or last is None:
        return 0
    return max(0, int((last - first).total_seconds()))


# ---------------------------------------------------------------------------
# Git helpers (best effort: a diff is never required to open a session)
# ---------------------------------------------------------------------------


def _run_git(path: str, args: List[str]) -> Tuple[bool, str]:
    """Run one read-only git command; return ``(ok, stdout)``."""
    if not path or not os.path.isdir(path):
        return False, ""
    try:
        completed = subprocess.run(
            ["git", "--no-pager", "-c", "core.quotepath=false", *args],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as ex:
        logger.debug("Harness session: git %s failed: %s", args, ex)
        return False, ""
    if completed.returncode != 0:
        return False, completed.stdout or ""
    return True, completed.stdout or ""


def _run_git_full(path: str, args: List[str]) -> Tuple[bool, str, str]:
    """Run one git command; return ``(ok, stdout, stderr)``.

    Used by the merge action, where the reason of a failure (a conflict, a
    locked worktree, a missing branch) must be shown to the user instead of
    being swallowed like in the read-only diff helpers.
    """
    if not path or not os.path.isdir(path):
        return False, "", f"Path not found: {path}"
    try:
        completed = subprocess.run(
            ["git", "--no-pager", "-c", "core.quotepath=false", *args],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as ex:
        logger.debug("Harness session: git %s failed: %s", args, ex)
        return False, "", str(ex)
    return (
        completed.returncode == 0,
        completed.stdout or "",
        completed.stderr or "",
    )


def _numstat(
    path: str, base: Optional[str], paths: Optional[Iterable[str]] = None
) -> Dict[str, Dict[str, Any]]:
    """
    Return ``{file: {additions, deletions}}`` for ``base..HEAD``.

    Args:
        path: Checkout to run git in.
        base: Base reference; ``None`` compares the working tree with HEAD.
        paths: Optional path filter (used by the non-worktree fallback).
    """
    args = ["diff", "--numstat"]
    args.append(f"{base}..HEAD" if base else "HEAD")
    selected = [str(item) for item in (paths or []) if str(item).strip()]
    if selected:
        args += ["--", *selected]
    ok, output = _run_git(path, args)
    if not ok:
        return {}
    result: Dict[str, Dict[str, Any]] = {}
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added, removed, file_path = parts[0], parts[1], parts[2]
        # Binary files report '-'; renames are "old => new": keep the new path.
        file_path = file_path.split("=>")[-1].strip()
        result[file_path] = {
            "additions": int(added) if added.isdigit() else 0,
            "deletions": int(removed) if removed.isdigit() else 0,
        }
    return result


def _name_status(
    path: str, base: Optional[str], paths: Optional[Iterable[str]] = None
) -> Dict[str, str]:
    """Return ``{file: status}`` for ``base..HEAD`` (A/M/D/R/T)."""
    args = ["diff", "--name-status"]
    args.append(f"{base}..HEAD" if base else "HEAD")
    selected = [str(item) for item in (paths or []) if str(item).strip()]
    if selected:
        args += ["--", *selected]
    ok, output = _run_git(path, args)
    if not ok:
        return {}
    statuses: Dict[str, str] = {}
    labels = {
        "A": "added",
        "D": "deleted",
        "R": "renamed",
        "C": "copied",
        "T": "typechange",
        "M": "modified",
    }
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        code = (parts[0] or "").strip()[:1]
        file_path = parts[-1].strip()
        if file_path:
            statuses[file_path] = labels.get(code, "modified")
    return statuses


def _working_tree_files(
    path: str, paths: Optional[Iterable[str]] = None
) -> List[str]:
    """Return the files with uncommitted changes (untracked included)."""
    args = ["status", "--porcelain"]
    selected = [str(item) for item in (paths or []) if str(item).strip()]
    if selected:
        args += ["--", *selected]
    ok, output = _run_git(path, args)
    if not ok:
        return []
    result = []
    for line in output.splitlines():
        if len(line) < 4:
            continue
        file_path = line[3:].strip().strip('"')
        if " -> " in file_path:
            file_path = file_path.split(" -> ")[-1].strip().strip('"')
        if file_path:
            result.append(file_path)
    return result


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class HarnessSessionService:
    """
    Create, list and inspect harness sessions of one project.

    Args:
        settings: Project settings (``codx_path``, ``project_id``...).
        chat_manager: Optional ``ChatManager`` (built lazily from *settings*).
        user: Optional username used for the created messages.
    """

    def __init__(
        self,
        settings: Any,
        chat_manager: Any = None,
        user: Optional[str] = None,
    ) -> None:
        self.settings = settings
        self.chat_manager = chat_manager
        self.user = str(user or "harness")

    # -- dependencies -----------------------------------------------------

    def _manager(self) -> Any:
        """Return (creating if needed) the project ChatManager."""
        if self.chat_manager is None:
            from codx.junior.chat_manager import ChatManager

            self.chat_manager = ChatManager(settings=self.settings)
        return self.chat_manager

    @property
    def codx_path(self) -> str:
        """The project's ``.codx`` folder (harness state lives there)."""
        return str(getattr(self.settings, "codx_path", "") or "")

    @property
    def project_id(self) -> Optional[str]:
        """The project id recorded on created sessions."""
        return getattr(self.settings, "project_id", None) or None

    # -- change notifications ---------------------------------------------

    def _emit_session(
        self,
        action: str,
        session: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        session_ids: Optional[Iterable[str]] = None,
    ) -> bool:
        """
        Announce that the session list changed (best effort, never raises).

        The harness sidebar is fed by socket events instead of polling
        ``GET /harness/sessions``: this is the single place a write says so.
        When only the id is known the summary is rebuilt from the chat, so the
        client can patch its row without asking the API.

        Args:
            action: ``created`` / ``updated`` / ``removed`` / ``changed``.
            session: Summary of the affected session, when already built.
            session_id: Id of the affected session (summary loaded from it).
            session_ids: Ids that left the list (archive).

        Returns:
            ``True`` when the event was queued.
        """
        if session is None and session_id:
            try:
                session = self.summary(self._find(session_id))
            except Exception as ex:  # the row is gone or unreadable: coarse event
                logger.debug(
                    "Harness session: no summary for '%s' (%s)", session_id, ex
                )
                session = None
                action = SESSION_ACTION_CHANGED
        return emit_session_event(
            action=action,
            session=session,
            session_ids=session_ids,
            settings=self.settings,
        )

    # -- board ------------------------------------------------------------

    def ensure_board(self) -> None:
        """
        Create the ``Harness`` board on first use (best effort).

        The session lives in a normal board so it stays visible in the board
        view and in Follow-up; the harness mode is an alternative lens over the
        same task, never a second storage.
        """
        manager = self._manager()
        try:
            kanban = manager.load_kanban() or {}
            boards = kanban.get("boards")
            if not isinstance(boards, dict):
                boards = {}
                kanban["boards"] = boards
            existing = {
                str(name).strip().lower() for name in boards.keys()
            }
            if prompts.HARNESS_BOARD.lower() in existing:
                return
            boards[prompts.HARNESS_BOARD] = {
                "title": prompts.HARNESS_BOARD,
                "description": (
                    "Harness sessions: tasks executed end to end by the "
                    "codx-junior harness (survey, fix, test, report)."
                ),
                "type": "kanban",
                "columns": [
                    {"title": column["title"], "status": column["status"]}
                    for column in prompts.HARNESS_BOARD_COLUMNS
                ],
            }
            manager.save_kanban(kanban)
        except Exception as ex:  # pragma: no cover - a board must never block a session
            logger.warning("Harness session: cannot ensure the board: %s", ex)

    # -- classification ---------------------------------------------------

    @staticmethod
    def is_harness_chat(chat: Any) -> bool:
        """
        Tell whether *chat* is a harness session.

        Args:
            chat: A ``Chat`` (full or metadata projection).

        Returns:
            True when the chat carries the harness tag or the harness descriptor
            in its meta_data. The board is a display location, not identity: an
            orchestration step card or a manually moved task on the same board
            is not a harness session.
        """
        if chat is None:
            return False
        tags = getattr(chat, "tags", None) or []
        if prompts.HARNESS_TAG in tags:
            return True
        return prompts.is_harness_meta(getattr(chat, "meta_data", None))

    # -- summary ----------------------------------------------------------

    @staticmethod
    def _last_message(chat: Any) -> Optional[Any]:
        """Return the newest visible message of *chat*, when loaded."""
        messages = getattr(chat, "messages", None) or []
        for message in reversed(messages):
            if not getattr(message, "unsent", False):
                return message
        return None

    @staticmethod
    def _first_user_message(chat: Any) -> Optional[Any]:
        """Return the first user message of *chat*, when loaded."""
        for message in getattr(chat, "messages", None) or []:
            if getattr(message, "role", "") == "user":
                return message
        return None

    def _phase(self, chat: Any) -> str:
        """Resolve the UI phase of a chat (running/done/failed/idle)."""
        process_state = str(
            getattr(chat, "task_process_state", "") or ""
        ).strip().lower()
        pending = int(getattr(chat, "pending_count", 0) or 0)
        if process_state == "running" or pending > 0:
            return SESSION_RUNNING
        if process_state in {"error", "stopped"}:
            return SESSION_FAILED
        status = str(getattr(chat, "status", "") or "").strip().lower()
        if status in {"done", "rejected"} and process_state != "running":
            return SESSION_DONE
        messages = getattr(chat, "messages", None) or []
        answered = any(
            getattr(message, "role", "") == "assistant" for message in messages
        )
        if answered and all(getattr(message, "done", True) for message in messages):
            return SESSION_DONE
        return SESSION_IDLE

    def _session_branch(self, chat: Any) -> str:
        """
        Branch the ticket is bound to ('' when the chat records none).

        The branch is SAVED in the chat model (``Chat.branch``) when the ticket
        is created, so the harness tree can group the tasks by it without
        guessing; the harness descriptor keeps a copy for chats created by an
        older version. A chat without a recorded branch is *unknown*: it is
        never derived from the checkout, because the tree would then file the
        ticket under whatever branch happens to be checked out.
        """
        recorded = str(getattr(chat, "branch", "") or "").strip()
        if recorded:
            return recorded
        descriptor = harness_descriptor(getattr(chat, "meta_data", None))
        return str(descriptor.get("branch") or "").strip()

    def _session_workspace(self, chat: Any) -> str:
        """
        Where the session runs: ``worktree`` or ``current``.

        The choice is saved in the harness descriptor when the ticket is
        created. Sessions created before the option existed keep the historical
        behaviour (an isolated task worktree when isolation is enabled), so a
        missing value is read as ``worktree``.
        """
        descriptor = harness_descriptor(getattr(chat, "meta_data", None))
        return _workspace_mode(descriptor.get("workspace"))

    def stop(self, session_id: str, *, reason: str = "") -> Dict[str, Any]:
        """
        Stop a session and RESET it so a new message can restart the work.

        A harness session reads its phase from the chat (``task_process_state``
        and ``pending_count``), so a turn that ends WITHOUT writing its final
        state leaves the row saying "Working" while nothing executes: a message
        queued when the background turn could not start, an interrupted turn
        whose response stayed ``done=False``, or a process that died holding it.
        Cancelling such a session did nothing (there is no turn to cancel), which
        is why the stop button looked dead.

        This closes every open response of the chat, cancels the durable turn
        records so the recovery worker never restarts them, clears the transient
        process state and returns the refreshed detail. Nothing is deleted: the
        conversation is kept and the next message starts a fresh turn.

        Args:
            session_id: Session (= task chat) id.
            reason: Error text stamped on the messages that are closed.

        Returns:
            The session detail, plus ``stopped``, ``stopped_turns`` and
            ``closed_messages``.
        """
        from codx.junior.chat.turn_store import (
            get_turn_store,
            repair_incomplete_messages,
        )

        # Raises HarnessSessionError for an unknown/foreign session before any
        # state is touched.
        self.get(session_id)

        manager = self._manager()
        stopped_turns = 0
        if self.codx_path:
            try:
                stopped_turns = get_turn_store(self.codx_path).cancel_chat(session_id)
            except Exception as ex:  # pragma: no cover - defensive
                logger.warning(
                    "Harness session stop '%s': cannot cancel its turns: %s",
                    session_id,
                    ex,
                )

        closed = 0
        chat = self._find(session_id)
        if chat is not None:
            # "Stop" must ALWAYS close the response: nobody else would write its
            # final state, and until it is written the session stays `running`.
            closed = repair_incomplete_messages(
                chat,
                manager,
                error=reason or "The turn was stopped by the user",
            )
            # The transient fields the session list renders: recompute them from
            # the repaired chat, so the sidebar row flips to its real phase
            # instead of the stale `running` it was showing.
            try:
                messages = list(getattr(chat, "messages", None) or [])
                visible = [
                    message
                    for message in messages
                    if not getattr(message, "unsent", False)
                    and not getattr(message, "hide", False)
                ]
                chat.pending_count = sum(
                    1 for message in visible if getattr(message, "done", True) is False
                )
                if not chat.pending_count:
                    chat.task_process_state = "idle"
                    chat.task_process_error = ""
                manager.save_chat(chat)
            except Exception as ex:  # pragma: no cover - defensive
                logger.debug(
                    "Harness session stop '%s': cannot refresh its state: %s",
                    session_id,
                    ex,
                )

        detail = self.get(session_id)
        detail["stopped"] = True
        detail["stopped_turns"] = int(stopped_turns or 0)
        detail["closed_messages"] = int(closed or 0)
        try:
            self._emit_session(SESSION_ACTION_CHANGED, session_id=session_id)
        except Exception:  # pragma: no cover - the event is best effort
            logger.debug("Harness session stop '%s': no event emitted", session_id)
        return detail

    def archive(
        self,
        *,
        session_ids: Optional[Iterable[str]] = None,
        branch: Optional[str] = None,
        phase: Optional[str] = None,
        all_sessions: bool = False,
        user: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Archive harness sessions (branch node and project menu actions).

        Archiving compresses the task chat, so it leaves the live tree, the
        boards and the listings.

        Args:
            session_ids: Explicit sessions to archive.
            branch: Archive every session bound to this branch.
            phase: Only sessions in this phase (``done``).
            all_sessions: Archive every session of the project.
            user: Author recorded by the archive.

        Returns:
            ``{"archived": [...], "count": n, "failed": [...]}``.
        """
        ids = [str(item).strip() for item in (session_ids or []) if str(item).strip()]
        if ids:
            validated: List[str] = []
            for session_id in ids:
                try:
                    found = self._find(session_id)
                except HarnessSessionError:
                    continue
                validated.append(str(getattr(found, "id", "") or session_id))
            ids = validated
        else:
            wanted_branch = str(branch or "").strip()
            wanted_phase = str(phase or "").strip().lower()
            if not (wanted_branch or wanted_phase or all_sessions):
                return {"archived": [], "count": 0, "failed": []}
            for summary in self.list(limit=1000):
                if wanted_branch and str(summary.get("branch") or "") != wanted_branch:
                    continue
                if wanted_phase and str(summary.get("phase") or "") != wanted_phase:
                    continue
                session_id = str(summary.get("session_id") or "")
                if session_id:
                    ids.append(session_id)

        manager = self._manager()
        archived: List[str] = []
        failed: List[Dict[str, str]] = []
        for session_id in ids:
            try:
                manager.archive_chat(chat_id=session_id, user=user or self.user)
                archived.append(session_id)
            except Exception as ex:  # pragma: no cover - reported to the caller
                failed.append({"session_id": session_id, "error": str(ex)})
        if archived:
            # Announced once for the whole batch: the clients drop every row.
            self._emit_session(SESSION_ACTION_REMOVED, session_ids=archived)
        return {"archived": archived, "count": len(archived), "failed": failed}

    def summary(self, chat: Any) -> Dict[str, Any]:
        """
        Build the compact session row shown by the harness sidebar.

        Args:
            chat: A ``Chat`` (metadata projection or full document).

        Returns:
            A JSON-safe summary with timings, phase, last activity and cost.
        """
        messages = getattr(chat, "messages", None) or []
        first = self._first_user_message(chat) if messages else None
        last = self._last_message(chat) if messages else None
        started_at = (
            getattr(chat, "created_at", "") or getattr(chat, "updated_at", "")
        )
        last_at = (
            getattr(last, "created_at", "")
            or getattr(chat, "updated_at", "")
            or getattr(chat, "created_at", "")
        )
        latest = getattr(chat, "task_latest_message", None) or None
        if not last_at and isinstance(latest, dict):
            last_at = latest.get("created_at") or ""
        preview = ""
        if isinstance(latest, dict):
            preview = str(latest.get("content") or "")[:280]
        elif last is not None:
            preview = str(getattr(last, "content", "") or "")[:280]
        if first is not None and getattr(first, "role", "") == "user":
            preview = preview or prompts.strip_session_brief(
                getattr(first, "content", "")
            )[:280]

        return {
            "session_id": str(getattr(chat, "id", "") or ""),
            "chat_id": str(getattr(chat, "id", "") or ""),
            "name": str(getattr(chat, "name", "") or "Harness session"),
            "description": str(getattr(chat, "description", "") or ""),
            "phase": self._phase(chat),
            "process_state": str(getattr(chat, "task_process_state", "") or ""),
            "process_error": getattr(chat, "task_process_error", None),
            "status": str(getattr(chat, "status", "") or ""),
            "board": str(getattr(chat, "board", "") or ""),
            "column": str(getattr(chat, "column", "") or ""),
            "profiles": list(getattr(chat, "profiles", None) or []),
            "model": str(getattr(chat, "llm_model", "") or ""),
            "created_at": started_at,
            "updated_at": str(getattr(chat, "updated_at", "") or ""),
            "last_activity_at": last_at,
            "duration_seconds": _seconds_between(started_at, last_at),
            "cost_cxjcoins": round(float(getattr(chat, "cost", 0.0) or 0.0), 6),
            "budget_cxjcoins": float(getattr(chat, "estimation_cost", 0.0) or 0.0),
            "preview": prompts.strip_session_brief(preview).strip(),
            "message_count": int(
                getattr(chat, "message_count", 0) or len(messages) or 0
            ),
            "branch": self._session_branch(chat),
            "workspace_mode": self._session_workspace(chat),
            "run_id": getattr(chat, "run_id", None),
        }

    # -- create -----------------------------------------------------------

    def create(
        self,
        prompt: str,
        *,
        name: Optional[str] = None,
        profiles: Optional[Iterable[str]] = None,
        model: Optional[str] = None,
        budget_cxjcoins: Optional[float] = None,
        attachments: Optional[Iterable[Any]] = None,
        branch: Optional[str] = None,
        workspace: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Create a harness session (chat + first user message) and persist it.

        Args:
            prompt: The user's request (the ticket).
            name: Optional title; defaults to the first line of *prompt*.
            profiles: Profiles for the session; ``codx-junior`` is always added.
            model: Optional LLM model (``Chat.llm_model``).
            budget_cxjcoins: Optional chat budget.
            branch: Ticket branch (the worktree base, or the branch checked out
                when ``workspace="current"``).
            workspace: ``worktree`` (isolated task worktree, default) or
                ``current`` (run in the project checkout on the ticket branch).
                The choice is persisted on the chat and every follow-up turn
                honours it.

        Returns:
            The session summary of the created chat.

        Raises:
            HarnessSessionError: When the prompt is empty, the workspace mode is
                unknown or the checkout of the ticket branch is refused.
        """
        from codx.junior.db import Chat, Message

        prepared = _attachments(attachments)
        text = str(prompt or "").strip()
        if not text and not prepared:
            raise HarnessSessionError("The session prompt cannot be empty")
        # A pasted screenshot with no text is a valid ticket.
        text = text or "Review the attached file."

        requested = [
            str(profile or "").strip()
            for profile in (profiles or [])
            if str(profile or "").strip()
        ]
        # `codx-junior-max` already inherits `codx-junior`; adding both would
        # duplicate the profile content and the effort policy. Only add the
        # base harness profile when the caller did not name a harness tier.
        has_harness_tier = any(
            name == prompts.HARNESS_PROFILE or name.startswith(f"{prompts.HARNESS_PROFILE}-")
            for name in requested
        )
        if has_harness_tier:
            # The harness profile leads (it owns the behaviour); any extra
            # profile the caller asked for follows it.
            harness = [
                name for name in requested
                if name == prompts.HARNESS_PROFILE
                or name.startswith(f"{prompts.HARNESS_PROFILE}-")
            ]
            tiers = [
                name for name in harness
                if name.startswith(f"{prompts.HARNESS_PROFILE}-")
            ]
            # A tier already inherits the base profile: never compose both.
            harness = tiers or harness[:1]
            ordered = [*harness, *[name for name in requested if name not in harness]]
        else:
            ordered = [prompts.HARNESS_PROFILE, *requested]
        selected: List[str] = []
        for profile in ordered:
            if profile and profile not in selected:
                selected.append(profile)

        # The ticket is bound to a branch. `current` runs in the project
        # checkout, so the selected branch must be the checked out one; `git
        # checkout` refuses a dirty tree and the refusal is returned to the
        # composer instead of silently working on the wrong branch.
        #
        # `worktree` (default) gets its own checkout cut from the ticket branch:
        # the main checkout is never touched and the work is committed on a
        # `codx/task/...` branch that the Git view can review.
        requested_workspace = str(workspace or "").strip().lower()
        if requested_workspace and requested_workspace not in WORKSPACE_MODES:
            raise HarnessSessionError(
                f"Unknown workspace '{workspace}' (expected one of "
                f"{', '.join(WORKSPACE_MODES)})"
            )
        workspace_mode = requested_workspace or WORKSPACE_WORKTREE
        project_path = project_checkout(self.settings)
        session_branch = str(branch or "").strip() or current_branch(project_path)
        if workspace_mode == WORKSPACE_CURRENT:
            if (
                session_branch
                and project_path
                and branch_exists(project_path, session_branch)
            ):
                active = current_branch(project_path)
                if active and active != session_branch:
                    switched, output = checkout_branch(project_path, session_branch)
                    if not switched:
                        raise HarnessSessionError(
                            f"Cannot switch the project to branch '{session_branch}': "
                            f"{str(output or '').strip()[:400]}"
                        )
        elif (
            session_branch
            and project_path
            and is_git_repository(project_path)
            and not branch_exists(project_path, session_branch)
        ):
            # A worktree must be cut from a branch that exists: git cannot
            # create it from an unknown ref.
            raise HarnessSessionError(
                f"Branch '{session_branch}' does not exist in the project"
            )

        manager = self._manager()
        self.ensure_board()
        now = _now_iso()
        chat_id = str(uuid.uuid4())
        session_name = (str(name or "").strip() or prompts.session_name(text))[:160]
        budget = float(budget_cxjcoins or 0.0) or None

        message = Message(
            doc_id=str(uuid.uuid4()),
            role="user",
            content=prompts.session_brief(text),
            user=self.user,
            project_id=self.project_id,
            profiles=selected,
            created_at=now,
            updated_at=now,
            done=True,
            # The harness contract is instruction text, not project knowledge:
            # never feed it to the RAG index.
            disable_knowledge=True,
            attachments=prepared,
        )
        chat = Chat(
            id=chat_id,
            name=session_name,
            description=text[:4000],
            mode=prompts.HARNESS_MODE,
            board=prompts.HARNESS_BOARD,
            column=prompts.HARNESS_COLUMN,
            status="doing",
            project_id=self.project_id,
            owner_project_id=self.project_id,
            # The ticket branch is part of the chat model: the harness tree
            # groups the tasks by it (no branch -> the "Unknown" node).
            branch=session_branch,
            profiles=selected,
            llm_model=model or None,
            estimation_cost=budget,
            tags=[prompts.HARNESS_TAG],
            meta_data={
                prompts.HARNESS_META_KEY: {
                    "enabled": True,
                    "profile": prompts.HARNESS_PROFILE,
                    "engine": "chat",
                    "brief": "harness-v1",
                    "created_by": self.user,
                    "branch": session_branch,
                    "workspace": workspace_mode,
                }
            },
            messages=[message],
            # Harness chats are flagged for auto-initialization so the chat
            # engine derives the name (and the organizer the board/column) on
            # the first turn, exactly like a chat created from the chat UI.
            auto_initialize=True,
            created_at=now,
            updated_at=now,
        )
        saved = manager.save_chat(chat=chat)
        summary = self.summary(saved or chat)
        # The sidebar of every open tab adds the row without asking the API.
        self._emit_session(SESSION_ACTION_CREATED, session=summary)
        return summary

    # -- list -------------------------------------------------------------

    def list(self, *, limit: int = 50, phase: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        List the project's harness sessions in CREATION order (newest first).

        The order never changes when a turn updates a chat: the sidebar keeps
        each task where it was created instead of moving the running one to the
        top on every poll.

        Args:
            limit: Maximum number of sessions.
            phase: Optional phase filter (``running``, ``done``...).

        Returns:
            Session summaries.
        """
        manager = self._manager()
        try:
            chats = manager.list_chats()
        except Exception as ex:
            logger.warning("Harness session: cannot list chats: %s", ex)
            return []
        sessions = [chat for chat in chats if self.is_harness_chat(chat)]
        sessions.sort(
            key=lambda chat: _parse_time(getattr(chat, "created_at", ""))
            or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
        result = []
        for chat in sessions:
            summary = self.summary(chat)
            if phase and summary["phase"] != phase:
                continue
            result.append(summary)
            if limit and len(result) >= int(limit):
                break
        return result

    # -- detail -----------------------------------------------------------

    def _find(self, session_id: str) -> Any:
        """Load one harness chat or raise :class:`HarnessSessionError`."""
        chat_id = str(session_id or "").strip()
        if not chat_id:
            raise HarnessSessionError("A session id is required")
        try:
            chat = self._manager().find_by_id(chat_id)
        except Exception as ex:
            logger.warning("Harness session: cannot load '%s': %s", chat_id, ex)
            chat = None
        if chat is None:
            raise HarnessSessionError(f"Harness session '{chat_id}' not found")
        if not self.is_harness_chat(chat):
            raise HarnessSessionError(
                f"Chat '{chat_id}' is not a harness session"
            )
        return chat

    def get(self, session_id: str) -> Dict[str, Any]:
        """
        Return everything the harness view needs for one session.

        Args:
            session_id: Chat id of the session.

        Returns:
            ``{session, chat, metrics, workspace, diff, files, run, audit}``.
            Every computed block degrades to an empty value: a missing git
            repository or worktree never prevents opening the conversation.
        """
        chat = self._find(session_id)
        self._restore_transcript(chat)
        summary = self.summary(chat)
        messages = list(getattr(chat, "messages", None) or [])
        first = self._first_user_message(chat)
        last = self._last_message(chat)
        started_at = (
            getattr(first, "created_at", "")
            if first is not None
            else getattr(chat, "created_at", "")
        )
        finished_at = (
            getattr(last, "created_at", "")
            if last is not None
            else getattr(chat, "updated_at", "")
        )

        metrics = {
            "duration_seconds": _seconds_between(started_at, finished_at),
            "started_at": started_at,
            "finished_at": finished_at,
            "messages": len(messages),
            "tool_calls": sum(
                len(getattr(message, "tool_events", None) or [])
                for message in messages
            ),
            "errors": sum(
                1
                for message in messages
                for event in (getattr(message, "tool_events", None) or [])
                if getattr(event, "status", "") == "error"
            ),
            "input_tokens": sum(
                int(getattr(getattr(message, "cost_info", None), "input_tokens", 0) or 0)
                for message in messages
            ),
            "output_tokens": sum(
                int(getattr(getattr(message, "cost_info", None), "output_tokens", 0) or 0)
                for message in messages
            ),
        }

        workspace = self._workspace(chat)
        diff, diff_source = self._diff(chat, workspace, self._write_paths(messages))
        files = self._session_files(messages, diff)
        run = self._run(chat)
        audit = self._audit(chat)

        return {
            "session": summary,
            "chat": chat.model_dump(mode="json"),
            "metrics": metrics,
            "workspace": workspace,
            "diff": {**diff, "source": diff_source},
            "files": files,
            "run": run,
            "audit": audit,
        }

    def _restore_transcript(self, chat: Any) -> bool:
        """
        Unarchive the messages of a harness session (legacy task-mode cleanup).

        Before the engine learned that a harness session is a durable
        transcript, every finished turn archived the previous messages. Those
        sessions are still on disk: clear the flag in memory and persist the
        repair so both the review lens and the next turn see the full work.

        Args:
            chat: The harness chat to repair.

        Returns:
            True when at least one message was unarchived and saved.
        """
        changed = False
        for message in getattr(chat, "messages", None) or []:
            if getattr(message, "hide", False):
                message.hide = False
                changed = True
        if changed:
            try:
                self._manager().save_chat(chat=chat, chat_only=True)
            except Exception as ex:  # pragma: no cover - repair is best effort
                logger.debug("Harness session: cannot persist transcript repair: %s", ex)
        return changed

    def _workspace(self, chat: Any) -> Optional[Dict[str, Any]]:
        """Return the task worktree of the session, when isolation is on."""
        try:
            from codx.junior.task_workspace import TaskWorkspaceManager

            workspace = TaskWorkspaceManager(self.settings).find(chat)
            if workspace is None:
                return None
            payload = workspace.public()
            payload["git_dir"] = os.path.join(workspace.path, ".git")
            return payload
        except Exception as ex:
            logger.debug("Harness session: cannot read workspace: %s", ex)
            return None

    def _diff(
        self,
        chat: Any,
        workspace: Optional[Dict[str, Any]],
        tool_paths: Optional[Iterable[str]] = None,
    ) -> Tuple[Dict[str, Any], str]:
        """
        Return the session branch diff and where it was read from.

        The run writes into the task worktree and commits there; the diff of
        that branch is the truthful "files changed" list. Without a worktree the
        turn runs in the project checkout, so the diff is restricted to the
        files the session's write tools actually named (never every unrelated
        uncommitted change of the checkout).
        """
        path = (workspace or {}).get("path") or ""
        base = (workspace or {}).get("base_ref") or ""
        source = "worktree" if path else "project"
        selected = [str(item) for item in (tool_paths or []) if str(item).strip()]
        if not path:
            path = str(getattr(self.settings, "abs_project_path", "") or "")
            if not selected:
                # Nothing was written: do not blame the checkout.
                return {
                    "files": [], "additions": 0, "deletions": 0,
                    "branch": "", "base_ref": "", "commit": "",
                }, source
        stats = _numstat(path, base or None, selected if not workspace else None)
        statuses = _name_status(path, base or None, selected if not workspace else None)
        # Untracked/new files do not appear in `git diff --numstat HEAD`.
        for file_path in _working_tree_files(path, selected if not workspace else None):
            if file_path not in stats:
                stats[file_path] = {"additions": 0, "deletions": 0}
                statuses.setdefault(file_path, "added" if not workspace else "modified")
        files = []
        for file_path, counters in sorted(stats.items()):
            files.append({
                "path": file_path,
                "additions": int(counters.get("additions") or 0),
                "deletions": int(counters.get("deletions") or 0),
                "status": statuses.get(file_path, "modified"),
            })
        return {
            "files": files,
            "additions": sum(item["additions"] for item in files),
            "deletions": sum(item["deletions"] for item in files),
            "branch": (workspace or {}).get("branch") or "",
            "base_ref": base,
            "commit": (workspace or {}).get("last_commit") or "",
        }, source

    @staticmethod
    def _request_paths(request: Any) -> List[str]:
        """Extract the file paths named by a tool request."""
        if not isinstance(request, dict):
            return []
        found: List[str] = []
        for key in _PATH_KEYS:
            value = request.get(key)
            if isinstance(value, str) and value.strip():
                found.append(value.strip())
        changes = request.get("changes")
        if isinstance(changes, list):
            for change in changes:
                if isinstance(change, dict):
                    for key in _PATH_KEYS:
                        value = change.get(key)
                        if isinstance(value, str) and value.strip():
                            found.append(value.strip())
        return found

    def _write_paths(self, messages: List[Any]) -> List[str]:
        """Return the unique files named by successful write-tool calls."""
        found: List[str] = []
        for message in messages:
            for event in getattr(message, "tool_events", None) or []:
                if getattr(event, "tool", "") not in _WRITE_TOOLS:
                    continue
                if getattr(event, "status", "") == "error":
                    continue
                for file_path in self._request_paths(getattr(event, "request", None)):
                    if file_path not in found:
                        found.append(file_path)
        return found

    def _session_files(
        self, messages: List[Any], diff: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Return the files touched by the session.

        The branch diff wins (it carries the real line counts). A session that
        did not use a worktree falls back to the write tools' arguments, so the
        "files changed" block is never empty when the agent edited something.
        """
        known = {
            item["path"]: dict(item)
            for item in (diff.get("files") or [])
        }
        for message in messages:
            for event in getattr(message, "tool_events", None) or []:
                if getattr(event, "tool", "") not in _WRITE_TOOLS:
                    continue
                if getattr(event, "status", "") == "error":
                    continue
                for file_path in self._request_paths(getattr(event, "request", None)):
                    if file_path not in known:
                        known[file_path] = {
                            "path": file_path,
                            "additions": 0,
                            "deletions": 0,
                            "status": "modified",
                        }
        return list(known.values())

    def _run(self, chat: Any) -> Optional[Dict[str, Any]]:
        """Return the orchestration run attached to the chat, when any."""
        run_id = getattr(chat, "run_id", None)
        if not run_id:
            return None
        try:
            from codx.junior.orchestration.store import RunStore

            run = RunStore(self.codx_path).load(str(run_id))
            return {
                "run_id": run.run_id,
                "name": run.name,
                "objective": run.objective,
                "status": run.status,
                "progress": run.progress(),
                "counts": {
                    **run.counts(),
                    "total": len(run.steps),
                },
                "steps": [
                    {
                        "id": step.id,
                        "title": step.title,
                        "status": step.status,
                        "chat_id": step.chat_id,
                        "summary": (step.result.summary if step.result else ""),
                    }
                    for step in run.steps
                ],
            }
        except Exception as ex:
            logger.debug("Harness session: cannot read run '%s': %s", run_id, ex)
            return None

    def _audit(self, chat: Any) -> List[Dict[str, Any]]:
        """Return the audit journal entries of this session."""
        try:
            from codx.junior.harness.audit import HarnessAuditLog

            return HarnessAuditLog(self.codx_path).read(
                limit=100, chat_id=str(getattr(chat, "id", "") or "")
            )
        except Exception as ex:
            logger.debug("Harness session: cannot read the audit journal: %s", ex)
            return []

    # -- execution --------------------------------------------------------

    # -- git actions ------------------------------------------------------

    def merge(self, session_id: str, *, message: str = "") -> Dict[str, Any]:
        """
        Merge the session worktree branch into the checkout and drop the worktree.

        The action does exactly two things: merge (``--no-ff``) the task branch
        of the session into the branch it was cut from, and remove the task
        worktree. The branch itself is kept, and nothing is pushed.

        Conflicts are never guessed: git's automatic merge is attempted first;
        when it conflicts the conflicted files are returned with
        ``status="conflict"`` and the merge is aborted, so the working tree is
        left exactly as it was and the user (or the assistant) resolves it and
        merges again.

        Args:
            session_id: Chat id of the harness session.
            message: Optional merge commit message.

        Returns:
            ``{status, branch, base_branch, worktree_removed, conflicts, message}``
            where ``status`` is ``merged`` or ``conflict``.
        """
        chat = self._find(session_id)
        workspace = self._workspace(chat)
        if not workspace:
            raise HarnessSessionError(
                "This session did not run in a task worktree: there is nothing to merge"
            )
        worktree_path = str(workspace.get("path") or "")
        branch = str(workspace.get("branch") or "")
        if not worktree_path or not os.path.isdir(worktree_path):
            raise HarnessSessionError("The task worktree of this session is gone")
        if not branch:
            raise HarnessSessionError("The task worktree has no branch to merge")

        checkout = project_checkout(self.settings)
        if not is_git_repository(checkout):
            raise HarnessSessionError("The project checkout is not a git repository")

        # Commit whatever the last turn left uncommitted so the branch holds
        # the whole delivery before it is merged.
        try:
            from codx.junior.task_workspace import TaskWorkspaceManager

            TaskWorkspaceManager(self.settings).commit(chat)
        except Exception as ex:  # pragma: no cover - best effort
            logger.debug("Harness session: pre-merge commit failed: %s", ex)

        base_branch = str(workspace.get("base_ref") or "").strip()
        if not base_branch:
            base_branch = current_branch(checkout)
        if not base_branch:
            raise HarnessSessionError("Cannot resolve the base branch of the worktree")
        checked_out = current_branch(checkout)
        if checked_out != base_branch:
            ok, error = checkout_branch(checkout, base_branch)
            if not ok:
                raise HarnessSessionError(
                    f"Cannot check out {base_branch}: {error or 'git refused the checkout'}"
                )

        commit_message = message or f"Merge harness session {session_id} ({branch})"
        ok, _out, error = _run_git_full(
            checkout,
            ["merge", "--no-ff", "-m", commit_message, branch],
        )
        if not ok:
            _ok, conflicted, _err = _run_git_full(
                checkout, ["diff", "--name-only", "--diff-filter=U"]
            )
            conflicts = [
                line.strip() for line in str(conflicted or "").splitlines() if line.strip()
            ]
            # Never leave the checkout half-merged: the worktree keeps the work.
            _run_git_full(checkout, ["merge", "--abort"])
            detail = "; ".join(conflicts) if conflicts else (error or "git merge failed").strip()
            # The worktree state is part of the row: announce it even on failure.
            self._emit_session(SESSION_ACTION_UPDATED, session_id=session_id)
            return {
                "status": "conflict" if conflicts else "error",
                "branch": branch,
                "base_branch": base_branch,
                "worktree_removed": False,
                "conflicts": conflicts,
                "message": (
                    f"Cannot merge {branch} into {base_branch} automatically: {detail}. "
                    "The worktree was kept; resolve the conflicts and merge again, "
                    "or ask the assistant to solve them."
                ),
            }

        # The merge is in: drop the task worktree (the only thing this action
        # removes). The branch stays so the work is still reachable.
        removed, _out, remove_error = _run_git_full(
            checkout, ["worktree", "remove", "--force", worktree_path]
        )
        _run_git_full(checkout, ["worktree", "prune"])
        # The worktree is gone and the branch is merged: every open tab updates
        # the row (git state included) without polling.
        self._emit_session(SESSION_ACTION_UPDATED, session_id=session_id)
        return {
            "status": "merged",
            "branch": branch,
            "base_branch": base_branch,
            "worktree_removed": bool(removed),
            "conflicts": [],
            "message": (
                f"Merged {branch} into {base_branch} and removed the task worktree."
                if removed
                else f"Merged {branch} into {base_branch}; the worktree could not be removed: "
                f"{(remove_error or '').strip()}"
            ),
        }

    async def run_turn(self, session_id: str, engine_session: Any) -> None:
        """
        Execute the next turn of a session where its workspace mode says.

        * ``current``: the turn runs in the project checkout on the ticket
          branch, exactly like an interactive chat (uncommitted changes stay in
          the working tree).
        * ``worktree``: the turn runs through
          :class:`~codx.junior.chat.chat_engine.ChatEngine` with a clone of the
          project settings whose ``abs_project_path`` is the task worktree — the
          exact mechanism
          :class:`~codx.junior.orchestration.executor.StepExecutor` uses for run
          steps. The main checkout is never modified; the turn is committed on
          the task branch afterwards so the session detail can show a real diff
          and the Git view can review/merge it.

        Args:
            session_id: Chat id of the session.
            engine_session: The request ``CODXJuniorSession`` (event manager and
                user are reused; settings are cloned for the worktree).
        """
        # Both edges of a turn are announced: the row goes "running" when the
        # turn starts and lands on its final phase (done/failed) when it ends,
        # which is what replaced the 4s list poll of the harness view.
        self._emit_session(SESSION_ACTION_UPDATED, session_id=session_id)
        try:
            await self._execute_turn(session_id, engine_session)
        finally:
            self._emit_session(SESSION_ACTION_UPDATED, session_id=session_id)

    async def _execute_turn(self, session_id: str, engine_session: Any) -> None:
        """Run the turn where the session workspace says (see :meth:`run_turn`)."""
        chat = self._find(session_id)
        self._restore_transcript(chat)
        if self._session_workspace(chat) == WORKSPACE_CURRENT:
            # Explicitly bound to the current checkout: do not create a
            # worktree, even when task-workspace isolation is enabled.
            await engine_session.chat_with_project(chat_id=session_id)
            return
        base_branch = str(getattr(chat, "branch", "") or "").strip() or None
        try:
            from codx.junior.task_workspace import TaskWorkspaceManager

            workspace_manager = TaskWorkspaceManager(self.settings)
            # `ensure` may create a git worktree (and symlink dependencies):
            # keep that synchronous work off the API event loop.
            workspace = await asyncio.to_thread(
                workspace_manager.ensure, chat, base_branch
            )
        except Exception as ex:  # pragma: no cover - isolation is best effort
            logger.warning("Harness session: task workspace unavailable: %s", ex)
            workspace = None
            workspace_manager = None

        if workspace is None or workspace_manager is None:
            # No git isolation (non-git project / disabled): use the normal
            # session path, exactly like a chat turn.
            await engine_session.chat_with_project(chat_id=session_id)
            return

        try:
            from codx.junior.chat.chat_engine import ChatEngine

            run_settings = workspace_manager.settings_for(workspace, self.settings)
            engine = ChatEngine(
                settings=run_settings,
                event_manager=engine_session.event_manager,
                user=getattr(engine_session, "user", None),
            )
            run_chat, _documents = await engine.chat_with_project(chat=chat)
            chat = run_chat or chat
            # A completed turn is the delivery: move the card to Done so the
            # board agrees with the harness phase. A turn with an error stays
            # in Working; a follow-up reopens it explicitly.
            last = self._last_message(chat)
            if (
                last is not None
                and getattr(last, "role", "") == "assistant"
                and not getattr(last, "error", None)
                and str(getattr(last, "content", "") or "").strip()
            ):
                chat.status = "done"
                chat.column = "Done"
            # Mirror `ChatEngineActions.chat_with_project`: persist through the
            # project session too, so the final message/cost is stable before
            # the branch is committed.
            await engine_session.save_chat(chat)
        finally:
            # Commit whatever the turn produced, even after a failure: a dirty
            # worktree is reviewable, a lost change is not.
            result = await asyncio.to_thread(workspace_manager.commit, chat)
            if result.get("error"):
                logger.warning(
                    "Harness session: could not commit %s: %s",
                    workspace.branch,
                    result["error"],
                )

    # -- follow-up --------------------------------------------------------

    def prompt(
        self,
        session_id: str,
        content: str,
        *,
        profiles: Optional[Iterable[str]] = None,
        model: Optional[str] = None,
        attachments: Optional[Iterable[Any]] = None,
    ) -> Dict[str, Any]:
        """
        Append a follow-up user message to the session.

        The API layer schedules the turn in the background with
        :meth:`run_turn`; this method only persists the message and reopens the
        card.

        Args:
            session_id: Chat id of the session.
            content: Message written by the user.
            profiles: Optional profile override for this message.
            model: Optional model override for the chat.

        Returns:
            The updated session detail.
        """
        from codx.junior.db import Message

        prepared = _attachments(attachments)
        text = str(content or "").strip()
        if not text and not prepared:
            raise HarnessSessionError("The message cannot be empty")
        text = text or "Review the attached file."
        chat = self._find(session_id)
        # The effort tier is a per-turn profile selection: a session started at
        # one tier can be continued at another. The chat keeps the latest
        # selection so the sidebar/header (and the next default) agree with the
        # message that actually ran.
        next_profiles = _profiles(profiles)
        message = Message(
            doc_id=str(uuid.uuid4()),
            role="user",
            content=text,
            user=self.user,
            project_id=getattr(chat, "project_id", None) or self.project_id,
            profiles=next_profiles,
            created_at=_now_iso(),
            updated_at=_now_iso(),
            done=True,
            attachments=prepared,
        )
        # A follow-up reopens the card on the board: the session is working
        # again until the new turn produces its report.
        chat.status = "doing"
        chat.column = prompts.HARNESS_COLUMN
        if next_profiles:
            chat.profiles = next_profiles
        self._manager().add_message(chat=chat, message=message)
        if model:
            chat.llm_model = model
        self._manager().save_chat(chat=chat, chat_only=True)
        detail = self.get(session_id)
        # The queue/turn restarts on the server, so the row flips to "running"
        # (or keeps its phase) without the client polling for it.
        self._emit_session(SESSION_ACTION_UPDATED, session=detail.get("session"))
        return detail


def _profiles(items: Optional[Iterable[Any]]) -> List[str]:
    """
    Normalise the profile list of a follow-up message.

    Args:
        items: Profile names (or profile objects) posted by the client.

    Returns:
        Unique, non-empty profile names in the order received.
    """
    selected: List[str] = []
    for item in items or []:
        name = str(getattr(item, "name", item) or "").strip()
        if name and name not in selected:
            selected.append(name)
    return selected


def _attachments(items: Optional[Iterable[Any]]) -> List[Any]:
    """
    Normalise the attachments posted by a composer.

    A harness composer sends the same JSON a chat message stores
    (``{name, type, data}``); anything that is not a mapping is dropped instead
    of breaking the whole turn, and an empty list stays empty so the message is
    persisted exactly like a text-only one.

    Args:
        items: Attachments sent by the client (dicts or ``ChatAttachment``).

    Returns:
        The attachments to store on the user message.
    """
    prepared: List[Any] = []
    for item in items or []:
        if item is None:
            continue
        if hasattr(item, "model_dump"):
            prepared.append(item.model_dump())
        elif isinstance(item, dict):
            prepared.append(item)
    return prepared
