"""Tests for the due-based background project check scheduler.

The scheduler replaced a loop that submitted every watched project to a thread
pool every 3 seconds. These tests pin the contract that matters for the load:

* an idle project backs off instead of being checked every tick,
* a project that had changes is checked again at the base interval,
* a failure grows its own retry delay,
* the per-instance scope and the ``watching`` flag are honoured,
* an API request wakes a project but cannot make it scan more often than the
  activity floor.
"""

import os
import threading

from codx.junior.changes.project_check_scheduler import (
    ProjectCheckScheduler,
    project_matches_scope,
    project_scope_tokens,
)


class _Project:
    def __init__(self, name, watching=True):
        self.project_id = name
        self.project_name = name
        self.abs_project_path = f"/projects/{name}"
        self.codx_path = f"/projects/{name}/.codx"
        self.watching = watching


class _ImmediateExecutor:
    """Executor that runs the scheduled check in the calling thread."""

    def submit(self, fn, *args, **kwargs):
        fn(*args, **kwargs)


def _scheduler(projects, runner, clock, **kwargs):
    return ProjectCheckScheduler(
        runner=runner,
        project_provider=lambda: {project.project_id: project for project in projects},
        stop_event=threading.Event(),
        check_interval=kwargs.pop("check_interval", 10.0),
        max_interval=kwargs.pop("max_interval", 40.0),
        retry_seconds=kwargs.pop("retry_seconds", 1.0),
        startup_spread_seconds=kwargs.pop("startup_spread_seconds", 0.0),
        activity_delay_seconds=kwargs.pop("activity_delay_seconds", 1.0),
        activity_min_gap_seconds=kwargs.pop("activity_min_gap_seconds", 20.0),
        warm_interval_seconds=kwargs.pop("warm_interval_seconds", 100.0),
        executor=_ImmediateExecutor(),
        clock=lambda: clock[0],
        **kwargs,
    )


def test_scope_matches_name_id_and_path(tmp_path):
    project = _Project("demo")
    project.abs_project_path = str(tmp_path / "demo")
    project.codx_path = str(tmp_path / "demo" / ".codx")

    assert project_matches_scope(project, [])
    assert project_matches_scope(project, ["demo"])
    assert project_matches_scope(project, ["DEMO"])
    assert project_matches_scope(project, ["project-id"]) is False
    assert project_matches_scope(project, [project.project_id])
    assert project_matches_scope(project, [str(tmp_path)])
    assert project_matches_scope(project, [str(tmp_path / "elsewhere")]) is False


def test_dev_instance_defaults_to_its_source_checkout(monkeypatch):
    monkeypatch.delenv("CODX_JUNIOR_WATCH_PROJECTS", raising=False)
    monkeypatch.delenv("CODX_JUNIOR_PATH", raising=False)
    monkeypatch.setenv("CODX_JUNIOR_DEV", "1")
    monkeypatch.setenv("CODX_JUNIOR_SOURCE", "/shared/codx-junior/platform")
    assert project_scope_tokens() == ["/shared/codx-junior/platform"]

    # An explicit allow list always wins over the dev default.
    monkeypatch.setenv("CODX_JUNIOR_WATCH_PROJECTS", "alpha, beta")
    assert project_scope_tokens() == ["alpha", "beta"]


def test_dev_scope_includes_the_runtime_app_path(monkeypatch):
    """The inner dind container does not have the outer ``SOURCE`` path."""
    monkeypatch.delenv("CODX_JUNIOR_WATCH_PROJECTS", raising=False)
    monkeypatch.setenv("CODX_JUNIOR_DEV", "true")
    monkeypatch.setenv("CODX_JUNIOR_SOURCE", "/data/dev/source")
    monkeypatch.setenv("CODX_JUNIOR_PATH", "/home/codx-junior/codx-junior")
    assert project_scope_tokens() == [
        "/data/dev/source",
        "/home/codx-junior/codx-junior",
    ]


def test_scope_matches_the_same_directory_through_another_mount(tmp_path, monkeypatch):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    project = _Project("demo")
    project.abs_project_path = str(checkout)
    project.codx_path = str(checkout / ".codx")

    monkeypatch.setenv("CODX_JUNIOR_DEV", "1")
    monkeypatch.setenv("CODX_JUNIOR_SOURCE", str(checkout))
    assert project_matches_scope(project, project_scope_tokens())


def test_unwatched_projects_are_not_scheduled():
    clock = [1000.0]
    calls = []
    watched = _Project("watched")
    ignored = _Project("ignored", watching=False)

    scheduler = _scheduler([watched, ignored], lambda p, warm: calls.append(p.project_name) or 0, clock)

    scheduler.refresh_catalog()
    scheduler.dispatch()

    assert calls == ["watched"]


