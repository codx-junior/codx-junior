"""Due-based scheduling for the background project change checks.

The old ``background.check_projects`` loop submitted **every** watched project
to a thread pool every few seconds. On a shared projects root (29 projects in
the development instance) that meant a ``git ls-files`` walk plus a stat of
every tracked file of every project, continuously, in every instance. The work
was duplicated per instance and almost all of it was wasted: nothing had
changed since the previous cycle.

This module keeps one state per project and only checks a project when its own
deadline expires. The deadline grows while a project has nothing to index and is
reset when a check finds work, so an idle project is visited rarely while an
active one stays fresh. A project can also be woken explicitly when the API
touches it (``request_check``), which keeps interactive work responsive without
polling the whole catalogue.

The scheduler is deliberately dependency free: it receives the project provider
and the runner, so it can be tested without the AI/knowledge stack.

Diagram:
flowchart TD
    A[ProjectCheckScheduler loop] --> B{Review catalogue due?}
    B -- yes --> C[find_all_projects]
    C --> D[Keep watched + in scope]
    D --> E[Create/update per-project state]
    B -- no --> F[Check deadlines]
    E --> F
    F --> G{Due project}
    G -- yes --> H[Submit to bounded pool]
    H --> I[Runner: ChangeManager]
    I --> J{Changes?}
    J -- yes --> K[Next check = base interval]
    J -- no --> L[Double interval up to max]
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import tempfile
import threading
import time
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set

logger = logging.getLogger(__name__)

#: Interval for a project that had work the last time it was checked.
DEFAULT_CHECK_INTERVAL_SECONDS = 300.0
#: Upper bound for an idle project (30 minutes).
DEFAULT_MAX_INTERVAL_SECONDS = 1800.0
#: How often the loop looks for due projects. This is not a scan: it only
#: compares timestamps in memory.
DEFAULT_TICK_SECONDS = 5.0
#: First retry after a runner failure; doubles up to the max interval.
DEFAULT_RETRY_SECONDS = 60.0
#: How often the (already cached) project catalogue is re-read.
DEFAULT_CATALOG_REFRESH_SECONDS = 60.0
#: Spread the first checks so a cold start does not submit every project at once.
DEFAULT_STARTUP_SPREAD_SECONDS = 30.0
#: Delay applied when an API request wakes a project.
DEFAULT_ACTIVITY_DELAY_SECONDS = 5.0
#: Never check the same project more often than this because of API activity.
DEFAULT_ACTIVITY_MIN_GAP_SECONDS = 120.0
#: Wiki/atlas warming is expensive; do it at most this often per project.
DEFAULT_WARM_INTERVAL_SECONDS = 900.0


def _env_float(name: str, default: float) -> float:
    """Read a positive float from the environment, falling back to default."""
    try:
        value = float(os.environ.get(name, "") or default)
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _truthy(value: Any) -> bool:
    """Return whether a boolean-ish environment value is enabled."""
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def project_key(settings: Any) -> str:
    """Return a stable scheduler key for a project."""
    return str(
        getattr(settings, "project_id", None)
        or getattr(settings, "codx_path", None)
        or getattr(settings, "abs_project_path", None)
        or getattr(settings, "project_name", "unknown")
    )


#: Markers written by the API process when it touches a project. The API and
#: the background worker are separate processes, so an in-memory wake-up cannot
#: cross the boundary; a tiny file in the shared runtime folder can.
ACTIVITY_MARKER_DIRNAME = "project-check-requests"
ACTIVITY_MARKER_INTERVAL_SECONDS = 30.0
_ACTIVITY_MARKER_LAST_WRITE: Dict[str, float] = {}
_ACTIVITY_MARKER_LOCK = threading.Lock()


def _runtime_folder() -> str:
    """Return the runtime folder shared by the API and background processes."""
    return os.environ.get("CODX_JUNIOR_RUNTIME_PATH") or os.path.join(
        tempfile.gettempdir(), "codx-junior-runtime"
    )


def activity_marker_dir() -> str:
    """Return the folder holding the cross-process activity markers."""
    return os.path.join(_runtime_folder(), ACTIVITY_MARKER_DIRNAME)


def _marker_name(settings: Any) -> str:
    """Return the marker file name of a project (safe for any project key)."""
    digest = hashlib.sha1(project_key(settings).encode("utf-8")).hexdigest()
    return f"{digest}.request"


def activity_marker_path(settings: Any) -> str:
    """Return the activity marker path of a project."""
    return os.path.join(activity_marker_dir(), _marker_name(settings))


def mark_project_check_request(project: Any, min_interval_seconds: Optional[float] = None) -> bool:
    """
    Ask the background process to check a project soon (cross-process signal).

    The API process writes a marker at most once per ``min_interval_seconds``
    (30s by default) per project; the background scheduler consumes it on its
    next tick. Returns True when a marker was written.
    """
    key = project_key(project)
    interval = (
        ACTIVITY_MARKER_INTERVAL_SECONDS
        if min_interval_seconds is None
        else max(0.0, float(min_interval_seconds))
    )
    now = time.time()
    with _ACTIVITY_MARKER_LOCK:
        last_write = _ACTIVITY_MARKER_LAST_WRITE.get(key, 0.0)
        if now - last_write < interval:
            return False
        _ACTIVITY_MARKER_LAST_WRITE[key] = now

    try:
        directory = activity_marker_dir()
        os.makedirs(directory, exist_ok=True)
        path = activity_marker_path(project)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"key": key, "requested_at": now}, handle)
        os.replace(tmp, path)
        return True
    except OSError as ex:
        logger.debug("Cannot write project check marker for %s: %s", key, ex)
        return False


def project_scope_tokens() -> List[str]:
    """
    Return the projects this instance should index in the background.

    ``CODX_JUNIOR_WATCH_PROJECTS`` is an explicit, comma separated allow list of
    project names, ids or paths. When it is not set, a development instance
    scopes itself to the checkout it is developing (``CODX_JUNIOR_DEV`` +
    ``CODX_JUNIOR_SOURCE``): a dev instance that mounts the whole shared projects
    root must not re-index every other checkout on the box.

    An empty list means "all watched projects" (the historical behaviour for a
    normal installation).
    """
    configured = os.environ.get("CODX_JUNIOR_WATCH_PROJECTS", "")
    tokens = [
        token.strip()
        for token in configured.replace(";", ",").split(",")
        if token.strip()
    ]
    if tokens:
        return tokens

    if _truthy(os.environ.get("CODX_JUNIOR_DEV", "")):
        # Inside a dev/dind container the checkout is bind mounted twice, under
        # the outer source path and under the runtime app path (which is the
        # same directory as the project entry in the projects root). Use both:
        # the source path may not exist inside the inner container, while
        # CODX_JUNIOR_PATH does and compares as the same file as the project.
        tokens: List[str] = []
        for name in ("CODX_JUNIOR_SOURCE", "CODX_JUNIOR_PATH"):
            value = os.environ.get(name, "").strip()
            if value and value not in tokens:
                tokens.append(value)
        if tokens:
            return tokens

    return []


def describe_project_scope(tokens: Iterable[str]) -> str:
    """Return a human readable description of the scheduler scope."""
    values = [str(token) for token in tokens if str(token).strip()]
    return ", ".join(values) if values else "all watched projects"


def _is_path_child_of(child_path: str, parent_path: str) -> bool:
    """Return True when ``child_path`` is strictly inside ``parent_path``."""
    try:
        child = os.path.normpath(os.path.abspath(child_path))
        parent = os.path.normpath(os.path.abspath(parent_path))
    except (TypeError, ValueError):
        return False
    if child == parent:
        return False
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False


def _same_path(left: str, right: str) -> bool:
    """Compare two paths, using the filesystem identity when both exist."""
    try:
        return os.path.samefile(left, right)
    except (OSError, ValueError):
        pass
    try:
        return os.path.normpath(os.path.realpath(left)) == os.path.normpath(
            os.path.realpath(right)
        )
    except (OSError, ValueError):
        return False


def project_matches_scope(settings: Any, tokens: Iterable[str]) -> bool:
    """
    Return whether a project belongs to this instance's background scope.

    A token matches by project id, project name, project folder name, absolute
    project path (including a parent folder that contains it) or by the same
    filesystem object as ``CODX_JUNIOR_SOURCE``. An empty scope matches every
    project.
    """
    tokens = [str(token).strip() for token in tokens or [] if str(token).strip()]
    if not tokens:
        return True

    project_id = str(getattr(settings, "project_id", "") or "")
    project_name = str(getattr(settings, "project_name", "") or "")
    abs_project_path = str(getattr(settings, "abs_project_path", "") or "")
    codx_path = str(getattr(settings, "codx_path", "") or "")

    paths = [path for path in (abs_project_path, codx_path) if path]
    folder_names = {
        os.path.basename(os.path.normpath(path)).casefold()
        for path in paths
    } if paths else set()

    for raw_token in tokens:
        if raw_token in {"*", "all"}:
            return True
        if raw_token == project_id or raw_token == project_name:
            return True
        if raw_token.casefold() == project_name.casefold():
            return True
        if raw_token.casefold() in folder_names:
            return True

        token_path = os.path.abspath(os.path.expanduser(raw_token))
        looks_like_path = os.path.isabs(raw_token) or os.sep in raw_token
        if not looks_like_path:
            # A bare name that did not match above is not a path.
            continue

        for project_path in paths:
            if _same_path(token_path, project_path):
                return True
            if _is_path_child_of(project_path, token_path):
                return True
            if _is_path_child_of(token_path, project_path):
                return True
    return False


@dataclass
class ProjectCheckState:
    """Scheduling state of one project."""

    key: str
    settings: Any
    interval: float
    next_check_at: float
    failures: int = 0
    in_flight: bool = False
    last_check_at: float = 0.0
    last_finished_at: float = 0.0
    last_result: int = 0
    last_error: str = ""
    last_warm_at: float = 0.0
    requested: bool = False
    wake_requested: bool = False


class ProjectCheckScheduler:
    """
    Check watched projects on their own deadlines instead of every cycle.

    Args:
        runner: ``runner(settings, warm) -> int``. It performs one project check
            and returns the number of changed files it processed (0 = nothing
            to do). ``warm`` asks for the expensive wiki/atlas warm-up.
        project_provider: ``() -> Mapping[id, settings]`` used to refresh the
            catalogue. It is expected to return the cached discovery snapshot.
        stop_event: Event that stops the loop (shared with the other workers).
        executor: Optional executor, injectable for tests. A bounded
            ``ThreadPoolExecutor`` is created otherwise.
    """

    def __init__(
        self,
        runner: Callable[[Any, bool], int],
        project_provider: Callable[[], Mapping[str, Any]],
        stop_event: Optional[threading.Event] = None,
        *,
        check_interval: Optional[float] = None,
        max_interval: Optional[float] = None,
        tick_seconds: Optional[float] = None,
        retry_seconds: Optional[float] = None,
        catalog_refresh_seconds: Optional[float] = None,
        startup_spread_seconds: Optional[float] = None,
        activity_delay_seconds: Optional[float] = None,
        activity_min_gap_seconds: Optional[float] = None,
        warm_interval_seconds: Optional[float] = None,
        max_workers: int = 10,
        executor: Optional[Executor] = None,
        clock: Callable[[], float] = time.time,
        random_source: Optional[Callable[[], float]] = None,
    ) -> None:
        self._runner = runner
        self._project_provider = project_provider
        self._stop_event = stop_event or threading.Event()
        self._check_interval = float(
            check_interval
            if check_interval is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CHECK_INTERVAL_SECONDS",
                DEFAULT_CHECK_INTERVAL_SECONDS,
            )
        )
        self._max_interval = max(
            self._check_interval,
            float(
                max_interval
                if max_interval is not None
                else _env_float(
                    "CODX_JUNIOR_PROJECT_CHECK_MAX_INTERVAL_SECONDS",
                    DEFAULT_MAX_INTERVAL_SECONDS,
                )
            ),
        )
        self._tick_seconds = float(
            tick_seconds
            if tick_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CHECK_TICK_SECONDS", DEFAULT_TICK_SECONDS
            )
        )
        self._retry_seconds = float(
            retry_seconds
            if retry_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CHECK_RETRY_SECONDS", DEFAULT_RETRY_SECONDS
            )
        )
        self._catalog_refresh_seconds = float(
            catalog_refresh_seconds
            if catalog_refresh_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CATALOG_REFRESH_SECONDS",
                DEFAULT_CATALOG_REFRESH_SECONDS,
            )
        )
        self._startup_spread_seconds = float(
            startup_spread_seconds
            if startup_spread_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CHECK_STARTUP_SPREAD_SECONDS",
                DEFAULT_STARTUP_SPREAD_SECONDS,
            )
        )
        self._activity_delay_seconds = float(
            activity_delay_seconds
            if activity_delay_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CHECK_ACTIVITY_DELAY_SECONDS",
                DEFAULT_ACTIVITY_DELAY_SECONDS,
            )
        )
        self._activity_min_gap_seconds = float(
            activity_min_gap_seconds
            if activity_min_gap_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_CHECK_ACTIVITY_MIN_GAP_SECONDS",
                DEFAULT_ACTIVITY_MIN_GAP_SECONDS,
            )
        )
        self._warm_interval_seconds = float(
            warm_interval_seconds
            if warm_interval_seconds is not None
            else _env_float(
                "CODX_JUNIOR_PROJECT_WARM_INTERVAL_SECONDS",
                DEFAULT_WARM_INTERVAL_SECONDS,
            )
        )
        self._max_workers = max(1, int(max_workers))
        self._executor = executor or ThreadPoolExecutor(
            max_workers=self._max_workers,
            thread_name_prefix="ProjectCheck",
        )
        self._owns_executor = executor is None
        self._clock = clock
        self._random = random_source or random.random

        self._lock = threading.RLock()
        self._states: Dict[str, ProjectCheckState] = {}
        self._requested: Set[str] = set()
        self._catalog_by_key: Dict[str, Any] = {}
        self._seen_markers: Dict[str, int] = {}
        self._scope = project_scope_tokens()
        self._scope_description = describe_project_scope(self._scope)
        self._thread: Optional[threading.Thread] = None
        self._local_stop = threading.Event()
        self._last_catalog_refresh = 0.0

    # ── lifecycle ───────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the scheduling thread (idempotent)."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._local_stop.clear()
            self._thread = threading.Thread(
                target=self._loop,
                name="ProjectCheckScheduler",
                daemon=True,
            )
            self._thread.start()
            logger.info(
                "Project check scheduler started (scope=%s, interval=%ss, "
                "max_interval=%ss, tick=%ss)",
                self._scope_description,
                int(self._check_interval),
                int(self._max_interval),
                int(self._tick_seconds),
            )

    def is_running(self) -> bool:
        """Return whether the scheduling thread is alive."""
        return bool(self._thread is not None and self._thread.is_alive())

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the scheduler thread and its executor."""
        self._local_stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        if self._owns_executor:
            self._executor.shutdown(wait=False, cancel_futures=True)
        logger.info("Project check scheduler stopped")

    # ── catalogue ───────────────────────────────────────────────────────────

    @property
    def scope(self) -> List[str]:
        """Return the configured scope tokens."""
        return list(self._scope)

    def refresh_catalog(self) -> int:
        """
        Re-read the cached project catalogue and update the per-project states.

        Returns the number of projects eligible for background checking.
        """
        projects = self._project_provider() or {}
        values = list(projects.values()) if isinstance(projects, Mapping) else list(projects)
        now = self._clock()

        eligible: Dict[str, Any] = {}
        catalog_by_key: Dict[str, Any] = {}
        for project in values:
            if project is None:
                continue
            if not bool(getattr(project, "watching", True)):
                continue
            key = project_key(project)
            catalog_by_key[key] = project
            if key in self._requested or project_matches_scope(project, self._scope):
                eligible[key] = project

        with self._lock:
            for key, project in eligible.items():
                state = self._states.get(key)
                if state is None:
                    delay = self._random() * min(
                        self._startup_spread_seconds, self._check_interval
                    )
                    self._states[key] = ProjectCheckState(
                        key=key,
                        settings=project,
                        interval=self._check_interval,
                        next_check_at=now + delay,
                    )
                else:
                    # Discovery returns refreshed settings objects; keep the
                    # state but bind it to the newest settings.
                    state.settings = project

            for key in list(self._states):
                state = self._states[key]
                if key in eligible or key in self._requested or state.in_flight:
                    continue
                del self._states[key]

            self._catalog_by_key = catalog_by_key
            self._last_catalog_refresh = now
            total = len(self._states)

        logger.debug(
            "Project check catalogue refreshed: %d watched project(s) in scope",
            total,
        )
        return total

    # ── queueing ────────────────────────────────────────────────────────────

    def request_check(self, project: Any, delay_seconds: Optional[float] = None) -> str:
        """
        Wake a project now (or after ``delay_seconds``) because the API touched it.

        Requests are coalesced and floored by ``activity_min_gap_seconds`` so a
        busy request path cannot turn into a busy scanning loop. A project that
        is not in the static scope is still checked once it is requested: opening
        it is an explicit statement that this instance is working on it.

        Returns the project key.
        """
        key = project_key(project)
        now = self._clock()
        delay = (
            self._activity_delay_seconds
            if delay_seconds is None
            else max(0.0, float(delay_seconds))
        )
        with self._lock:
            self._requested.add(key)
            state = self._states.get(key)
            if state is None:
                state = ProjectCheckState(
                    key=key,
                    settings=project,
                    interval=self._check_interval,
                    next_check_at=now + delay,
                    requested=True,
                )
                self._states[key] = state
                return key

            state.settings = project
            state.requested = True
            state.interval = self._check_interval
            if state.in_flight:
                # Do not run twice at the same time; remember to come back.
                state.wake_requested = True
                return key

            earliest = max(now + delay, state.last_finished_at + self._activity_min_gap_seconds)
            if state.next_check_at > earliest:
                state.next_check_at = earliest
            return key

    def consume_activity_markers(self) -> int:
        """
        Read the cross-process activity markers and wake their projects.

        The API process writes one marker per project it touched (debounced),
        the background process consumes it here. This is what makes an edit
        visible in the index without a short polling interval.

        Returns:
            Number of projects woken by a marker.
        """
        directory = activity_marker_dir()
        try:
            names = os.listdir(directory)
        except OSError:
            return 0

        woken = 0
        with self._lock:
            catalog = dict(self._catalog_by_key)

        for name in names:
            if not name.endswith(".request"):
                continue
            path = os.path.join(directory, name)
            try:
                marker_mtime = os.stat(path).st_mtime_ns
            except OSError:
                continue

            with self._lock:
                if self._seen_markers.get(path, 0) >= marker_mtime:
                    continue

            try:
                with open(path, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
                key = str(payload.get("key") or "")
            except (OSError, ValueError):
                key = ""

            project = catalog.get(key)
            if project is None:
                # The project may not be in the catalogue yet (created by
                # another process). Leave the marker for the next refresh.
                if not key:
                    with self._lock:
                        self._seen_markers[path] = marker_mtime
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                continue

            with self._lock:
                self._seen_markers[path] = marker_mtime
            self.request_check(project, delay_seconds=self._activity_delay_seconds)
            woken += 1

            # Remove only the marker we consumed: the API may have replaced it
            # with a newer request while we were working.
            try:
                if os.stat(path).st_mtime_ns == marker_mtime:
                    os.remove(path)
            except OSError:
                pass

        if woken:
            logger.debug("Project check activity markers consumed: %d", woken)
        return woken

    def next_due_seconds(self) -> Optional[float]:
        """Return the seconds until the next check, or None when none is queued."""
        with self._lock:
            if not self._states:
                return None
            now = self._clock()
            return max(0.0, min(state.next_check_at for state in self._states.values()) - now)

    # ── dispatching ─────────────────────────────────────────────────────────

    def dispatch(self) -> int:
        """Submit every due project that is not already running."""
        now = self._clock()
        due: List[tuple[ProjectCheckState, bool]] = []

        with self._lock:
            for state in self._states.values():
                if state.in_flight or state.next_check_at > now:
                    continue
                state.in_flight = True
                warm = (
                    state.last_warm_at <= 0
                    or (now - state.last_warm_at) >= self._warm_interval_seconds
                )
                if warm:
                    state.last_warm_at = now
                due.append((state, warm))

        for state, warm in due:
            self._executor.submit(self._run_state, state, warm, now)

        if due:
            logger.debug(
                "Project check dispatch: %d project(s) due", len(due)
            )
        return len(due)

    def _run_state(self, state: ProjectCheckState, warm: bool, started_at: float) -> None:
        """Run one check and update the state; always executes in a worker."""
        result = 0
        error: Optional[BaseException] = None
        try:
            result = int(self._runner(state.settings, warm) or 0)
        except Exception as ex:  # a check must never kill the loop
            error = ex

        finished_at = self._clock()
        with self._lock:
            state.in_flight = False
            state.last_check_at = started_at
            state.last_finished_at = finished_at
            state.last_result = result
            state.last_error = str(error) if error else ""

            if error is not None:
                state.wake_requested = False
                state.failures += 1
                backoff = min(
                    self._max_interval,
                    self._retry_seconds * (2 ** min(max(state.failures - 1, 0), 5)),
                )
                state.next_check_at = finished_at + backoff
                logger.warning(
                    "Project check failed for %s (%s); retrying in %ss",
                    getattr(state.settings, "project_name", state.key),
                    error,
                    int(backoff),
                )
                return

            state.failures = 0
            if result > 0:
                state.interval = self._check_interval
                logger.info(
                    "Project check %s: %d changed file(s) processed",
                    getattr(state.settings, "project_name", state.key),
                    result,
                )
            else:
                state.interval = min(max(state.interval * 2, self._check_interval), self._max_interval)
                logger.debug(
                    "Project check %s: no changes, next check in %ss",
                    getattr(state.settings, "project_name", state.key),
                    int(state.interval),
                )

            if state.wake_requested:
                state.wake_requested = False
                state.interval = self._check_interval
                # A request that arrived while this check was running asks for
                # a follow-up, but it must still respect the activity floor:
                # otherwise a busy request path turns into back-to-back scans.
                state.next_check_at = finished_at + max(
                    self._activity_delay_seconds,
                    self._activity_min_gap_seconds,
                )
            else:
                state.next_check_at = finished_at + state.interval

    # ── main loop ───────────────────────────────────────────────────────────

    def _loop(self) -> None:
        """Run until the stop event (shared or local) is set."""
        while not self._stop_event.is_set() and not self._local_stop.is_set():
            try:
                if (
                    self._clock() - self._last_catalog_refresh
                    >= self._catalog_refresh_seconds
                ):
                    self.refresh_catalog()
                self.consume_activity_markers()
                self.dispatch()
            except Exception as ex:  # pragma: no cover - the loop must survive
                logger.exception("Project check scheduler cycle failed: %s", ex)
            self._local_stop.wait(self._tick_seconds)

        logger.debug("Project check scheduler loop finished")

    def run_once(self) -> int:
        """
        Refresh the catalogue and dispatch once.

        Exposed for tests and for a future ``--once`` maintenance command.
        """
        self.refresh_catalog()
        self.consume_activity_markers()
        return self.dispatch()


# Made with ❤️ by codx-junior
