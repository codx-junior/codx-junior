import asyncio
import logging
import os
from datetime import datetime, timedelta
from threading import Event, Lock, Thread
from typing import Dict, List, Optional

from codx.junior.changes.change_manager import ChangeManager
from codx.junior.changes.project_check_scheduler import (
    ProjectCheckScheduler,
    mark_project_check_request,
    project_key,
)
from codx.junior.globals import (
    CODX_JUNIOR_API_BACKGROUND,
)
from codx.junior.project.project_discover import (
    find_all_projects
)

# Setup logging
logger = logging.getLogger(__name__)

# Quarantine settings
QUARANTINE_TRACKER: Dict[str, Dict] = {}
QUARANTINE_LOCK = Lock()
QUARANTINE_DELAYS: List[int] = [0, 1, 10, 30, 120]  # Minutes

# Background process control flag
RUN_BACKGROUND_PROCESSES: bool = True

# Base interval between checks of a *single* project. The old loop used 3
# seconds for every project: that is what kept the disk busy even when nothing
# had changed. The scheduler backs idle projects off up to the max interval.
try:
    PROJECT_CHECK_INTERVAL_SECONDS: int = int(
        float(os.environ.get("CODX_JUNIOR_PROJECT_CHECK_INTERVAL_SECONDS", "300"))
    )
except (TypeError, ValueError):
    PROJECT_CHECK_INTERVAL_SECONDS = 300

# Maximum number of concurrent project-check threads in the pool
try:
    MAX_PROJECT_WORKERS: int = int(
        os.environ.get("CODX_JUNIOR_PROJECT_CHECK_WORKERS", "10")
    )
except (TypeError, ValueError):
    MAX_PROJECT_WORKERS = 10

#: How often the supervisor checks that the critical worker threads are alive.
WORKER_SUPERVISOR_SECONDS: int = 30

#: Stop event handed to the synchronous worker threads. ``app.APP_STOP_EVENT``
#: is an ``asyncio.Event``: its ``wait()`` takes no timeout, so passing it to a
#: worker that waits with a timeout killed that thread on its first tick.
_BACKGROUND_STOP: Event = Event()


def _worker_stop_event() -> Event:
    """Return the process-wide event that stops the synchronous workers."""
    return _BACKGROUND_STOP


#: One scheduler per process. It owns the ProjectCheckScheduler thread and the
#: bounded pool that runs the per-project checks.
_PROJECT_CHECK_SCHEDULER: Optional[ProjectCheckScheduler] = None
_PROJECT_CHECK_SCHEDULER_LOCK = Lock()

#: Reuse one ChangeManager per project. Building it opens the knowledge DB and
#: the embeddings stack; doing that on every check was pure overhead.
_CHANGE_MANAGERS: Dict[str, ChangeManager] = {}
_CHANGE_MANAGERS_LOCK = Lock()


def _change_manager_for(project) -> ChangeManager:
    """Return the cached ChangeManager of a project (one per project)."""
    key = project_key(project)
    with _CHANGE_MANAGERS_LOCK:
        manager = _CHANGE_MANAGERS.get(key)
        if manager is None or manager.settings is not project:
            manager = ChangeManager(settings=project)
            _CHANGE_MANAGERS[key] = manager
        return manager


def _run_project_check(project, warm: bool = True) -> int:
    """
    Scheduler runner: check one project and return how many files it processed.

    ``warm`` is False for most checks: warming the atlas opens SQLite and may
    run git; doing it every cycle was a large part of the old load. The
    scheduler asks for a warm-up at most once per project per warm interval.
    """
    logger.debug("Project check started: %s", project.project_name)
    if warm:
        ensure_project_wiki(project)
        ensure_project_atlas(project)
    processed = asyncio.run(process_project_changes(project=project))
    logger.debug(
        "Project check finished: %s (%s file(s))",
        project.project_name,
        processed,
    )
    return int(processed or 0)


