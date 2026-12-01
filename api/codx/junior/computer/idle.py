"""Inactivity timeout ("sleep") of the shared computers.

A coworking space — a co-desktop, a web IDE or a VM — keeps a container running
until somebody stops it, and nothing stopped it: a forgotten VSCodium or KDE
space held its RAM (and its disk) for days.  This module owns the whole policy:

* :func:`idle_seconds` — how long a session has been quiet, measured from
  ``last_active``, which every presence heartbeat and every AI action rewrites;
* :func:`should_sleep` — the decision for one session;
* :func:`sleep_idle_sessions` — apply it to a manager, stopping the spaces that
  must sleep and leaving the reason on the card;
* :func:`run_cycle` — one pass over every project, reading the installation
  setting ``GlobalSettings.computer.idle_timeout_minutes``;
* :func:`start_computer_idle_worker` — the daemon thread wired from
  :mod:`codx.junior.background`.

The container is **stopped, never removed**: the session record, the profile and
the VM disk stay on disk, so the human starts the same space again from the card
and continues where they left it.

Public API:

    start_computer_idle_worker(stop_event=None)
    stop_computer_idle_worker()

Test helpers (no thread, no sleeping on the wall clock):

    idle_seconds(session, now=None)
    should_sleep(session, timeout_minutes, now=None)
    sleep_idle_sessions(manager, timeout_minutes, now=None)
    run_cycle(projects=None, now=None)
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from codx.junior.browser.model import CONTAINER_KINDS, BrowserSession
from codx.junior.global_settings import read_global_settings
from codx.junior.utils.stop_event import wait_for_stop

logger = logging.getLogger(__name__)

#: Seconds between two sweeps.  The timeout is expressed in minutes, so a
#: one-minute granularity is enough and costs one pass over the session files.
SWEEP_SECONDS: int = 60

#: How long stopping the thread waits for the running sweep to end.
STOP_TIMEOUT_SECONDS: float = 5.0

#: Message left on the card of a space that went to sleep, so "stopped" is not
#: confused with "the machine died".
SLEEP_STATUS_MESSAGE = (
    "The space went to sleep after {minutes} minutes without activity. "
    "Start it again to continue where you left it."
)

#: Only a machine that is actually running can be put to sleep.
SLEEPABLE_STATUSES = ("running",)


def _parse_timestamp(value: Any) -> Optional[datetime]:
    """Parse an ISO timestamp into an aware datetime (``None`` when unusable)."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        # ``mark_active`` writes ``datetime.utcnow()``: naive UTC.
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def idle_seconds(
    session: BrowserSession,
    now: Optional[datetime] = None,
) -> Optional[float]:
    """
    Return the seconds since the last human or AI activity of *session*.

    ``None`` means "unknown": a record written by an older version or with an
    unparsable timestamp is never slept on, because the machine cannot prove it
    is unused.
    """
    last = _parse_timestamp(getattr(session, "last_active", None))
    if last is None:
        return None
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return max(0.0, (moment - last).total_seconds())


def should_sleep(
    session: BrowserSession,
    timeout_minutes: int,
    now: Optional[datetime] = None,
) -> bool:
    """
    Decide whether one session must go to sleep.

    The rules, in order:

    * the timeout must be enabled (``> 0`` minutes);
    * only a container this process owns can be stopped (a ``remote`` host is
      somebody else's machine);
    * the machine must be running;
    * a space that is **waiting for a human** (login, MFA, captcha, payment
      approval) is never interrupted — the human is expected to come back;
    * a live participant (the live view is open in a tab) keeps it awake;
    * finally the quiet time must exceed the budget.

    Args:
        session: Session record to judge.
        timeout_minutes: Inactivity budget in minutes (``0`` disables it).
        now: Reference instant (tests pass a fixed clock).

    Returns:
        ``True`` when the space must be put to sleep.
    """
    try:
        minutes = int(timeout_minutes or 0)
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return False
    if not isinstance(session, BrowserSession):
        return False
    if session.kind not in CONTAINER_KINDS:
        return False
    if session.status not in SLEEPABLE_STATUSES:
        return False
    if getattr(session, "needs_user", False):
        return False
    # Stale participants (a closed tab) must not keep the space alive forever.
    session.prune_participants()
    if session.participants:
        return False
    idle = idle_seconds(session, now=now)
    if idle is None:
        return False
    return idle > minutes * 60


