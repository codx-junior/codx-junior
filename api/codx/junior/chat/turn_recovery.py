"""
Recovery of chat turns interrupted by an application restart.

``ChatEngine.chat_with_project`` persists a durable
:class:`~codx.junior.chat.turn_store.ChatTurnRecord` before starting a turn and
holds an exclusive ``flock`` for its whole duration. When the process dies, the
OS releases the lock but the record stays on disk — the recovery worker uses
that fact to distinguish an orphaned turn from a live one.

One sweep:

1. discover the projects (same discovery used by the background services),
2. list the active turn records of each project,
3. skip records still owned by a live process,
4. repair their orphaned "Processing..." response message,
5. resume the turn through the normal ``ChatEngine`` pipeline (profiles, tools,
   knowledge, streaming, cost — nothing special),
6. bound the retries (``CODX_JUNIOR_CHAT_TURN_MAX_ATTEMPTS``) and mark the turn
   failed when the bound is reached, so the client never stays in "processing",
7. restart a turn that STOPS making progress (stall) — a hung execution, never a
   slow one. There is deliberately no wall-clock stop: a turn that keeps making
   progress is doing the work the user asked for, and only the user can end it.

The worker is idempotent and safe to run in both the API and the background
process: the per-turn ``flock`` guarantees only one process resumes a turn.
It can be disabled with ``CODX_JUNIOR_CHAT_TURN_RECOVERY=0``.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Set

from .turn_errors import explain_terminal_error, is_terminal_error
from .turn_store import (
    ACTIVE_STATUSES,
    FAILED_NOTE,
    INTERRUPTED_ERROR,
    ChatTurnRecord,
    ChatTurnStore,
    get_turn_store,
    repair_incomplete_messages,
)
from .turn_watch import publish_turn_states

logger = logging.getLogger(__name__)

# Environment switches.
ENV_ENABLED = "CODX_JUNIOR_CHAT_TURN_RECOVERY"
ENV_INTERVAL = "CODX_JUNIOR_CHAT_TURN_RECOVERY_INTERVAL"

DEFAULT_INTERVAL_SECONDS = 20.0
MAX_INTERVAL_SECONDS = 300.0
DEFAULT_WORKERS = 2
# How often a process that lost the election retries to take the sweep over.
# An app restart must always end up with a sweeper (see RecoveryElection).
ENV_ELECTION_RETRY = "CODX_JUNIOR_CHAT_TURN_ELECTION_RETRY"
DEFAULT_ELECTION_RETRY = 5.0
INSTANCE_NAME = "chat-turn-recovery"


def _env_bool(name: str, default: bool) -> bool:
    """Read a boolean environment switch."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return str(raw).strip().lower() not in {"0", "false", "no", "off", ""}


def _env_float(name: str, default: float) -> float:
    """Read a float environment setting with a safe fallback."""
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def recovery_enabled() -> bool:
    """Return True when chat-turn recovery is enabled."""
    return _env_bool(ENV_ENABLED, True)