def get_project_check_scheduler() -> Optional[ProjectCheckScheduler]:
    """Return the running scheduler, if this process started one."""
    with _PROJECT_CHECK_SCHEDULER_LOCK:
        return _PROJECT_CHECK_SCHEDULER


def start_project_check_scheduler() -> ProjectCheckScheduler:
    """Start (or return) the process-wide project check scheduler."""
    global _PROJECT_CHECK_SCHEDULER

    with _PROJECT_CHECK_SCHEDULER_LOCK:
        scheduler = _PROJECT_CHECK_SCHEDULER
        if scheduler is None:
            scheduler = ProjectCheckScheduler(
                runner=_run_project_check,
                project_provider=find_all_projects,
                stop_event=_BACKGROUND_STOP,
                max_workers=MAX_PROJECT_WORKERS,
            )
            _PROJECT_CHECK_SCHEDULER = scheduler
        scheduler.start()
        return scheduler


def stop_project_check_scheduler() -> None:
    """Stop the process-wide project check scheduler, if any."""
    global _PROJECT_CHECK_SCHEDULER
    with _PROJECT_CHECK_SCHEDULER_LOCK:
        scheduler = _PROJECT_CHECK_SCHEDULER
        _PROJECT_CHECK_SCHEDULER = None
    if scheduler is not None:
        scheduler.stop()


def request_project_check(project, delay_seconds: Optional[float] = None) -> None:
    """
    Wake a project check because this instance touched the project.

    Called from the request/file-write hot paths. In the background process it
    only moves an in-memory timestamp; in the API process it writes a debounced
    marker in the shared runtime folder for the background worker to consume.
    Both paths coalesce requests, so calling this on every write is safe.
    """
    scheduler = get_project_check_scheduler()
    if scheduler is not None and scheduler.is_running():
        try:
            scheduler.request_check(project, delay_seconds=delay_seconds)
        except Exception as ex:  # pragma: no cover - wake-up must never break a write
            logger.debug("Cannot wake project check for %s: %s", project, ex)
        return

    # This is the API process (or the background scheduler is restarting):
    # leave a marker the background process consumes on its next tick.
    try:
        mark_project_check_request(project)
    except Exception as ex:  # pragma: no cover - wake-up must never break a write
        logger.debug("Cannot write a project check marker for %s: %s", project, ex)


def _ensure_project_check_worker(stop_event: Event) -> None:
    """Restart the project check scheduler if its thread died."""
    if not CODX_JUNIOR_API_BACKGROUND:
        return
    try:
        scheduler = get_project_check_scheduler()
        if scheduler is not None and scheduler.is_running():
            return
        logger.warning(
            "Background supervisor: project check scheduler is not running; restarting it"
        )
        start_project_check_scheduler()
    except Exception as ex:  # pragma: no cover - supervision must never die
        logger.exception(
            "Background supervisor: could not restart the project check scheduler: %s",
            ex,
        )


def _ensure_orchestration_worker(stop_event: Event) -> None:
    """Restart the orchestration worker if its thread is not alive."""
    try:
        from codx.junior.orchestration.worker import (
            get_orchestration_worker,
            start_orchestration_worker,
            worker_enabled,
        )

        if not worker_enabled():
            return
        worker = get_orchestration_worker()
        if worker is not None and worker.running:
            return
        logger.warning(
            "Background supervisor: orchestration worker is not running; restarting it"
        )
        start_orchestration_worker(stop_event=stop_event)
    except Exception as ex:  # pragma: no cover - supervision must never die
        logger.exception("Background supervisor: could not restart orchestration worker: %s", ex)


def _ensure_actor_worker(stop_event: Event) -> None:
    """Restart the actor (coworker/manager shifts) worker if needed."""
    try:
        from codx.junior.autonomy.worker import (
            get_actor_worker,
            start_actor_worker,
            worker_enabled,
        )

        if not worker_enabled():
            return
        worker = get_actor_worker()
        if worker is not None and worker.running:
            return
        logger.warning(
            "Background supervisor: actor worker is not running; restarting it"
        )
        start_actor_worker(stop_event=stop_event)
    except Exception as ex:  # pragma: no cover - supervision must never die
        logger.exception("Background supervisor: could not restart actor worker: %s", ex)