def sleep_idle_sessions(
    manager: Any,
    timeout_minutes: int,
    now: Optional[datetime] = None,
) -> List[str]:
    """
    Put every idle space of one project to sleep.

    Args:
        manager: The project's ``BrowserManager``.
        timeout_minutes: Inactivity budget in minutes (``0`` is a no-op).
        now: Reference instant (tests pass a fixed clock).

    Returns:
        Ids of the sessions that were put to sleep.
    """
    slept: List[str] = []
    try:
        minutes = int(timeout_minutes or 0)
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return slept
    try:
        sessions = list(manager.list_sessions())
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning("Cannot list the sessions to put to sleep: %s", ex)
        return slept

    for session in sessions:
        if not should_sleep(session, minutes, now=now):
            continue
        try:
            # ``stop_session`` keeps the container (remove=False): the space can
            # be started again with the same profile and disk.
            manager.stop_session(session.id)
        except Exception as ex:
            logger.warning(
                "Could not put session %s to sleep: %s", str(session.id)[:8], ex
            )
            continue
        stored = manager.get_session(session.id) or session
        stored.status = "stopped"
        stored.status_message = SLEEP_STATUS_MESSAGE.format(minutes=minutes)
        stored.error = None
        try:
            manager.save_session(stored)
        except Exception as ex:  # pragma: no cover - persistence is best effort
            logger.warning(
                "Could not persist the sleep of %s: %s", str(session.id)[:8], ex
            )
        try:
            manager.log_activity(stored, actor="system", action="sleep")
        except Exception:  # pragma: no cover - the audit trail is best effort
            pass
        slept.append(session.id)
        logger.info(
            "Coworking space %s ('%s') put to sleep after %s minutes without activity",
            str(session.id)[:8],
            session.name or "unnamed",
            minutes,
        )
    return slept


def run_cycle(
    projects: Optional[Iterable[Any]] = None,
    now: Optional[datetime] = None,
) -> Dict[str, List[str]]:
    """
    Sleep the idle spaces of every project.

    Args:
        projects: Project settings objects (defaults to every discovered
            project).
        now: Reference instant (tests pass a fixed clock).

    Returns:
        Mapping ``{project_id: [session_id, ...]}`` with the spaces slept in
        this pass; empty when the timeout is disabled.
    """
    try:
        settings = read_global_settings()
    except Exception as ex:  # pragma: no cover - settings must never break a sweep
        logger.warning("Cannot read the computer settings: %s", ex)
        return {}
    computer = getattr(settings, "computer", None)
    try:
        minutes = int(getattr(computer, "idle_timeout_minutes", 0) or 0)
    except (TypeError, ValueError):
        minutes = 0
    if minutes <= 0:
        return {}

    if projects is None:
        from codx.junior.project.project_discover import find_all_projects

        projects = list(find_all_projects().values())

    from codx.junior.browser.browser_manager import get_browser_manager

    slept: Dict[str, List[str]] = {}
    for project in projects:
        try:
            manager = get_browser_manager(project)
            ids = sleep_idle_sessions(manager, minutes, now=now)
        except Exception as ex:  # pragma: no cover - one bad project never stops the pass
            logger.warning(
                "Cannot apply the inactivity timeout to %s: %s",
                getattr(project, "project_name", "?"),
                ex,
            )
            continue
        if ids:
            key = str(
                getattr(project, "project_id", None)
                or getattr(project, "project_name", None)
                or "project"
            )
            slept[key] = ids
    return slept


# ---------------------------------------------------------------------------
# Service control (wired from codx.junior.background)
# ---------------------------------------------------------------------------

_THREAD_LOCK = threading.Lock()
_thread: Optional[threading.Thread] = None
_stop_event: Optional[threading.Event] = None


def _worker_loop(stop_event: threading.Event) -> None:
    """Sweep until ``stop_event`` is set."""
    logger.debug("Computer inactivity worker loop started")
    while not stop_event.is_set():
        try:
            run_cycle()
        except Exception as ex:  # noqa: BLE001 - a sweep must never kill the worker
            logger.exception("Computer inactivity sweep failed: %s", ex)
        if stop_event.is_set():
            break
        wait_for_stop(stop_event, SWEEP_SECONDS)
    logger.debug("Computer inactivity worker loop finished")


def start_computer_idle_worker(
    stop_event: Optional[threading.Event] = None,
) -> None:
    """
    Start the inactivity sweeper.

    Idempotent: when the thread is already alive the call is a no-op.  The
    worker does nothing while ``computer.idle_timeout_minutes`` is ``0``, so it
    is safe to start on every installation.
    """
    global _thread, _stop_event

    with _THREAD_LOCK:
        if _thread is not None and _thread.is_alive():
            logger.debug("Computer inactivity worker is already running")
            return
        event = stop_event if stop_event is not None else threading.Event()
        _stop_event = event
        _thread = threading.Thread(
            target=_worker_loop,
            args=(event,),
            name="ComputerIdleWorker",
            daemon=True,
        )
        _thread.start()

    logger.info(
        "*** Computer inactivity worker started (sweep=%ss) ***", SWEEP_SECONDS
    )


def stop_computer_idle_worker() -> None:
    """Stop the sweeper; safe to call when it was never started."""
    global _thread, _stop_event

    with _THREAD_LOCK:
        thread, event = _thread, _stop_event
        _thread = None
        _stop_event = None

    if event is not None:
        event.set()
    if thread is not None and thread.is_alive():
        thread.join(timeout=STOP_TIMEOUT_SECONDS)
    if thread is not None:
        logger.info("Computer inactivity worker stopped")