class ChatTurnRecovery:
    """
    Background sweeper that resumes orphaned chat turns.

    Args:
        interval_seconds: Seconds between sweeps.
        max_workers: Concurrent resumed turns.
        stop_event: Optional shared stop event (``threading.Event`` or
            ``asyncio.Event``).
    """

    def __init__(
        self,
        interval_seconds: Optional[float] = None,
        max_workers: Optional[int] = None,
        stop_event: Any = None,
    ) -> None:
        self.interval_seconds = max(
            2.0,
            min(
                float(
                    interval_seconds
                    if interval_seconds is not None
                    else _env_float(ENV_INTERVAL, DEFAULT_INTERVAL_SECONDS)
                ),
                MAX_INTERVAL_SECONDS,
            ),
        )
        self.max_workers = max(1, min(int(max_workers or DEFAULT_WORKERS), 8))
        self.stop_event = stop_event
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._pool: Optional[ThreadPoolExecutor] = None
        self._inflight: Set[str] = set()
        self._inflight_lock = threading.Lock()
        self._cycles = 0
        self._recovered = 0
        self._failed = 0
        # Projects whose orphan lock files were already pruned by this process
        # (the cleanup is needed once per process, not on every sweep).
        self._pruned: Set[str] = set()
        # Cross-process single-instance lock (uvicorn starts one recovery
        # worker per process otherwise).
        self._instance_lock: Optional[Any] = None

    # -- lifecycle --------------------------------------------------------

    def start(self) -> "ChatTurnRecovery":
        """Start the worker thread (idempotent)."""
        if self._thread is not None and self._thread.is_alive():
            return self
        self._stop.clear()
        self._pool = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="ChatTurnRecovery",
        )
        self._thread = threading.Thread(
            target=self._loop,
            name="ChatTurnRecovery",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "Chat turn recovery started (interval=%.1fs, workers=%d)",
            self.interval_seconds,
            self.max_workers,
        )
        return self

    def stop(self) -> None:
        """Stop the worker and its pool."""
        self._stop.set()
        pool = self._pool
        self._pool = None
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        from codx.junior.utils.single_instance import release_single_instance

        release_single_instance(self._instance_lock)
        self._instance_lock = None
        logger.info("Chat turn recovery stopped")

    @property
    def running(self) -> bool:
        """Return True while the loop thread is alive."""
        return bool(self._thread is not None and self._thread.is_alive())

    def _should_stop(self) -> bool:
        """Return True when the shared stop event is set."""
        if self._stop.is_set():
            return True
        try:
            return bool(self.stop_event is not None and self.stop_event.is_set())
        except Exception:  # pragma: no cover - defensive
            return False

    def _loop(self) -> None:
        """Run one sweep per interval until stopped."""
        while not self._should_stop():
            try:
                self.recover_once()
            except Exception as ex:  # pragma: no cover - never kill the worker
                logger.exception("Chat turn recovery cycle failed: %s", ex)
            self._cycles += 1
            deadline = time.time() + self.interval_seconds
            while time.time() < deadline:
                if self._should_stop():
                    return
                time.sleep(min(0.5, max(0.05, deadline - time.time())))

    # -- discovery --------------------------------------------------------

    def _projects(self) -> List[Any]:
        """Return all known project settings (empty list on failure)."""
        try:
            from codx.junior.project.project_discover import find_all_projects

            return list(find_all_projects().values())
        except Exception as ex:  # pragma: no cover - defensive
            logger.exception(
                "Chat turn recovery could not discover projects: %s", ex
            )
            return []

    # -- sweep ------------------------------------------------------------

    def recover_once(self) -> Dict[str, Any]:
        """
        Scan every project and resume its orphaned turns.

        Returns:
            Small diagnostic payload (useful in tests/logs).
        """
        if not recovery_enabled():
            return {"enabled": False, "recovered": [], "failed": []}

        recovered: List[str] = []
        failed: List[str] = []
        for settings in self._projects():
            codx_path = str(getattr(settings, "codx_path", "") or "")
            if not codx_path:
                continue
            try:
                store = get_turn_store(codx_path)
                if codx_path not in self._pruned:
                    self._pruned.add(codx_path)
                    try:
                        store.prune_orphan_locks()
                    except Exception as ex:  # pragma: no cover - cosmetic cleanup
                        logger.warning(
                            "Chat turn recovery: could not prune orphan locks "
                            "in '%s': %s",
                            codx_path,
                            ex,
                        )
                for record in store.list_active():
                    outcome = self._recover_record(settings, store, record)
                    if outcome == "recovered":
                        recovered.append(record.turn_id)
                    elif outcome == "failed":
                        failed.append(record.turn_id)
                # Push the live state (running / stalled / gone) to the clients:
                # a message that died must not stay "processing" without the
                # browser polling for it.
                publish_turn_states(codx_path)
            except Exception as ex:  # pragma: no cover - defensive
                logger.exception(
                    "Chat turn recovery failed for project '%s': %s",
                    codx_path,
                    ex,
                )
        if recovered or failed:
            logger.info(
                "Chat turn recovery: recovered=%d failed=%d cycles=%d",
                len(recovered),
                len(failed),
                self._cycles,
            )
        return {
            "enabled": True,
            "recovered": recovered,
            "failed": failed,
            "cycles": self._cycles,
        }

    def _recover_record(
        self,
        settings: Any,
        store: ChatTurnStore,
        record: ChatTurnRecord,
    ) -> Optional[str]:
        """
        Recover one record when possible.

        Args:
            settings: Project settings.
            store: Store that owns the record.
            record: Record to recover.

        Returns:
            ``"recovered"``, ``"failed"``, or ``None`` when skipped.
        """
        if record.turn_id in self._inflight:
            return None
        if store.cancel_requested(record.turn_id):
            if store.claim(record):
                store.finalize(record, "cancelled", error="Stopped by user")
                self._audit(record, "turn_cancelled", reason="Stopped by user")
            return None

        # NOTE: there is deliberately NO wall-clock stop here. A turn that keeps
        # making progress is doing work the user asked for; only the user (or a
        # crashed process, detected by the free ``flock``) can end it. The
        # agile/max effort tiers are advisory for time as well: they stamp the
        # response metadata and warn the user, they never cancel the task.
        # ``store.is_expired`` is a diagnostic only — log it and move on.
        if store.is_expired(record):
            logger.warning(
                "Chat turn recovery: turn '%s' of chat '%s' has been running "
                "for %ss (advisory threshold %ss) — NOT stopping it; a long "
                "task is legitimate",
                record.turn_id,
                record.chat_id,
                int(store.turn_age(record)),
                int(store.max_seconds),
            )

        # A turn that stopped making progress is DEAD even when its flock is
        # still held: a hung AI request, a tool blocked on a socket read or a
        # deadlocked thread never release the lock, so `is_owned` cannot see it
        # and the client keeps rendering "processing" forever. Stop it and
        # restart the work.
        if store.is_stale(record):
            return self._restart_stalled(settings, store, record)

        if store.is_owned(record.turn_id):
            # A live turn of THIS process owns it and is still working.
            return None

        # A record that carries a NON-RETRYABLE failure (a 401, a model that does
        # not exist) must not be resumed again: the provider would answer exactly
        # the same. Fail it on the spot with a message the user can act on,
        # instead of burning the remaining attempts.
        if record.error and is_terminal_error(record.error):
            if not store.claim(record):
                return None
            self._repair_chat(settings, record, note=FAILED_NOTE)
            store.fail(record, record.error)
            self._audit(
                record,
                "turn_failed",
                attempts=record.attempts,
                max_attempts=record.max_attempts,
                error=str(record.error)[:500],
                retryable=False,
            )
            self._notify(
                record,
                f"codx-junior could not finish the task in chat "
                f"'{record.chat_id}': {explain_terminal_error(record.error)}",
                level="error",
            )
            return "failed"

        if record.attempts >= record.max_attempts:
            if not store.claim(record):
                # A live process still owns it; it will finish on its own.
                return None
            self._repair_chat(settings, record, note=FAILED_NOTE)
            store.fail(
                record,
                f"Gave up after {record.attempts} interrupted attempt(s)",
            )
            self._audit(
                record,
                "turn_failed",
                attempts=record.attempts,
                max_attempts=record.max_attempts,
                error="Gave up after repeated interruptions",
            )
            self._notify(
                record,
                f"codx-junior could not finish the task in chat '{record.chat_id}': "
                f"the turn was interrupted {record.attempts} time(s). "
                "Send the message again to retry.",
                level="warning",
            )
            return "failed"

        if not store.claim(record):
            # A live process owns it (racing sweep).
            return None

        record.attempts += 1
        store.mark_running(record)
        self._repair_chat(settings, record, note=None)
        # Tell the user the turn is being restarted. It is the API doing what the
        # user asked for (finish the turn), so it is informational/warning —
        # never an error.
        self._notify(
            record,
            f"Restarting turn… the previous response in chat '{record.chat_id}' "
            f"was interrupted by an application restart "
            f"(attempt {record.attempts}/{record.max_attempts}).",
            level="warning",
        )
        # Register the restart of the interrupted turn in the harness audit
        # journal: an interruption must never be silent work.
        self._audit(
            record,
            "turn_resumed",
            attempt=record.attempts,
            max_attempts=record.max_attempts,
            chat_mode=record.chat_mode,
        )

        with self._inflight_lock:
            self._inflight.add(record.turn_id)
        pool = self._pool
        if pool is None:
            self._run_in_thread(settings, store, record)
        else:
            try:
                pool.submit(self._run_in_thread, settings, store, record)
            except RuntimeError:  # pool shutting down
                self._run_in_thread(settings, store, record)
        return "recovered"

    def _restart_stalled(
        self,
        settings: Any,
        store: ChatTurnStore,
        record: ChatTurnRecord,
    ) -> Optional[str]:
        """
        Stop a turn that stopped making progress and restart its execution.

        The ``flock`` cannot tell "working" from "hung", so the verdict is
        taken on the heartbeat: no progress for ``stale_seconds``. The dead turn
        is stopped (durable cancel marker + repaired response message), recorded
        as failed and — while the attempt bound allows it — the SAME request is
        run again immediately, so the user gets an answer instead of a message
        frozen on "processing".

        Args:
            settings: Project settings.
            store: Store that owns the record.
            record: The stalled record.

        Returns:
            ``"recovered"`` (restarted), ``"failed"`` (bound reached) or None.
        """
        age = int(store.activity_age(record))
        limit = int(store.stale_seconds)
        reason = f"no progress for {age}s (stall limit {limit}s)"
        logger.warning(
            "Chat turn recovery: turn '%s' of chat '%s' is STALLED (%s) — "
            "stopping it and restarting the turn",
            record.turn_id,
            record.chat_id,
            reason,
        )
        # Ask the owner (possibly another process) to unwind through its
        # cancellation path; the durable marker also stops a later sweep from
        # resuming this turn id again.
        store.request_cancel(record.turn_id)
        self._audit(
            record,
            "turn_stalled",
            reason=reason,
            heartbeat_age=age,
            stale_seconds=limit,
            attempts=record.attempts,
            max_attempts=record.max_attempts,
        )
        self._repair_chat(settings, record, note=FAILED_NOTE)
        store.fail(record, f"The turn stalled: {reason}")

        if record.attempts >= record.max_attempts:
            self._failed += 1
            self._notify(
                record,
                f"codx-junior stopped a stalled turn in chat '{record.chat_id}' "
                f"({reason}) and could not restart it any more "
                f"({record.attempts}/{record.max_attempts} attempts). "
                "Re-run the message to try again.",
                level="warning",
            )
            return "failed"

        # Restart as a FRESH turn: the engine creates a new durable record (a
        # new turn id) while this one keeps its own files, so a late
        # finalization of the hung runner cannot delete the restarted work.
        record.meta_data = {
            **(record.meta_data or {}),
            "fresh": True,
            "stalled_at": record.updated_at,
            "stalled_reason": reason,
        }
        record.attempts += 1
        with self._inflight_lock:
            self._inflight.add(record.turn_id)
        pool = self._pool
        if pool is None:
            self._run_in_thread(settings, store, record)
        else:
            try:
                pool.submit(self._run_in_thread, settings, store, record)
            except RuntimeError:  # pool shutting down
                self._run_in_thread(settings, store, record)
        self._notify(
            record,
            f"Restarting turn… codx-junior detected a stalled turn in "
            f"chat '{record.chat_id}' ({reason}) and restarted it "
            f"(attempt {record.attempts}/{record.max_attempts}).",
            level="warning",
        )
        return "recovered"

    def _audit(self, record: ChatTurnRecord, event_type: str, **data: Any) -> None:
        """
        Register a recovery transition in the harness audit journal (best effort).

        Recovery is part of the harness lifecycle: an interrupted turn that is
        resumed (or given up) must leave a trace next to the run/step events.
        """
        try:
            from codx.junior.harness.audit import record_audit

            record_audit(
                record.codx_path,
                event_type,
                chat_id=record.chat_id,
                turn_id=record.turn_id,
                **data,
            )
        except Exception as ex:  # pragma: no cover - audit must never break recovery
            logger.warning("Chat turn recovery: could not audit '%s': %s", event_type, ex)

    def _notify(
        self,
        record: ChatTurnRecord,
        text: str,
        *,
        level: str = "info",
    ) -> None:
        """
        Notify the user about a recovery outcome (best effort).

        Args:
            record: Turn the notice is about.
            text: Message shown to the user.
            level: Toast severity (``info`` | ``warning`` | ``error``). A turn
                that is RESUMED is informational — never an error.
        """
        try:
            from codx.junior.events.event_manager import EventManager

            EventManager(codx_path=record.codx_path).send_notification(
                type="notification",
                title="codx-junior",
                text=text,
                # `type` routes the event as a notification, `level` is the
                # severity the client paints (info = blue, warning = amber).
                level=level,
                chat={"id": record.chat_id},
            )
        except Exception as ex:  # pragma: no cover - notifications are best effort
            logger.warning("Chat turn recovery: could not notify: %s", ex)

    def _repair_chat(
        self,
        settings: Any,
        record: ChatTurnRecord,
        *,
        note: Optional[str],
    ) -> None:
        """Repair the orphaned response message of *record* (best effort)."""
        try:
            from codx.junior.chat_manager import ChatManager

            manager = ChatManager(settings=settings)
            chat = manager.find_by_id(record.chat_id)
            if chat is None:
                return
            repair_incomplete_messages(
                chat,
                manager,
                note=note if note is not None else "",
                error=INTERRUPTED_ERROR,
                skip_turn_ids=set(get_turn_store(record.codx_path).live_turn_ids())
                - {record.turn_id},
            )
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning(
                "Chat turn recovery: could not repair chat '%s': %s",
                record.chat_id,
                ex,
            )

    # -- execution --------------------------------------------------------

    def _run_in_thread(
        self,
        settings: Any,
        store: ChatTurnStore,
        record: ChatTurnRecord,
    ) -> None:
        """Run one recovered turn in this thread (own asyncio loop)."""
        error: Optional[Exception] = None
        try:
            result = self._execute(settings, record)
            if inspect.isawaitable(result):
                asyncio.run(result)
        except Exception as ex:
            error = ex
            logger.exception(
                "Chat turn recovery: turn '%s' failed: %s",
                record.turn_id,
                ex,
            )
        finally:
            if error is not None:
                self._failed += 1
                self._audit(
                    record,
                    "turn_failed",
                    error=str(error)[:500],
                    retryable=not is_terminal_error(error),
                )
            else:
                self._recovered += 1
                self._audit(record, "turn_recovered")
            with self._inflight_lock:
                self._inflight.discard(record.turn_id)
            # The engine finalizes the record itself. If it could not (session
            # creation failed before the engine ran), finish it here so the
            # lock is never leaked and the turn is retried/failed next sweep.
            if store.is_owned(record.turn_id):
                try:
                    latest = store.load(record.turn_id)
                    if latest is not None and latest.status in ACTIVE_STATUSES:
                        if error is not None:
                            # A failed resume is not necessarily terminal: the
                            # attempt bound decides — UNLESS the provider will
                            # answer the same way forever (401, model not found,
                            # quota): retrying that only burns the budget and
                            # hides the real problem behind "Restarting turn…".
                            if is_terminal_error(error):
                                self._repair_chat(settings, latest, note=FAILED_NOTE)
                                store.fail(latest, error)
                                self._notify(
                                    latest,
                                    f"codx-junior could not restart the turn in "
                                    f"chat '{latest.chat_id}': "
                                    f"{explain_terminal_error(error)}",
                                    level="error",
                                )
                            elif latest.attempts < latest.max_attempts:
                                self._audit(
                                    record,
                                    "turn_retry_scheduled",
                                    attempt=latest.attempts,
                                    max_attempts=latest.max_attempts,
                                    error=str(error)[:500],
                                )
                                self._notify(
                                    latest,
                                    f"Restarting turn… attempt {latest.attempts} "
                                    f"of {latest.max_attempts} in chat "
                                    f"'{latest.chat_id}' failed; codx-junior "
                                    "retries it automatically.",
                                    level="warning",
                                )
                                self._repair_chat(settings, latest, note=None)
                                store.requeue(latest, error)
                            else:
                                self._repair_chat(settings, latest, note=FAILED_NOTE)
                                store.fail(latest, error)
                        else:
                            store.fail(
                                latest,
                                "Recovery runner ended without finalizing the turn",
                            )
                            self._repair_chat(
                                settings,
                                latest,
                                note=FAILED_NOTE,
                            )
                    else:
                        store.release(record.turn_id)
                except Exception:  # pragma: no cover - defensive
                    store.release(record.turn_id)

    async def _execute(self, settings: Any, record: ChatTurnRecord) -> None:
        """
        Resume the turn through the normal chat engine.

        Args:
            settings: Project settings.
            record: Turn record (already marked running/claimed).
        """
        from codx.junior.chat.chat_engine import ChatEngine
        from codx.junior.chat_manager import ChatManager
        from codx.junior.engine import CODXJuniorSession
        from codx.junior.model.model import CodxUser

        store = get_turn_store(record.codx_path)
        # A stalled turn is restarted as a NEW turn (its own durable record)
        # while this one is already finalized: `fresh` tells the engine to
        # create it and to carry the attempt counter over, so the retry bound
        # still applies.
        fresh = bool((record.meta_data or {}).get("fresh"))
        if store.cancel_requested(record.turn_id):
            logger.info(
                "Chat turn recovery: turn '%s' was stopped before it could be "
                "resumed; finalizing as cancelled",
                record.turn_id,
            )
            store.cancel(record, reason="The turn was stopped by the user")
            return

        user = None
        if record.username:
            try:
                from codx.junior.security.user_management import UserSecurityManager

                user = UserSecurityManager().find_user(record.username)
            except Exception as ex:  # pragma: no cover - defensive
                logger.warning(
                    "Chat turn recovery: cannot resolve user '%s': %s",
                    record.username,
                    ex,
                )
        if user is None and record.user:
            try:
                user = CodxUser(**record.user)
            except Exception as ex:  # pragma: no cover - legacy payloads
                logger.warning(
                    "Chat turn recovery: invalid persisted user for turn '%s': %s",
                    record.turn_id,
                    ex,
                )

        manager = ChatManager(settings=settings)
        chat = manager.find_by_id(record.chat_id)
        if chat is None:
            raise RuntimeError(
                f"Chat '{record.chat_id}' no longer exists; cannot resume the turn"
            )

        # The process can die AFTER the response was persisted but BEFORE the
        # turn record was removed. Running the turn again would duplicate the
        # answer, so finalize the record when a completed assistant message
        # already follows the current user request.
        messages = list(getattr(chat, "messages", []) or [])
        last_user_index = -1
        for index, message in enumerate(messages):
            if getattr(message, "role", "") == "user":
                last_user_index = index
        if last_user_index >= 0:
            for message in messages[last_user_index + 1:]:
                meta = getattr(message, "meta_data", None) or {}
                if meta.get("interrupted"):
                    # A repaired "processing" placeholder, not a real answer.
                    continue
                if getattr(message, "hide", False):
                    # Hidden reasoning/tool messages are not a final answer.
                    continue
                if (
                    getattr(message, "role", "") == "assistant"
                    and getattr(message, "done", True) is not False
                ):
                    logger.info(
                        "Chat turn recovery: turn '%s' of chat '%s' already "
                        "has a completed response; finalizing without rerun",
                        record.turn_id,
                        record.chat_id,
                    )
                    store.complete(record)
                    return

        session = CODXJuniorSession(
            settings=settings,
            codx_path=getattr(settings, "codx_path", None),
            user=user,
        )
        engine = ChatEngine(
            settings=settings,
            event_manager=session.event_manager,
            user=user,
        )
        logger.info(
            "Chat turn recovery: resuming turn '%s' of chat '%s' (attempt %d/%d)",
            record.turn_id,
            record.chat_id,
            record.attempts,
            record.max_attempts,
        )
        await engine.chat_with_project(
            chat=chat,
            disable_knowledge=bool(record.disable_knowledge),
            append_references=bool(record.append_references),
            chat_mode=record.chat_mode,
            system=record.system,
            turn_id=None if fresh else record.turn_id,
            turn_attempt=record.attempts,
            turn_codx_path=record.codx_path,
        )
        try:
            await session.save_chat(chat)
        except Exception as ex:  # pragma: no cover - defensive
            logger.warning(
                "Chat turn recovery: final save of chat '%s' failed: %s",
                record.chat_id,
                ex,
            )


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------
_WORKER: Optional[ChatTurnRecovery] = None
_WORKER_LOCK = threading.Lock()


