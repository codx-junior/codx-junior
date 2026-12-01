"""
Durable chat-turn records.

A chat **turn** is the unit that produces one assistant response
(``ChatEngine.chat_with_project``). The engine already persists the response
message incrementally (``ChatEventBridge``), but the *intent to run* lived only
in process memory: after an application restart (or a crash) the turn was gone
and its response message stayed forever at *"Processing request, please wait..."*
with no way for the client to stop it.

This module stores that intent on disk — one small JSON file per turn — and
guards it with an exclusive ``flock``:

* :meth:`ChatTurnStore.begin` records a turn before the AI call and holds the
  lock while it runs,
* :meth:`ChatTurnStore.complete` / ``fail`` / ``cancel`` remove the record and
  release the lock,
* :meth:`ChatTurnStore.list_active` is what the recovery worker
  (``turn_recovery.py``) scans after a restart: a record whose lock is free
  belongs to a dead process and is resumed,
* :func:`repair_incomplete_messages` turns orphaned ``done=False`` assistant
  messages into a terminal state, so clients stop rendering "processing".

The record is deliberately small: the conversation itself is already persisted
by ``ChatManager``. Only the identifiers needed to reload it survive here.

Storage layout::

    <codx_path>/chat_turns/<turn_id>.json
    <codx_path>/chat_turns/<turn_id>.lock
    <codx_path>/chat_turns/<turn_id>.cancel
"""

from __future__ import annotations

import fcntl
import json
import logging
import os
import socket
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from codx.junior.runtime import data_dir

logger = logging.getLogger(__name__)

# Directory below ``settings.codx_path`` (which is already ``<project>/.codx``).
TURN_DIRNAME = "chat_turns"

# Turn lifecycle.
STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

ACTIVE_STATUSES = frozenset({STATUS_QUEUED, STATUS_RUNNING})

# A restart may be caused by a real crash loop. The turn is retried a bounded
# number of times, then marked failed and the response message is repaired so
# the client never sees an endless "processing" state.
ENV_MAX_ATTEMPTS = "CODX_JUNIOR_CHAT_TURN_MAX_ATTEMPTS"
DEFAULT_MAX_ATTEMPTS = 3

# A turn that makes NO progress for this long is DEAD even when its lock is
# still held by a live process: a hung LLM request, a tool blocked on a socket
# read or a deadlocked thread never release the ``flock``, so the "owner died"
# heuristic cannot see it — the client just keeps rendering "processing".
# The recovery worker compares the turn heartbeat (updated on every streamed
# chunk and every tool event) against this window, stops the execution and
# restarts it.
#
# The window is generous on purpose: a single tool call (a full test suite, a
# build, a migration) can legitimately run for many minutes WITHOUT emitting an
# event, and declaring that turn dead would throw away real work. The heartbeat
# is refreshed on every streamed chunk and every tool event; 30 minutes of
# complete silence is a hang, not a slow tool.
ENV_STALE_SECONDS = "CODX_JUNIOR_CHAT_TURN_STALE_SECONDS"
DEFAULT_STALE_SECONDS = 1800.0

# Minimum seconds between heartbeat writes of the same turn (progress ticks are
# frequent: one per streamed chunk and per tool event).
ENV_HEARTBEAT_INTERVAL = "CODX_JUNIOR_CHAT_TURN_HEARTBEAT_INTERVAL"
DEFAULT_HEARTBEAT_INTERVAL = 10.0

# ADVISORY wall-clock report of a turn. It is a DIAGNOSTIC: nothing stops or
# restarts a turn because of it. A long task belongs to the user, who is the only
# one allowed to stop it; the agile/max effort tiers never end a task either.
# Kept overridable so an operator can make the snapshot flag long turns
# (``0``, the default, disables the flag entirely).
ENV_MAX_SECONDS = "CODX_JUNIOR_CHAT_TURN_MAX_SECONDS"
DEFAULT_MAX_SECONDS = 0.0

# Note appended to an interrupted response message. The message is hidden from
# the prompt history (it is not a real assistant answer), but keeping the note
# helps forensic inspection of the chat file.
INTERRUPTED_NOTE = (
    "\n\n*(This response was interrupted by an application restart. "
    "Restarting the turn automatically…)*"
)
# Recorded on the repaired message (and used by the engine when it repairs an
# orphaned placeholder). It is NOT an error: the API restarts the turn, so the
# client renders it with info/warning colours.
INTERRUPTED_ERROR = (
    "The turn was interrupted by an application restart and is restarted automatically"
)
FAILED_NOTE = (
    "\n\n*(This response was interrupted and could not be resumed. "
    "You can stop it or send a new message to continue.)*"
)


def _now() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _normalize_codx_path(codx_path: Any) -> str:
    """
    Return a stable absolute key for a project ``.codx`` path.

    The same project can be addressed through a query-string relative path and
    through settings; both must share one store instance (and therefore one set
    of lock file descriptors).
    """
    raw = str(codx_path or "").strip()
    return os.path.abspath(raw) if raw else ""