def test_idle_project_backs_off_instead_of_running_every_tick():
    clock = [1000.0]
    calls = []
    project = _Project("idle")
    scheduler = _scheduler([project], lambda p, warm: calls.append(clock[0]) or 0, clock)

    scheduler.refresh_catalog()
    scheduler.dispatch()
    assert calls == [1000.0]

    # No changes: the next deadline moved from 10s to 20s.
    clock[0] = 1010.0
    scheduler.dispatch()
    assert calls == [1000.0]
    clock[0] = 1020.0
    scheduler.dispatch()
    assert calls == [1000.0, 1020.0]

    state = scheduler._states["idle"]
    assert state.interval == 40.0  # 20 -> 40, capped by max_interval
    assert state.next_check_at == 1060.0


def test_work_resets_the_interval_to_the_base():
    clock = [1000.0]
    results = [1, 0, 1]
    calls = []

    def runner(project, warm):
        calls.append(clock[0])
        return results.pop(0)

    scheduler = _scheduler([_Project("busy")], runner, clock)
    scheduler.refresh_catalog()
    scheduler.dispatch()
    assert scheduler._states["busy"].next_check_at == 1010.0

    clock[0] = 1010.0
    scheduler.dispatch()
    state = scheduler._states["busy"]
    assert state.interval == 20.0  # no changes
    assert state.next_check_at == 1030.0

    clock[0] = 1030.0
    scheduler.dispatch()
    state = scheduler._states["busy"]
    assert state.interval == 10.0  # work again
    assert state.next_check_at == 1040.0
    assert calls == [1000.0, 1010.0, 1030.0]


def test_failure_uses_its_own_retry_backoff():
    clock = [1000.0]

    def runner(project, warm):
        raise OSError("disk unavailable")

    scheduler = _scheduler([_Project("failing")], runner, clock)
    scheduler.refresh_catalog()
    scheduler.dispatch()

    state = scheduler._states["failing"]
    assert state.failures == 1
    assert state.next_check_at == 1001.0
    assert "disk unavailable" in state.last_error

    # A second failure doubles the retry delay.
    clock[0] = 1001.0
    scheduler.dispatch()
    assert scheduler._states["failing"].failures == 2
    assert scheduler._states["failing"].next_check_at == 1003.0


def test_activity_wakes_a_project_without_hammering_it():
    clock = [1000.0]
    calls = []
    project = _Project("active")
    scheduler = _scheduler([project], lambda p, warm: calls.append(clock[0]) or 0, clock)
    scheduler.refresh_catalog()
    scheduler.dispatch()
    assert calls == [1000.0]

    # A request one second later may move the deadline earlier, but not inside
    # the activity floor (20s after the last finished check).
    clock[0] = 1001.0
    scheduler.request_check(project)
    state = scheduler._states["active"]
    assert state.next_check_at == 1020.0

    # Repeated requests keep the same floor instead of moving it every time.
    clock[0] = 1002.0
    scheduler.request_check(project)
    assert scheduler._states["active"].next_check_at == 1020.0


def test_warmup_is_limited_even_when_a_project_is_checked_often():
    clock = [1000.0]
    warm_calls = []
    project = _Project("warm")
    scheduler = _scheduler(
        [project],
        lambda p, warm: warm_calls.append(warm) or 1,
        clock,
        warm_interval_seconds=50.0,
    )
    scheduler.refresh_catalog()
    scheduler.dispatch()
    clock[0] = 1010.0
    scheduler.dispatch()
    clock[0] = 1050.0
    scheduler.dispatch()

    assert warm_calls == [True, False, True]


def test_run_once_refreshes_and_dispatches():
    clock = [1000.0]
    calls = []
    scheduler = _scheduler([_Project("one")], lambda p, warm: calls.append(p.project_id) or 0, clock)
    assert scheduler.run_once() == 1
    assert calls == ["one"]


def test_a_request_during_a_check_respects_the_activity_floor():
    clock = [1000.0]
    project = _Project("busy")
    scheduler = _scheduler([project], lambda p, warm: 0, clock)
    scheduler.refresh_catalog()

    state = scheduler._states["busy"]
    state.in_flight = True
    state.wake_requested = True

    scheduler._run_state(state, warm=False, started_at=1000.0)

    # The follow-up cannot run 1s later: the activity floor is 20s.
    assert state.next_check_at == 1020.0


def test_activity_marker_wakes_the_background_scheduler(tmp_path, monkeypatch):
    """The API process and the background worker are different processes."""
    from codx.junior.changes import project_check_scheduler as scheduler_module

    monkeypatch.setenv("CODX_JUNIOR_RUNTIME_PATH", str(tmp_path))
    scheduler_module._ACTIVITY_MARKER_LAST_WRITE.clear()

    project = _Project("marked")
    assert scheduler_module.mark_project_check_request(project) is True
    assert scheduler_module.mark_project_check_request(project) is False
    assert os.path.exists(scheduler_module.activity_marker_path(project))

    clock = [1000.0]
    scheduler = _scheduler([project], lambda p, warm: 0, clock)
    scheduler.refresh_catalog()

    assert scheduler.consume_activity_markers() == 1
    assert not os.path.exists(scheduler_module.activity_marker_path(project))
    assert scheduler._states["marked"].next_check_at <= 1001.0