class RecoveryElection:
    """
    Keep exactly ONE chat-turn sweeper alive across processes.

    ``single_instance`` elects the owner with a ``flock``, but an application
    restart can start this process while the previous one still holds the lock
    (uvicorn still dying, the background worker already elected, ...). A
    one-shot election then leaves the new process WITHOUT a sweeper forever and
    the turns interrupted by that very restart are never restarted — the user
    only sees the "Restarting turn…" notice. The election therefore stands by
    and takes the sweep over as soon as the current owner is gone.
    """

    def __init__(
        self,
        stop_event: Any = None,
        retry_seconds: Optional[float] = None,
    ) -> None:
        self.stop_event = stop_event
        self.retry_seconds = max(
            0.1,
            min(
                float(
                    retry_seconds
                    if retry_seconds is not None
                    else _env_float(ENV_ELECTION_RETRY, DEFAULT_ELECTION_RETRY)
                ),
                120.0,
            ),
        )
        self.worker: Optional[ChatTurnRecovery] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        """Return True while the standby thread is alive."""
        return bool(self._thread is not None and self._thread.is_alive())

    def acquire(self) -> Optional[ChatTurnRecovery]:
        """Become the sweeper when no other process owns it."""
        global _WORKER
        with self._lock:
            worker = self.worker
            if worker is not None and worker.running:
                return worker
            from codx.junior.utils.single_instance import acquire_single_instance

            handle = acquire_single_instance(INSTANCE_NAME)
            if handle is None:
                return None
            worker = ChatTurnRecovery(stop_event=self.stop_event)
            worker._instance_lock = handle
            worker.start()
            self.worker = worker
            _WORKER = worker
            return worker

    def start(self) -> "RecoveryElection":
        """Take the sweep now, or stand by until the current owner is gone."""
        if self.acquire() is not None:
            return self
        if self.running:
            return self
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name="ChatTurnRecoveryElection",
            daemon=True,
        )
        self._thread.start()
        logger.warning(
            "Chat turn recovery is owned by another process; standing by and "
            "taking the sweep over when it stops (every %.1fs)",
            self.retry_seconds,
        )
        return self

    def _loop(self) -> None:
        """Retry the election until this process owns the sweep."""
        while not self._stop.is_set():
            try:
                if self.acquire() is not None:
                    logger.info(
                        "Chat turn recovery took over the sweep after the "
                        "previous owner stopped"
                    )
                    return
            except Exception as ex:  # pragma: no cover - never kill the standby
                logger.exception("Chat turn recovery standby failed: %s", ex)
            deadline = time.time() + self.retry_seconds
            while time.time() < deadline:
                if self._stop.is_set():
                    return
                time.sleep(min(0.2, max(0.02, deadline - time.time())))

    def stop(self) -> None:
        """Stop the standby and the worker it may own (idempotent)."""
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        with self._lock:
            worker = self.worker
            self.worker = None
        if worker is not None:
            worker.stop()