def _ensure_ticket_worker(stop_event: Event) -> None:
    """Restart the autonomous-ticket worker if needed."""
    try:
        from codx.junior.ticketing.worker import (
            get_ticket_worker,
            start_ticket_worker,
            worker_enabled,
        )

        if not worker_enabled():
            return
        worker = get_ticket_worker()
        if worker is not None and worker.running:
            return
        logger.warning(
            "Background supervisor: ticket autonomy worker is not running; restarting it"
        )
        start_ticket_worker(stop_event=stop_event)
    except Exception as ex:  # pragma: no cover - supervision must never die
        logger.exception(
            "Background supervisor: could not restart ticket autonomy worker: %s", ex
        )


def _supervise_workers(stop_event: Event) -> None:
    """
    Keep the long-running workers alive.

    A thread can die without killing the container (an unhandled exception in a
    third-party call, an OOM of that allocation, a bad configuration), and the
    container health check cannot see it. The durable workers used to stay dead
    until the next full restart, which is exactly the "harness mode does not
    work" symptom: runs stayed queued with a live API and a live background
    container. The supervisor notices the dead thread and starts it again.
    """
    while not stop_event.wait(WORKER_SUPERVISOR_SECONDS):
        _ensure_project_check_worker(stop_event)
        _ensure_orchestration_worker(stop_event)
        _ensure_actor_worker(stop_event)
        _ensure_ticket_worker(stop_event)