def _env_int(name: str, default: int) -> int:
    """Read a positive integer environment setting with a safe fallback."""
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    """Read a non-negative float environment setting with a safe fallback."""
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return default


def _parse_iso(stamp: Optional[str]) -> float:
    """
    Convert an ISO-8601 timestamp to epoch seconds (``0`` when unparsable).

    Args:
        stamp: Timestamp written by :func:`_now`.

    Returns:
        Epoch seconds, or 0 when the value is empty/invalid.
    """
    raw = str(stamp or "").strip()
    if not raw:
        return 0.0
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _hostname() -> str:
    """Return the hostname (best effort; used only for diagnostics)."""
    try:
        return socket.gethostname()
    except OSError:  # pragma: no cover - defensive
        return ""


def _atomic_write_json(path: str, payload: Dict[str, Any]) -> None:
    """
    Write *payload* as JSON atomically (temp file + ``os.replace``).

    Args:
        path: Destination file.
        payload: JSON-serialisable dict.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


class ChatTurnRecord(BaseModel):
    """Persisted intent to run one chat turn."""

    turn_id: str = Field(description="Unique turn identifier (also the file name).")
    chat_id: str = Field(description="Chat id of the turn (`Chat.id`).")
    codx_path: str = Field(description="Project `.codx` path that owns the chat.")
    owner_project_id: Optional[str] = Field(default=None, description="Project that owns the chat.")
    username: Optional[str] = Field(default=None, description="User that started the turn.")
    user: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Serialized CodxUser, used to rebuild the session after a restart.",
    )
    disable_knowledge: bool = Field(default=False, description="Turn option to replay.")
    append_references: bool = Field(default=True, description="Turn option to replay.")
    chat_mode: Optional[str] = Field(default=None, description="Turn mode override to replay.")
    system: Optional[str] = Field(default=None, description="Extra system prompt to replay.")
    cancellation_token_id: str = Field(
        default="",
        description=(
            "Token stamped in the response meta_data. It lets /api/chat/cancel "
            "find this turn from another process, where the in-memory token "
            "registry of the owning process is not reachable."
        ),
    )
    status: str = Field(default=STATUS_QUEUED, description="queued | running | completed | failed | cancelled")
    attempts: int = Field(default=0, description="How many times the turn was started.")
    max_attempts: int = Field(default=DEFAULT_MAX_ATTEMPTS, description="Retry bound for restarts.")
    created_at: str = Field(default_factory=_now)
    updated_at: str = Field(default_factory=_now)
    started_at: Optional[str] = Field(default=None)
    heartbeat_at: Optional[str] = Field(
        default=None,
        description="Last progress tick; the stall detector compares it to `now`.",
    )
    finished_at: Optional[str] = Field(default=None)
    error: Optional[str] = Field(default=None)
    pid: int = Field(default=0, description="Owning process id (diagnostics only).")
    host: str = Field(default_factory=_hostname, description="Owning host (diagnostics only).")
    meta_data: Dict[str, Any] = Field(default_factory=dict, description="Free-form diagnostics.")


class ChatTurnStore:
    """
    File-backed store of active chat turns for one project.

    One instance per project path is shared inside the process (see
    :func:`get_turn_store`): the lock file descriptors must belong to the same
    instance so :meth:`release` can unlock exactly what :meth:`claim` locked.
    """

    def __init__(self, codx_path: str) -> None:
        """
        Args:
            codx_path: Project ``.codx`` path.
        """
        self.codx_path = _normalize_codx_path(codx_path)
        # Turn records, locks, cancel markers and heartbeats are *runtime* state,
        # not source code: they belong to the generated data plane, which git
        # never tracks and which can be relocated outside the project with
        # CODX_JUNIOR_CODX_DATA_PATH.
        self.directory = data_dir(self.codx_path, TURN_DIRNAME)
        self._locks: Dict[str, int] = {}
        self._locks_lock = threading.Lock()
        # Stall detection: a turn without progress for `stale_seconds` is
        # considered dead even when its lock is still held.
        self.stale_seconds = _env_float(ENV_STALE_SECONDS, DEFAULT_STALE_SECONDS)
        self.heartbeat_interval = _env_float(
            ENV_HEARTBEAT_INTERVAL, DEFAULT_HEARTBEAT_INTERVAL
        )
        # Wall-clock budget of one turn (0 disables it).
        self.max_seconds = _env_float(ENV_MAX_SECONDS, DEFAULT_MAX_SECONDS)
        # turn_id -> monotonic timestamp of the last heartbeat write.
        self._heartbeat_ts: Dict[str, float] = {}

    # -- paths ------------------------------------------------------------

    def turn_path(self, turn_id: str) -> str:
        """Return the JSON path of *turn_id*."""
        return os.path.join(self.directory, f"{turn_id}.json")

    def lock_path(self, turn_id: str) -> str:
        """Return the lock-file path of *turn_id*."""
        return os.path.join(self.directory, f"{turn_id}.lock")

    def cancel_path(self, turn_id: str) -> str:
        """Return the cancellation-marker path of *turn_id*."""
        return os.path.join(self.directory, f"{turn_id}.cancel")

    # -- persistence ------------------------------------------------------

    def save(self, record: ChatTurnRecord) -> ChatTurnRecord:
        """
        Persist *record* atomically.

        Args:
            record: The record to write (``updated_at`` is refreshed).

        Returns:
            The same record.
        """
        record.updated_at = _now()
        _atomic_write_json(self.turn_path(record.turn_id), record.model_dump())
        return record

    def load(self, turn_id: str) -> Optional[ChatTurnRecord]:
        """Load *turn_id*, returning ``None`` when it does not exist."""
        path = self.turn_path(turn_id)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return ChatTurnRecord(**json.load(f))
        except (OSError, ValueError) as ex:
            logger.warning("ChatTurnStore: cannot read turn '%s': %s", turn_id, ex)
            return None

    def list_active(self) -> List[ChatTurnRecord]:
        """Return every queued/running record, oldest first."""
        if not os.path.isdir(self.directory):
            return []
        records: List[ChatTurnRecord] = []
        for name in os.listdir(self.directory):
            if not name.endswith(".json"):
                continue
            record = self.load(name[:-5])
            if record is not None and record.status in ACTIVE_STATUSES:
                records.append(record)
        records.sort(key=lambda item: item.created_at)
        return records

    def find_active(self, chat_id: str) -> List[ChatTurnRecord]:
        """Return the active turn(s) of *chat_id*."""
        return [record for record in self.list_active() if record.chat_id == chat_id]

    def find_by_cancellation_token(self, token_id: str) -> Optional[ChatTurnRecord]:
        """Return the active turn owning *token_id*, if any.

        The client only knows the cancellation token it received in the
        response metadata. When the turn runs in another process, the in-memory
        registry cannot resolve it; the durable record can.
        """
        wanted = str(token_id or "").strip()
        if not wanted:
            return None
        for record in self.list_active():
            if record.cancellation_token_id == wanted:
                return record
        return None

    # -- locking ----------------------------------------------------------

    def claim(self, record: ChatTurnRecord) -> bool:
        """
        Try to take exclusive ownership of *record*.

        The lock is an ``flock`` on ``<turn_id>.lock``: it is released by the
        OS when the process dies, which is exactly how the recovery worker
        distinguishes a live turn from an orphan.

        Args:
            record: The record to claim.

        Returns:
            True when this process now owns the turn.
        """
        with self._locks_lock:
            if record.turn_id in self._locks:
                return True
            os.makedirs(self.directory, exist_ok=True)
            try:
                fd = os.open(self.lock_path(record.turn_id), os.O_CREAT | os.O_RDWR, 0o644)
            except OSError as ex:
                logger.warning(
                    "ChatTurnStore: cannot open lock for turn '%s': %s",
                    record.turn_id,
                    ex,
                )
                return False
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                # Another live process (or a live turn of this process) owns it.
                os.close(fd)
                return False
            self._locks[record.turn_id] = fd
            return True

    def release(self, turn_id: str) -> None:
        """Release the process-local lock of *turn_id* (idempotent)."""
        with self._locks_lock:
            fd = self._locks.pop(turn_id, None)
        if fd is None:
            return
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:  # pragma: no cover - defensive
            pass
        try:
            os.close(fd)
        except OSError:  # pragma: no cover - defensive
            pass

    def requeue(self, record: ChatTurnRecord, error: Any = None) -> None:
        """
        Put an interrupted turn back in the queue for the next sweep.

        A resume that fails is NOT necessarily the end of the turn: while the
        attempt bound allows it the record must stay recoverable, otherwise a
        single transient failure (a provider hiccup, a lock still held by the
        dying process, a timeout) kills a turn the API promised to restart and
        the user is left with the "Restarting turn…" notice and no answer.

        Args:
            record: The record to re-queue (still locked by the caller).
            error: Diagnostic of the failed attempt.
        """
        record.status = STATUS_QUEUED
        record.error = None if error is None else str(error)[:500]
        record.finished_at = None
        record.heartbeat_at = _now()
        self.save(record)
        try:
            self.release(record.turn_id)
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning(
                "ChatTurnStore: cannot release the lock of re-queued turn '%s': %s",
                record.turn_id,
                ex,
            )
        logger.info(
            "ChatTurnStore: turn '%s' of chat '%s' re-queued for a restart "
            "(attempt %d/%d)",
            record.turn_id,
            record.chat_id,
            record.attempts,
            record.max_attempts,
        )

    def prune_orphan_locks(self, min_age_seconds: float = 600.0) -> int:
        """
        Delete the lock files of turns that no longer exist.

        Finalization removes the turn record and releases the ``flock``, but the
        zero-byte ``<turn_id>.lock`` file stays on disk. Nothing ever removes
        them, so the directory grows with every turn of the installation (the
        real instance had ~900 of them) and every scan of the folder pays for
        them.

        A lock is kept when its turn record exists, when this process owns it or
        when the file is recent (a turn may be finalizing right now in another
        process: deleting its lock would break the mutual exclusion).

        Args:
            min_age_seconds: Minimum age of a lock file to be considered orphan.

        Returns:
            How many lock files were removed.
        """
        if not os.path.isdir(self.directory):
            return 0
        with self._locks_lock:
            held = set(self._locks)
        cutoff = time.time() - max(0.0, float(min_age_seconds))
        removed = 0
        for name in os.listdir(self.directory):
            if not name.endswith(".lock"):
                continue
            turn_id = name[: -len(".lock")]
            if turn_id in held or os.path.exists(self.turn_path(turn_id)):
                continue
            path = os.path.join(self.directory, name)
            try:
                if os.path.getmtime(path) > cutoff:
                    continue
                os.unlink(path)
                removed += 1
            except OSError:
                continue
        if removed:
            logger.info(
                "ChatTurnStore: removed %d orphan lock file(s) from '%s'",
                removed,
                self.directory,
            )
        return removed

    def is_owned(self, turn_id: str) -> bool:
        """Return True when this store instance owns the turn lock."""
        with self._locks_lock:
            return turn_id in self._locks

    def live_turn_ids(self, *, include_stale: bool = False) -> List[str]:
        """
        Return the active turn ids that are genuinely being executed.

        A lock that can be taken (and immediately released) belongs to a dead
        process: that turn is an orphan and may be repaired/recovered. A lock
        that is held belongs to a live turn and must not be touched (e.g. a
        concurrent turn of the same chat) — EXCEPT when the turn stopped making
        progress: a hung AI request, a blocked tool or a deadlocked thread never
        release the ``flock``, so the lock alone would report a dead turn as
        "live for ever" and its response message could never be sealed nor
        stopped. That is why the heartbeat (:meth:`is_stale`) is part of the
        verdict.

        Args:
            include_stale: Also report stalled turns. Diagnostics ("does a
                process still own this turn?") need them; the callers that
                repair or stop a response must not see them.

        Returns:
            Turn ids that are alive: lock held somewhere and, by default, still
            making progress.
        """
        live: List[str] = []
        for record in self.list_active():
            if not self.is_owned(record.turn_id):
                if self.claim(record):
                    # Free lock: orphan. Release the probe immediately.
                    self.release(record.turn_id)
                    continue
            if not include_stale and self.is_stale(record):
                logger.warning(
                    "ChatTurnStore: turn '%s' of chat '%s' holds its lock but "
                    "made no progress for %ss (< %ss): it is dead, not live",
                    record.turn_id,
                    record.chat_id,
                    int(self.activity_age(record)),
                    int(self.stale_seconds),
                )
                continue
            live.append(record.turn_id)
        return live

    def chat_is_processing(
        self,
        chat_id: str,
        *,
        include_stale: bool = True,
    ) -> bool:
        """
        Return True when a turn of *chat_id* is owned by a live process.

        Unlike :meth:`is_owned`, this is **cross-process**: the background
        worker (orchestration tick) must not inject a supervisor round while
        the API process is running a user turn on the same chat. The flock probe
        sees a lock held by any process.

        ``include_stale`` defaults to True because the scheduler asks "is the
        chat busy?": a stalled turn is still being stopped and restarted by the
        recovery worker, and starting a second turn meanwhile would leave two
        responses on the same chat. Callers that ask "is a response really being
        produced?" (sealing, cancelling) use :meth:`live_response` instead.

        Args:
            chat_id: Chat to check.
            include_stale: Count a stalled-but-locked turn as busy.

        Returns:
            True when an active turn of *chat_id* is owned by a live process.
        """
        if not chat_id:
            return False
        if not include_stale:
            return self.live_response(chat_id) is not None
        for record in self.find_active(chat_id):
            if self.is_owned(record.turn_id):
                return True
            if self.claim(record):
                # Free lock: orphan/not running. Release the probe.
                self.release(record.turn_id)
                continue
            return True
        return False

    def live_response(self, chat_id: str) -> Optional[ChatTurnRecord]:
        """
        Return the turn CURRENTLY producing a response for *chat_id*.

        A chat must have at most ONE response in flight. This is the
        cross-process probe the chat engine uses before starting a turn: the
        ``flock`` tells a live owner from a dead one and the heartbeat tells a
        SLOW turn from a STALLED one.

        A STALLED turn is dead even when its lock is still held (hung AI request,
        blocked tool, deadlocked thread), so it is NOT returned: it is *sealed*
        (stopped and its message closed) and the chat is allowed to run a new
        turn instead of leaving the client stuck on "processing".

        Args:
            chat_id: Chat to inspect.

        Returns:
            The live record, or ``None`` when no response is being produced.
        """
        if not chat_id:
            return None
        for record in self.find_active(chat_id):
            if self.is_stale(record):
                continue
            if self.is_owned(record.turn_id):
                return record
            if self.claim(record):
                # Free lock: orphan/not running. Release the probe.
                self.release(record.turn_id)
                continue
            return record
        return None

    # -- progress / stall detection ---------------------------------------

    def touch(self, record: ChatTurnRecord, *, force: bool = False) -> bool:
        """
        Record PROGRESS on *record* (throttled heartbeat).

        Called on every streamed chunk and every tool event of a running turn.
        The heartbeat is what separates a *slow* turn from a *dead* one: a turn
        whose heartbeat does not advance for :attr:`stale_seconds` is stopped
        and restarted by the recovery worker.

        Args:
            record: The running turn record.
            force: Write even when the throttle interval did not elapse.

        Returns:
            True when the heartbeat was persisted.
        """
        if record is None:
            return False
        now = time.time()
        last = self._heartbeat_ts.get(record.turn_id, 0.0)
        if not force and (now - last) < self.heartbeat_interval:
            return False
        self._heartbeat_ts[record.turn_id] = now
        record.heartbeat_at = _now()
        try:
            self.save(record)
        except OSError as ex:  # pragma: no cover - defensive
            logger.warning(
                "ChatTurnStore: cannot persist heartbeat of turn '%s': %s",
                record.turn_id,
                ex,
            )
            return False
        return True

    def activity_age(self, record: ChatTurnRecord) -> float:
        """
        Seconds since the last observed progress of *record*.

        Args:
            record: The turn record.

        Returns:
            Age in seconds (0 when no timestamp can be read).
        """
        stamp = (
            record.heartbeat_at
            or record.updated_at
            or record.started_at
            or record.created_at
        )
        started = _parse_iso(stamp)
        if not started:
            return 0.0
        return max(0.0, time.time() - started)

    def turn_age(self, record: ChatTurnRecord) -> float:
        """
        Seconds since *record* was STARTED (0 when no timestamp can be read).

        Unlike :meth:`activity_age` this never resets on progress: it measures
        the work already spent, which is what the wall-clock budget bounds.

        Args:
            record: The turn record.

        Returns:
            Age in seconds.
        """
        started = _parse_iso(record.started_at or record.created_at)
        if not started:
            return 0.0
        return max(0.0, time.time() - started)

    def is_expired(
        self,
        record: ChatTurnRecord,
        max_seconds: Optional[float] = None,
    ) -> bool:
        """
        Return True when *record* outlived the ADVISORY wall-clock report.

        This is a diagnostic only: no caller of this module stops, restarts or
        cancels a turn because of it. A long task is legitimate and the user is
        the only one who may end it (agile and max never end a task either).
        The store exposes it so ``/api/chat/turn`` and the logs can show "this
        turn has been running for a while" without acting on it.

        Args:
            record: The turn record.
            max_seconds: Override of :attr:`max_seconds` (0 disables the flag).

        Returns:
            True when the turn passed the diagnostic threshold.
        """
        if record is None or record.status not in ACTIVE_STATUSES:
            return False
        limit = float(self.max_seconds if max_seconds is None else max_seconds)
        if limit <= 0:
            return False
        return self.turn_age(record) > limit

    def is_stale(
        self,
        record: ChatTurnRecord,
        stale_seconds: Optional[float] = None,
    ) -> bool:
        """
        Return True when *record* is active but stopped making progress.

        Args:
            record: The turn record.
            stale_seconds: Override of :attr:`stale_seconds` (0 disables).

        Returns:
            True when the turn must be considered dead.
        """
        if record is None or record.status not in ACTIVE_STATUSES:
            return False
        limit = float(
            self.stale_seconds if stale_seconds is None else stale_seconds
        )
        if limit <= 0:
            return False
        return self.activity_age(record) > limit

    def describe(
        self,
        record: ChatTurnRecord,
        alive: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Build the client-facing state of *record*.

        Args:
            record: The turn record.
            alive: Cross-process lock probe result (``None`` = not probed).

        Returns:
            JSON-serialisable description used by the API and the socket event.
        """
        age = self.activity_age(record)
        return {
            "turn_id": record.turn_id,
            "chat_id": record.chat_id,
            "status": record.status,
            "attempts": record.attempts,
            "max_attempts": record.max_attempts,
            "started_at": record.started_at,
            "updated_at": record.updated_at,
            "heartbeat_at": record.heartbeat_at,
            "heartbeat_age": round(age, 1),
            "stale_seconds": round(float(self.stale_seconds), 1),
            "stalled": self.is_stale(record),
            "alive": alive,
            "expired": self.is_expired(record),
            "turn_age": round(self.turn_age(record), 1),
            "max_seconds": round(float(self.max_seconds), 1),
            "error": record.error,
            "pid": record.pid,
            "host": record.host,
        }

    # -- lifecycle --------------------------------------------------------

    def begin(
        self,
        chat: Any,
        *,
        user: Any = None,
        max_attempts: Optional[int] = None,
    ) -> Optional[ChatTurnRecord]:
        """
        Persist the intent to run *chat* and take ownership of the turn.

        Args:
            chat: The ``Chat`` about to be processed (must have an ``id``).
            user: User that started the turn (serialized for recovery).
            max_attempts: Override the retry bound.

        Returns:
            The new record, or ``None`` when the chat has no id / locking failed
            (the turn then runs exactly as before, without durability).
        """
        chat_id = str(getattr(chat, "id", "") or "")
        if not chat_id:
            logger.warning(
                "ChatTurnStore: chat has no id, the turn cannot be persisted "
                "for recovery"
            )
            return None

        # Any older orphan turn for this chat is superseded by this new one.
        for stale in self.find_active(chat_id=chat_id):
            if self.is_owned(stale.turn_id):
                logger.warning(
                    "ChatTurnStore: chat '%s' already has a live turn '%s'",
                    chat_id,
                    stale.turn_id,
                )
                continue
            if self.claim(stale):
                self.finalize(stale, STATUS_CANCELLED, error="Superseded by a newer turn")

        user_payload = None
        if hasattr(user, "model_dump"):
            try:
                user_payload = dict(user.model_dump())
                # Never persist credentials in a project file: recovery
                # resolves the user from global settings by username.
                user_payload.pop("api_key", None)
                user_payload.pop("token", None)
            except Exception:  # pragma: no cover - defensive
                user_payload = None

        record = ChatTurnRecord(
            turn_id=str(uuid.uuid4()),
            chat_id=chat_id,
            codx_path=self.codx_path,
            owner_project_id=getattr(chat, "owner_project_id", None),
            username=getattr(user, "username", None),
            user=user_payload,
            status=STATUS_QUEUED,
            max_attempts=max_attempts or _env_int(ENV_MAX_ATTEMPTS, DEFAULT_MAX_ATTEMPTS),
            pid=os.getpid(),
            host=_hostname(),
        )
        if not self.claim(record):
            logger.warning(
                "ChatTurnStore: could not lock new turn '%s'; running without "
                "durable recovery",
                record.turn_id,
            )
            return None
        try:
            self.save(record)
        except OSError as ex:
            logger.warning(
                "ChatTurnStore: cannot persist turn '%s': %s",
                record.turn_id,
                ex,
            )
            self.release(record.turn_id)
            return None
        logger.info(
            "ChatTurnStore: turn '%s' began for chat '%s' (attempt %d/%d)",
            record.turn_id,
            chat_id,
            record.attempts,
            record.max_attempts,
        )
        self._publish()
        return record

    def mark_running(
        self,
        record: ChatTurnRecord,
        *,
        attempts: Optional[int] = None,
    ) -> ChatTurnRecord:
        """
        Mark *record* running (used by the engine and by recovery).

        Args:
            record: The record to update.
            attempts: Optional attempt override (recovery increments it).

        Returns:
            The persisted record.
        """
        record.status = STATUS_RUNNING
        if attempts is not None:
            record.attempts = int(attempts)
        record.started_at = record.started_at or _now()
        record.heartbeat_at = _now()
        record.pid = os.getpid()
        record.host = _hostname()
        record.error = None
        try:
            self.save(record)
        except OSError as ex:  # pragma: no cover - defensive
            logger.warning(
                "ChatTurnStore: cannot persist running turn '%s': %s",
                record.turn_id,
                ex,
            )
        return record

    def _publish(self) -> None:
        """
        Push the live turn state of this project to connected clients.

        Best effort: the state of a chat turn is also served by the REST API,
        so a broadcast failure must never break the turn itself.
        """
        try:
            from .turn_watch import publish_turn_states

            publish_turn_states(self.codx_path)
        except Exception as ex:  # pragma: no cover - defensive
            logger.debug(
                "ChatTurnStore: could not publish turn states of '%s': %s",
                self.codx_path,
                ex,
            )

    def complete(self, record: ChatTurnRecord) -> None:
        """Finish *record* successfully and release its lock."""
        self.finalize(record, STATUS_COMPLETED)

    def fail(self, record: ChatTurnRecord, error: Any) -> None:
        """Finish *record* as failed and release its lock."""
        self.finalize(record, STATUS_FAILED, error=str(error or "unknown error"))

    def cancel(self, record: ChatTurnRecord, reason: str = "cancelled") -> None:
        """Finish *record* as cancelled and release its lock."""
        self.finalize(record, STATUS_CANCELLED, error=reason)

    def finalize(
        self,
        record: ChatTurnRecord,
        status: str,
        *,
        error: Optional[str] = None,
    ) -> None:
        """
        Persist the terminal status of *record*, remove its files and unlock it.

        Args:
            record: The record to finish.
            status: Terminal status.
            error: Optional reason.
        """
        record.status = status
        record.error = error
        record.finished_at = _now()
        record.updated_at = record.finished_at
        try:
            _atomic_write_json(self.turn_path(record.turn_id), record.model_dump())
        except OSError as ex:  # pragma: no cover - defensive
            logger.warning(
                "ChatTurnStore: cannot persist terminal turn '%s': %s",
                record.turn_id,
                ex,
            )
        self._heartbeat_ts.pop(record.turn_id, None)
        self.release(record.turn_id)
        # A terminal record has no recovery value: remove it (and its marker)
        # so a growing directory never looks like pending work.
        for path in (self.turn_path(record.turn_id), self.cancel_path(record.turn_id)):
            try:
                if os.path.isfile(path):
                    os.remove(path)
            except OSError:  # pragma: no cover - defensive
                pass
        logger.info(
            "ChatTurnStore: turn '%s' finished as '%s' for chat '%s'",
            record.turn_id,
            status,
            record.chat_id,
        )
        # The client must stop showing "processing" without polling.
        self._publish()

    # -- cancellation -----------------------------------------------------

    def request_cancel(self, turn_id: str) -> None:
        """
        Leave a durable cancellation marker for *turn_id*.

        Used when the in-memory owner is in another process: the marker makes
        sure a recovery does not restart a turn the user stopped, even if the
        owner dies before observing the cancellation token.
        """
        try:
            os.makedirs(self.directory, exist_ok=True)
            with open(self.cancel_path(turn_id), "w", encoding="utf-8") as f:
                f.write(_now())
        except OSError as ex:  # pragma: no cover - defensive
            logger.warning(
                "ChatTurnStore: cannot write cancel marker for '%s': %s",
                turn_id,
                ex,
            )

    def cancel_requested(self, turn_id: str) -> bool:
        """Return True when a durable cancellation marker exists."""
        return os.path.isfile(self.cancel_path(turn_id))

    def clear_cancel(self, turn_id: str) -> None:
        """Remove the cancellation marker of *turn_id* (idempotent)."""
        try:
            if os.path.isfile(self.cancel_path(turn_id)):
                os.remove(self.cancel_path(turn_id))
        except OSError:  # pragma: no cover - defensive
            pass

    def cancel_chat(self, chat_id: str, reason: str = "Stopped by user") -> int:
        """
        Stop every active turn of *chat_id*, including orphaned ones.

        A turn whose lock is free is finalized immediately (and its response
        message repaired by the caller). A live turn receives a durable cancel
        marker so it is never resumed, while the caller is expected to also
        cancel the in-flight ``CancellationToken``.

        Args:
            chat_id: Chat whose turns to stop.
            reason: Reason recorded on the terminal state.

        Returns:
            Number of turns that were found and marked.
        """
        stopped = 0
        for record in self.find_active(chat_id=chat_id):
            self.request_cancel(record.turn_id)
            if self.is_owned(record.turn_id):
                # The in-flight turn will observe the cancellation token and
                # finalize itself; releasing its lock here would let a recovery
                # worker start a second runner for the same turn.
                stopped += 1
                continue
            if self.claim(record):
                self.finalize(record, STATUS_CANCELLED, error=reason)
            stopped += 1
        return stopped


# ---------------------------------------------------------------------------
# Process-wide store registry
# ---------------------------------------------------------------------------
_STORES: Dict[str, ChatTurnStore] = {}
_STORES_LOCK = threading.Lock()


def get_turn_store(codx_path: str) -> ChatTurnStore:
    """
    Return the shared :class:`ChatTurnStore` for *codx_path*.

    A single instance per path is required so a lock taken by the engine can be
    released by the recovery worker (and vice versa) inside the same process.

    Args:
        codx_path: Project ``.codx`` path.

    Returns:
        The process-wide store for the project.
    """
    key = _normalize_codx_path(codx_path)
    with _STORES_LOCK:
        store = _STORES.get(key)
        if store is None:
            store = ChatTurnStore(key)
            _STORES[key] = store
        return store


class TurnCancellationWatcher:
    """
    Poll the durable cancel marker of a running turn and cancel its local token.

    A stop request may arrive in a *different* process than the one running the
    turn (e.g. the turn was resumed by the background worker and the user
    presses stop in the API process). The ``CancellationToken`` registry is
    process-local, so the owning process needs to observe the file marker and
    cancel its own token.

    Args:
        store: Store that owns the turn.
        turn_id: Turn to watch.
        token: The local cancellation token (``chat.cancellation.CancellationToken``
            or any object with ``cancel()``).
        interval_seconds: Poll interval.
    """

    def __init__(
        self,
        store: ChatTurnStore,
        turn_id: str,
        token: Any,
        interval_seconds: float = 1.0,
    ) -> None:
        self.store = store
        self.turn_id = turn_id
        self.token = token
        self.interval_seconds = max(0.2, float(interval_seconds or 1.0))
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> "TurnCancellationWatcher":
        """Start the watcher thread (idempotent)."""
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name=f"turn-cancel-{self.turn_id[:8]}",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop the watcher thread."""
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_seconds):
            try:
                if self.store.cancel_requested(self.turn_id):
                    logger.info(
                        "ChatTurnStore: durable cancel requested for turn '%s'; "
                        "cancelling the local token",
                        self.turn_id,
                    )
                    self.token.cancel()
                    return
            except Exception:  # pragma: no cover - defensive
                logger.exception(
                    "ChatTurnStore: error watching cancellation of turn '%s'",
                    self.turn_id,
                )
                return


def repair_incomplete_messages(
    chat: Any,
    chat_manager: Any,
    *,
    note: str = INTERRUPTED_NOTE,
    error: Optional[str] = None,
    hide: bool = True,
    skip_turn_ids: Optional[Any] = None,
    superseded_turn_ids: Optional[Any] = None,
) -> int:
    """
    Turn orphaned ``done=False`` assistant messages into a terminal state.

    These messages are the *"Processing request, please wait..."* placeholders
    persisted before the AI call. After a restart they would otherwise keep the
    client forever in the processing state and, worse, be rendered into the next
    prompt as a completed assistant answer.

    Args:
        chat: The chat to repair.
        chat_manager: Manager used to persist the repaired messages.
        note: Text appended to the interrupted message.
        error: Error recorded on the message (defaults to *note*).
        hide: Hide the message from the prompt/UI history (recommended).
        skip_turn_ids: Turn ids of LIVE turns; their in-flight messages must not
            be touched (e.g. a concurrent turn of the same chat).
        superseded_turn_ids: Turn ids being SEALED — a stalled turn that is
            stopped to let a new turn run. Their messages are repaired even when
            their lock is still held: a stalled turn can never produce an answer,
            so leaving it open would keep a second "processing" message for the
            same request.

    Returns:
        Number of messages repaired.
    """
    if chat is None:
        return 0

    skip = set(skip_turn_ids or ())
    superseded = set(superseded_turn_ids or ())
    repaired = 0
    repaired_messages = []
    for message in list(getattr(chat, "messages", []) or []):
        if getattr(message, "role", "") != "assistant":
            continue
        if getattr(message, "done", True) is not False:
            continue
        message_turn_id = str(
            (getattr(message, "meta_data", None) or {}).get("turn_id") or ""
        )
        if (
            message_turn_id
            and message_turn_id in skip
            and message_turn_id not in superseded
        ):
            continue

        content = str(getattr(message, "content", "") or "")
        if note and note.strip() not in content:
            content = (content.rstrip() + note) if content.strip() else note.strip()
        elif not note and "processing request" in content.lower():
            # Replace the placeholder with a terminal note: the client may not
            # filter ``hide`` locally, and "processing" must never survive.
            content = f"*({error or 'The turn was interrupted'})*"
        message.content = content
        message.done = True
        message.error = message.error or error or "The turn was interrupted"
        message.meta_data = {
            **(getattr(message, "meta_data", None) or {}),
            "interrupted": True,
            "interrupted_at": _now(),
        }
        _mark_interrupted_events(message, error=error)
        message.hide = bool(hide)
        repaired_messages.append(message)
        repaired += 1

    if repaired_messages:
        # ONE save for every repaired response: a chat interrupted several times
        # carries one placeholder per attempt, and saving per message rewrote
        # the whole conversation once per placeholder.
        try:
            apply = getattr(chat_manager, "apply_messages", None)
            if callable(apply):
                apply(chat=chat, messages=repaired_messages)
            else:  # pragma: no cover - defensive fallback
                update = getattr(chat_manager, "update_message", None)
                if callable(update):
                    for message in repaired_messages:
                        update(chat=chat, message=message)
                else:
                    chat_manager.save_chat(chat=chat)
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning(
                "ChatTurnStore: could not persist %d repaired message(s) of "
                "chat '%s': %s",
                len(repaired_messages),
                getattr(chat, "id", ""),
                ex,
            )
    if repaired:
        logger.info(
            "ChatTurnStore: repaired %d interrupted response message(s) of "
            "chat '%s'",
            repaired,
            getattr(chat, "id", ""),
        )
    return repaired


def _mark_interrupted_events(message: Any, *, error: Optional[str] = None) -> None:
    """
    Close the events that were still IN FLIGHT when the process died.

    ``meta_data["interrupted"]`` only says *that* the turn was cut. A reader of
    the timeline also needs to know *what* was running and *when* it stopped:
    this helper stamps a terminal state on every open tool call, run and phase,
    then appends an ``interrupted`` phase event carrying the reason. Without it a
    killed turn shows a tool "running" for ever — indistinguishable from a slow
    one — which is exactly the confusion the timeline exists to remove.

    Args:
        message: The response message being repaired.
        error: Reason recorded by the recovery worker.
    """
    try:
        from codx.junior.db import PhaseEvent
    except Exception:  # pragma: no cover - defensive
        return

    stamp = _now()
    reason = error or "The turn was interrupted"
    try:
        for tool_event in list(getattr(message, "tool_events", None) or []):
            if getattr(tool_event, "status", "") == "running":
                tool_event.status = "error"
                tool_event.error = tool_event.error or f"Interrupted: {reason}"
                tool_event.finished_at = tool_event.finished_at or stamp
        for lifecycle in list(getattr(message, "lifecycle_events", None) or []):
            if getattr(lifecycle, "status", "") == "running":
                lifecycle.status = "error"
                lifecycle.error = lifecycle.error or reason
                lifecycle.finished_at = lifecycle.finished_at or stamp
        phases = list(getattr(message, "phase_events", None) or [])
        for phase in phases:
            if getattr(phase, "status", "") == "running":
                phase.status = "error"
                phase.finished_at = phase.finished_at or stamp
                phase.detail = f"{phase.detail or phase.kind} · interrupted"
        phases.append(
            PhaseEvent(
                kind="interrupted",
                status="error",
                label="Application stopped",
                detail=reason,
                started_at=stamp,
                finished_at=stamp,
                meta={"reason": reason},
            )
        )
        message.phase_events = phases
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning(
            "ChatTurnStore: could not mark interrupted events of message '%s': %s",
            getattr(message, "doc_id", ""),
            ex,
        )