_ELECTION: Optional[RecoveryElection] = None


def get_turn_recovery() -> Optional[ChatTurnRecovery]:
    """Return the running recovery worker (or None)."""
    return _WORKER


def start_turn_recovery(stop_event: Any = None) -> Optional[ChatTurnRecovery]:
    """
    Start the singleton recovery worker when enabled.

    The election never gives up: when another process still owns the sweep (a
    restart that overlaps the previous process, see ``single_instance``), this
    process stands by and takes over as soon as that process is gone —
    otherwise the turns interrupted by the restart would never be restarted.

    Args:
        stop_event: Optional shared stop event of the host process.

    Returns:
        The worker when this process owns the sweep, otherwise ``None`` (the
        standby keeps trying and installs it as soon as it can).
    """
    global _WORKER, _ELECTION
    if not recovery_enabled():
        logger.info("Chat turn recovery disabled by environment")
        return None
    with _WORKER_LOCK:
        election = _ELECTION
        if election is None:
            election = RecoveryElection(stop_event=stop_event)
            _ELECTION = election
        else:
            election.stop_event = stop_event
        # uvicorn runs this startup hook once per worker process: elect exactly
        # one recovery sweeper across them (per-turn flocks still protect the
        # work itself) and keep standing by until the election is won.
        election.start()
        _WORKER = election.worker
        return _WORKER


def stop_turn_recovery() -> None:
    """Stop the singleton recovery worker (idempotent)."""
    global _WORKER, _ELECTION
    with _WORKER_LOCK:
        election = _ELECTION
        _ELECTION = None
        _WORKER = None
    if election is not None:
        election.stop()


def recover_chat_turns_once() -> Dict[str, Any]:
    """
    Run one recovery sweep (compatibility entry point / manual debugging).

    Returns:
        The sweep diagnostic payload.
    """
    worker = _WORKER or ChatTurnRecovery()
    return worker.recover_once()
