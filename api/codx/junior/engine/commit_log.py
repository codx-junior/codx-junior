"""Durable history of every git commit attempt of a project.

A commit is the moment work becomes permanent, so **what was attempted** must
stay readable even when the attempt failed: the user needs to know whether the
commit landed, with which sha, or why git refused it — and to check that from
anywhere in the app, not only from the Git view of the repository.

Layout::

    .codx/logs/commits.jsonl     # one line per event, append only

Two events per attempt:

* ``start``: id, started_at, project, repo, branch, user, profile, source,
  message, stage_all.
* ``finish``: id, finished_at, status (``success`` / ``failed``), commit,
  short_commit, files, file_count, error, duration_ms.

The file is append-only on purpose: a process killed in the middle of a commit
leaves its ``start`` line behind, so the attempt is reported as ``running``
instead of disappearing. Readers merge the events of one ``id`` in order.

The commit itself runs in the caller's thread (``record_commit`` wraps the
engine call better than duplicating it in every entry point); the asynchronous
part is the *transport*: the Git view triggers the commit over the socket event
transport and never waits on an HTTP response (see ``sio/git_operations.py``
and ``client/src/api/gitOperationEvents.js``), so the UI keeps working while the
commit runs and receives the result later.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

#: Folder (inside ``.codx``) holding the commit history.
STATE_FOLDER = "logs"
LOG_FILE = "commits.jsonl"

#: Lines kept in the file / attempts returned by default.
MAX_RECORDS = 600
MAX_ENTRIES = 200
#: Paths recorded per attempt (a huge commit must not blow up the log).
MAX_FILES = 100

#: Serialises the writers of one API process (the file is append-only, so a
#: torn line is the only real risk and the fsync below covers the rest).
_LOCK = threading.Lock()


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def _now() -> str:
    """Return the current UTC instant as an ISO 8601 string (seconds)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_attempt_id() -> str:
    """Return a sortable, unique attempt id (``commit-20261130-101530-ab12cd``)."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"commit-{stamp}-{uuid.uuid4().hex[:6]}"


def user_name(user: Any) -> str:
    """Return the user identity of a commit attempt (``""`` when unknown).

    Args:
        user: ``CodxUser``, a session user or any object carrying a name.

    Returns:
        str: ``username`` / ``name`` / ``email`` of the user, or ``""``.
    """
    if not user:
        return ""
    if isinstance(user, str):
        return user
    for attribute in ("username", "name", "email"):
        value = getattr(user, attribute, None)
        if value:
            return str(value)
    return ""


def commit_log_path(settings: Any) -> str:
    """Return the path of the project commit log (``""`` without ``codx_path``).

    Args:
        settings: Project settings.

    Returns:
        str: Absolute path of ``.codx/logs/commits.jsonl``.
    """
    codx_path = getattr(settings, "codx_path", "") or ""
    if not codx_path:
        return ""
    return os.path.join(codx_path, STATE_FOLDER, LOG_FILE)


def _trim(path: str) -> None:
    """Keep the log bounded, rewriting it when it grew too big."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
        if len(lines) <= MAX_RECORDS:
            return
        temporary = f"{path}.tmp-{os.getpid()}"
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.writelines(lines[-MAX_RECORDS:])
        os.replace(temporary, path)
    except OSError as ex:  # pragma: no cover - best effort housekeeping
        logger.debug("Could not trim the commit log %s: %s", path, ex)


def _append(settings: Any, record: Dict[str, Any]) -> None:
    """Append one event to the project commit log (never raises)."""
    path = commit_log_path(settings)
    if not path:
        logger.debug("Commit log skipped: the project has no codx_path")
        return
    with _LOCK:
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as ex:
            # The history is useful but must never break a commit.
            logger.warning("Could not write the commit log %s: %s", path, ex)
            return
        _trim(path)


def _records(settings: Any) -> List[Dict[str, Any]]:
    """Read every event of the project commit log."""
    path = commit_log_path(settings)
    if not path or not os.path.isfile(path):
        return []
    records: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    # A torn line (killed process) must not hide the rest.
                    continue
                if isinstance(record, dict) and record.get("id"):
                    records.append(record)
    except OSError as ex:  # pragma: no cover - unreadable file
        logger.warning("Could not read the commit log %s: %s", path, ex)
        return []
    return records