def start_background_services(stop_event) -> None:
    """
    Start background services for project watching and processing.

    Args:
        stop_event: A threading event used to signal when services should stop.
    """
    if not CODX_JUNIOR_API_BACKGROUND:
        logger.info("Background services are disabled via CODX_JUNIOR_API_BACKGROUND.")
        return

    global RUN_BACKGROUND_PROCESSES

    RUN_BACKGROUND_PROCESSES = True
    _BACKGROUND_STOP.clear()
    logger.info("*** Starting background processes ***")
    # Project checks are due-based: each project has its own deadline and idle
    # projects back off. Nothing walks the whole catalogue every few seconds.
    try:
        start_project_check_scheduler()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the project check scheduler: %s", ex)

    # Wiki updates are debounced per project: changes are collected by the
    # change manager and applied only after the project is quiet. This replaces
    # the old 10-minute full pipeline loop, which kept rebuilding every wiki
    # (and consuming AI) regardless of whether anything had changed.
    try:
        from codx.junior.wiki.scheduler import start_wiki_scheduler

        start_wiki_scheduler()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the wiki update scheduler: %s", ex)

    # Quality guardians: the file-change pipeline queues changed files and this
    # scheduler runs the deterministic checks (and the AI lane when the project
    # opted in) after a quiet period. It is a no-op for a project with no
    # guardians until the first run bootstraps them.
    try:
        from codx.junior.quality.guardians.triggers import start_guardian_scheduler

        start_guardian_scheduler()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the quality guardian scheduler: %s", ex)

    # Durable orchestration runs (board-native multi-step work). The worker
    # lives only in the background process; the API process writes intent and
    # reads state. Imported lazily so a missing AI dependency can never stop the
    # background services.
    try:
        from codx.junior.orchestration.worker import start_orchestration_worker

        start_orchestration_worker(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the orchestration worker: %s", ex)

    # Company autopilot. It only dispatches missions whose company explicitly
    # enabled autonomy, and it is a no-op when no company is enabled.
    try:
        from codx.junior.company.autopilot import start_company_autopilot

        start_company_autopilot(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the company autopilot: %s", ex)

    # Actors: the single shift worker. It takes the due shifts of the profiles
    # that declare an ``actor`` block (coworkers and managers) and of the boards
    # that still declare a ``manager`` block — same runtime, same locks, same
    # weekly availability windows. A project without actors is a no-op, so this
    # is safe to start everywhere.
    try:
        from codx.junior.autonomy.worker import start_actor_worker

        start_actor_worker(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the actor worker: %s", ex)

    # Autonomous tickets: the worker that takes the accepted tickets whose
    # autonomy is enabled and works them until the validation gate is green.
    # A project without tickets is a no-op, so this is safe to start everywhere.
    try:
        from codx.junior.ticketing.worker import start_ticket_worker

        start_ticket_worker(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the ticket autonomy worker: %s", ex)

    # Channel media worker: drains the durable ``.codx/media/jobs`` queues with
    # leases and retries, so a restart resumes the interrupted work. Every
    # wired handler is local only (offline cover render, inbox ingest).
    try:
        from codx.junior.media.worker import start_media_worker

        start_media_worker(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the media worker: %s", ex)

    # Channel background delegations: a long request received in a Messenger
    # channel is answered by a task instead of blocking the group conversation.
    # The worker drains ``.codx/channels/jobs`` and mirrors every status change
    # into the channel indicator message.
    try:
        from codx.junior.channels.jobs import start_channel_job_worker

        start_channel_job_worker(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the channel job worker: %s", ex)

    # Coworking spaces: put an unused shared computer to sleep. The budget is
    # an installation setting (Global Settings -> Computers,
    # ``computer.idle_timeout_minutes``); 0 disables it and the worker is then a
    # no-op, so it is safe to start on every installation.
    try:
        from codx.junior.computer.idle import start_computer_idle_worker

        start_computer_idle_worker(stop_event=_worker_stop_event())
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to start the computer inactivity worker: %s", ex)

    # Keep the critical worker threads alive for the whole life of the process.
    # The event belongs to this module: ``stop_background_services`` sets it so
    # the supervisor and every worker stop together.
    Thread(
        target=_supervise_workers,
        args=(_worker_stop_event(),),
        name="BackgroundWorkerSupervisor",
        daemon=True,
    ).start()


async def stop_background_services() -> None:
    """
    Stop all running background services gracefully.
    """
    if not CODX_JUNIOR_API_BACKGROUND:
        return

    global RUN_BACKGROUND_PROCESSES

    logger.info("Stopping background processes")
    RUN_BACKGROUND_PROCESSES = False
    _BACKGROUND_STOP.set()
    try:
        stop_project_check_scheduler()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the project check scheduler: %s", ex)

    # Coworking spaces: stop the inactivity sweeper before the rest shuts down,
    # so no space is put to sleep while the process is already stopping.
    try:
        from codx.junior.computer.idle import stop_computer_idle_worker

        stop_computer_idle_worker()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the computer inactivity worker: %s", ex)

    try:
        from codx.junior.orchestration.worker import stop_orchestration_worker

        stop_orchestration_worker()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the orchestration worker: %s", ex)

    try:
        from codx.junior.company.autopilot import stop_company_autopilot

        stop_company_autopilot()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the company autopilot: %s", ex)

    try:
        from codx.junior.autonomy.worker import stop_actor_worker

        stop_actor_worker()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the actor worker: %s", ex)

    try:
        from codx.junior.ticketing.worker import stop_ticket_worker

        stop_ticket_worker()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the ticket autonomy worker: %s", ex)

    try:
        from codx.junior.wiki.scheduler import stop_wiki_scheduler

        stop_wiki_scheduler()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the wiki update scheduler: %s", ex)

    try:
        from codx.junior.quality.guardians.triggers import stop_guardian_scheduler

        stop_guardian_scheduler()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the quality guardian scheduler: %s", ex)

    try:
        from codx.junior.media.worker import stop_media_worker

        stop_media_worker()
    except Exception as ex:  # pragma: no cover - defensive
        logger.exception("Failed to stop the media worker: %s", ex)


def is_project_in_quarantine(project_name: str) -> bool:
    """
    Determine if a project is in quarantine based on its last check time and delay schedule.

    Args:
        project_name: The name of the project to check.

    Returns:
        True if the project is currently in quarantine, False otherwise.
    """
    quarantine_info = QUARANTINE_TRACKER.get(project_name)
    if not quarantine_info:
        return False

    delay_index = min(quarantine_info["fail_count"], len(QUARANTINE_DELAYS) - 1)
    delay_minutes = QUARANTINE_DELAYS[delay_index]
    next_allowed_check = quarantine_info["last_checked"] + timedelta(minutes=delay_minutes)
    return datetime.now() < next_allowed_check


def update_quarantine_status(project_name: str, success: bool) -> None:
    """
    Update the quarantine status of a project based on the outcome of the last check.

    Args:
        project_name: The name of the project to update.
        success: True if the last check was successful, False otherwise.
    """
    with QUARANTINE_LOCK:
        quarantine_info = QUARANTINE_TRACKER.setdefault(
            project_name,
            {"fail_count": 0, "last_checked": datetime.min}
        )

        if success:
            quarantine_info["fail_count"] = 0  # Reset failure counter on success
        else:
            quarantine_info["fail_count"] += 1
            logger.info(
                "Adding project to quarantine: %s - error count: %d",
                project_name,
                quarantine_info["fail_count"]
            )

        quarantine_info["last_checked"] = datetime.now()


async def process_project_changes(project) -> int:
    """
    Check a single project for changes and index them.

    Args:
        project: The project settings object containing project metadata.

    Returns:
        Number of files indexed by this check (0 when nothing changed).
    """
    try:
        manager = _change_manager_for(project)
        logger.debug("Checking project: %s", project.project_name)
        processed = await manager.process_project_changes()
        update_quarantine_status(project.project_name, success=True)
        return int(processed or 0)
    except Exception as ex:
        update_quarantine_status(project.project_name, success=False)
        project.last_error = str(ex)
        logger.exception("Error processing project changes for %s: %s", project.project_name, ex)
        # Let the scheduler apply its retry backoff instead of reporting "no
        # changes" for a failed check.
        raise


def ensure_project_atlas(project) -> None:
    """Warm the project atlas in the background worker (not on the model path)."""
    try:
        if not bool(getattr(project, "project_atlas_enabled", True)):
            return
        from codx.junior.atlas import ProjectAtlas

        with ProjectAtlas(project) as atlas:
            atlas.ensure(force=False)
    except Exception as ex:  # pragma: no cover - atlas must not stop change checks
        logger.warning("Cannot warm atlas for %s: %s", project.project_name, ex)


def ensure_project_wiki(project) -> None:
    """Create the lightweight wiki for a project that does not have one yet."""
    try:
        docs_path = os.path.join(project.get_project_wiki_path(), "docs.json")
        if os.path.isfile(docs_path):
            return
        from codx.junior.wiki.wiki_manager import WikiManager

        WikiManager(settings=project).ensure_initial_wiki(queue_pages=False)
    except Exception as ex:  # pragma: no cover - wiki must not stop change checks
        logger.warning("Cannot auto-create wiki for %s: %s", project.project_name, ex)


def run_project_check_thread(project, warm: bool = True) -> int:
    """
    Entry point for a per-project worker.

    Runs the async project change processing in its own isolated event loop,
    since each thread needs its own loop (asyncio loops are not thread-safe).

    Args:
        project: The project settings object to process.
        warm: Also warm the wiki/atlas (done rarely; see the scheduler).

    Returns:
        Number of files indexed by this check.
    """
    return _run_project_check(project=project, warm=warm)


def check_projects() -> None:
    """
    Compatibility entry point: run the due-based project check scheduler.

    The old implementation submitted every watched project every 3 seconds.
    The scheduler now owns that loop; this function only starts it and blocks
    until the process stops, so external callers keep working.
    """
    start_project_check_scheduler()
    try:
        while RUN_BACKGROUND_PROCESSES and not _BACKGROUND_STOP.is_set():
            _BACKGROUND_STOP.wait(1)
    finally:
        stop_project_check_scheduler()

# Made with ❤️ by codx-junior