def resolve_attempts(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge the events of the log into one attempt per id, newest first.

    Args:
        records: Raw events, in file order.

    Returns:
        List[Dict[str, Any]]: Attempts with ``status``, ``started_at``,
        ``finished_at``, ``commit``, ``error``..., newest first.
    """
    attempts: Dict[str, Dict[str, Any]] = {}
    for index, record in enumerate(records):
        attempt_id = str(record.get("id"))
        attempt = attempts.get(attempt_id)
        if attempt is None:
            attempt = {"id": attempt_id, "status": "running", "events": 0, "_order": index}
            attempts[attempt_id] = attempt
        attempt["events"] = int(attempt.get("events") or 0) + 1
        for key, value in record.items():
            if key in ("id", "event"):
                continue
            attempt[key] = value
    # Newest first. Timestamps have a one second resolution, so the position in
    # the file breaks the ties: several commits of the same second must still
    # come back in the order they happened.
    ordered = sorted(
        attempts.values(),
        key=lambda item: (
            item.get("started_at") or item.get("finished_at") or "",
            item.get("_order") or 0,
        ),
        reverse=True,
    )
    return [
        {key: value for key, value in item.items() if key != "_order"}
        for item in ordered
    ]


def list_attempts(settings: Any, limit: int = 50) -> List[Dict[str, Any]]:
    """Return the recorded commit attempts of a project, newest first.

    Args:
        settings: Project settings.
        limit: Maximum number of attempts returned.

    Returns:
        List[Dict[str, Any]]: Attempts (``running`` / ``success`` / ``failed``).
    """
    try:
        limit = max(1, min(int(limit or 50), MAX_ENTRIES))
    except (TypeError, ValueError):
        limit = 50
    return resolve_attempts(_records(settings))[:limit]


def get_attempt(settings: Any, attempt_id: str) -> Optional[Dict[str, Any]]:
    """Return one recorded attempt (``None`` when it does not exist)."""
    wanted = str(attempt_id or "")
    if not wanted:
        return None
    for attempt in resolve_attempts(_records(settings)):
        if attempt.get("id") == wanted:
            return attempt
    return None


# -----------------------------------------------------------------------------
# Recording
# -----------------------------------------------------------------------------
def _repo_root(engine: Any) -> str:
    """Return the repository path of the engine (``""`` when unknown)."""
    getter = getattr(engine, "_get_repo_root", None)
    if callable(getter):
        try:
            return str(getter() or "")
        except Exception:  # pragma: no cover - defensive
            return ""
    settings = getattr(engine, "settings", None)
    return str(getattr(settings, "abs_project_path", "") or "")


def _project_name(settings: Any, repo: str) -> str:
    """Return a human readable project name for the log."""
    for attribute in ("project_name", "name"):
        value = getattr(settings, attribute, None)
        if value:
            return str(value)
    return os.path.basename(repo.rstrip("/")) if repo else ""


def _current_branch(engine: Any, repo: str) -> str:
    """Return the branch the commit will land on (``""`` when unknown)."""
    for attribute in ("get_current_branch", "current_branch"):
        getter = getattr(engine, attribute, None)
        if callable(getter):
            try:
                branch = getter()
                if branch:
                    return str(branch)
            except Exception:  # pragma: no cover - defensive
                pass
    run_git = getattr(engine, "_run_git", None)
    if callable(run_git) and repo:
        try:
            result = run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo)
            return str(result.get("output") or "").strip()
        except Exception:  # pragma: no cover - defensive
            return ""
    return ""


def start_attempt(
    settings: Any,
    message: str = "",
    stage_all: bool = True,
    user: Any = None,
    profile: Optional[str] = None,
    source: str = "api",
    repo: str = "",
    branch: str = "",
    project: str = "",
) -> Dict[str, Any]:
    """Record the **start** of a commit attempt and return it.

    The ``start`` line is written before git runs, so an attempt interrupted by
    a crash is still visible (as ``running``) in the history.

    Returns:
        Dict[str, Any]: The attempt (``id`` among its fields).
    """
    attempt: Dict[str, Any] = {
        "id": new_attempt_id(),
        "started_at": _now(),
        "project": project or "",
        "repo": repo or "",
        "branch": branch or "",
        "user": user_name(user),
        "profile": profile or "",
        "source": source or "api",
        "message": (message or "").strip(),
        "stage_all": bool(stage_all),
        "status": "running",
    }
    _append(settings, {"event": "start", **attempt})
    return attempt


def finish_attempt(
    settings: Any,
    attempt: Dict[str, Any],
    success: bool,
    result: Optional[Dict[str, Any]] = None,
    error: str = "",
    duration_ms: int = 0,
) -> Dict[str, Any]:
    """Record the **end** of a commit attempt and return the merged attempt.

    Args:
        settings: Project settings.
        attempt: Attempt returned by :func:`start_attempt`.
        success: Whether the commit landed.
        result: Engine result (``commit`` / ``short_commit`` / ``files``).
        error: Failure message when the commit did not land.
        duration_ms: Time the commit took.

    Returns:
        Dict[str, Any]: The attempt as stored (status, sha or error, files).
    """
    result = result if isinstance(result, dict) else {}
    files = list(result.get("files") or result.get("staged") or [])
    record: Dict[str, Any] = {
        "id": attempt.get("id"),
        "event": "finish",
        "finished_at": _now(),
        "status": "success" if success else "failed",
        "commit": result.get("commit") or "",
        "short_commit": result.get("short_commit") or "",
        "branch": result.get("branch") or attempt.get("branch") or "",
        "files": files[:MAX_FILES],
        "file_count": len(files),
        "error": (error or "").strip(),
        "duration_ms": int(duration_ms or 0),
    }
    _append(settings, record)
    merged = {**attempt}
    merged.update({key: value for key, value in record.items() if key != "event"})
    return merged


def record_commit(
    engine: Any,
    message: str,
    stage_all: bool = True,
    allow_empty: bool = False,
    no_verify: bool = False,
    user: Any = None,
    profile: Optional[str] = None,
    source: str = "api",
) -> Dict[str, Any]:
    """Commit the working tree, recording the attempt in the project log.

    This is the single entry point of every commit (REST route and socket event
    transport): the attempt is stored before git runs and updated with its
    result, so the history knows about failures too. The engine result is
    extended with ``commit_log`` (the stored attempt) and is returned untouched
    otherwise, so the existing callers keep their behaviour.

    Args:
        engine: ``GitEngine`` / ``GitConflictEngine`` of the project session.
        message: Commit message.
        stage_all: Stage every change before committing.
        allow_empty: Allow commits without content changes.
        no_verify: Commit with ``--no-verify`` (CISO waiver for this commit).
        user: User triggering the commit (recorded).
        profile: Profile the commit comes from, when known.
        source: ``api`` (REST) or ``socket`` (event transport).

    Returns:
        Dict[str, Any]: The engine result, with ``commit_log`` attached.

    Example:
        >>> record_commit(engine, "feat: async commit")["commit_log"]["status"]
        'success'
    """
    settings = getattr(engine, "settings", None)
    repo = _repo_root(engine)
    attempt = start_attempt(
        settings,
        message=message,
        stage_all=stage_all,
        user=user,
        profile=profile,
        source=source,
        repo=repo,
        branch=_current_branch(engine, repo),
        project=_project_name(settings, repo),
    )
    started = time.monotonic()
    try:
        result = engine.commit_changes(
            message=message,
            stage_all=stage_all,
            allow_empty=allow_empty,
            no_verify=no_verify,
        )
    except Exception as ex:
        logger.exception("Commit attempt %s raised", attempt.get("id"))
        finish_attempt(
            settings,
            attempt,
            success=False,
            error=str(ex),
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        raise

    if not isinstance(result, dict):
        # DEFENSIVE: an engine answering a bare value still gets recorded.
        result = {"success": True, "result": result}
    success = bool(result.get("success"))
    errors = [str(item) for item in (result.get("errors") or []) if item]
    entry = finish_attempt(
        settings,
        attempt,
        success=success,
        result=result,
        error="" if success else ("; ".join(errors) or "Commit failed"),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    result["commit_log"] = entry
    return result
