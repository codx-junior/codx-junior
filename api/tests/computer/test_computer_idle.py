"""Inactivity timeout of the coworking spaces (co-desktops, web IDEs, VMs).

A space that nobody watches and the AI does not touch must go to sleep (the
container stops, the record stays) instead of running until the machine runs
out of memory.  A space with the live view open, a human in the middle of a
login/MFA or a recent action must never be interrupted.

The second half of the file covers the promotion of a web IDE whose first boot
outran the readiness budget: the computer screen polls the session list and the
presence heartbeat, so those paths — not only ``GET /browser/{id}`` — are what
must turn "still preparing" into the embedded IDE.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from codx.junior.browser.browser_manager import BrowserManager
from codx.junior.browser.model import BrowserSession
from codx.junior.computer import idle


class _FakeManager:
    """Manager double recording the sessions it stopped."""

    def __init__(self, sessions):
        self._sessions = {session.id: session for session in sessions}
        self.stopped = []
        self.saved = []
        self.activities = []

    def list_sessions(self):
        return [session.model_copy(deep=True) for session in self._sessions.values()]

    def get_session(self, session_id):
        session = self._sessions.get(session_id)
        return session.model_copy(deep=True) if session else None

    def stop_session(self, session_id):
        self.stopped.append(session_id)
        self._sessions[session_id].status = "stopped"
        return self._sessions[session_id]

    def save_session(self, session):
        self.saved.append(session.id)
        self._sessions[session.id] = session

    def log_activity(self, session, actor="system", action=""):
        self.activities.append((session.id, actor, action))


def _ago(minutes: float) -> str:
    """Naive UTC timestamp like ``mark_active`` writes it."""
    moment = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    return moment.replace(tzinfo=None).isoformat()


def _space(idle_minutes=30.0, status="running", needs_user=False,
           kind="linux", live_view="web", last_active=None):
    session = BrowserSession(name="VSCodium", kind=kind)
    session.live_view = live_view
    session.status = status
    session.needs_user = needs_user
    session.last_active = last_active or _ago(idle_minutes)
    return session


def test_an_idle_space_is_put_to_sleep():
    session = _space(idle_minutes=30)
    manager = _FakeManager([session])

    slept = idle.sleep_idle_sessions(manager, 10)

    assert slept == [session.id]
    assert manager.stopped == [session.id]
    stored = manager.get_session(session.id)
    assert stored.status == "stopped"
    # The card must say why it is stopped, not look like a crash.
    assert "10 minutes" in stored.status_message
    assert ("sleep" in [entry[2] for entry in manager.activities])


def test_the_live_view_keeps_the_space_awake():
    session = _space(idle_minutes=600)
    # A tab is watching: the heartbeat is fresher than the machine's quiet time.
    session.ensure_participant("participant-1", username="admin")
    manager = _FakeManager([session])

    assert idle.sleep_idle_sessions(manager, 10) == []
    assert manager.stopped == []


def test_a_stale_participant_does_not_keep_the_space_awake():
    session = _space(idle_minutes=600)
    session.ensure_participant("participant-1", username="admin")
    session.participants[0].last_seen = _ago(60)
    session.last_active = _ago(600)
    manager = _FakeManager([session])

    assert idle.sleep_idle_sessions(manager, 10) == [session.id]

def test_a_recent_action_keeps_the_space_awake():
    manager = _FakeManager([_space(idle_minutes=2)])

    assert idle.sleep_idle_sessions(manager, 10) == []


def test_zero_minutes_disables_the_timeout():
    manager = _FakeManager([_space(idle_minutes=600)])

    assert idle.sleep_idle_sessions(manager, 0) == []
    assert manager.stopped == []


def test_a_space_waiting_for_a_human_is_never_put_to_sleep():
    manager = _FakeManager([_space(idle_minutes=600, needs_user=True)])

    assert idle.sleep_idle_sessions(manager, 10) == []


def test_a_remote_machine_is_not_ours_to_stop():
    manager = _FakeManager([_space(idle_minutes=600, kind="remote", live_view="vnc")])

    assert idle.sleep_idle_sessions(manager, 10) == []


def test_an_already_stopped_space_is_left_alone():
    manager = _FakeManager([_space(idle_minutes=600, status="stopped")])

    assert idle.sleep_idle_sessions(manager, 10) == []


def test_a_session_without_a_readable_timestamp_is_never_slept():
    manager = _FakeManager([_space(last_active="not-a-date")])

    assert idle.sleep_idle_sessions(manager, 10) == []


def test_the_cycle_is_a_noop_when_the_setting_is_disabled(monkeypatch):
    monkeypatch.setattr(
        idle, "read_global_settings", lambda *a, **k: SimpleNamespace(
            computer=SimpleNamespace(idle_timeout_minutes=0)
        )
    )
    called = []
    monkeypatch.setattr(
        idle, "sleep_idle_sessions", lambda *a, **k: called.append(a) or []
    )

    assert idle.run_cycle(projects=[]) == {}
    assert called == []


def test_the_cycle_applies_the_timeout_of_the_settings(monkeypatch):
    monkeypatch.setattr(
        idle, "read_global_settings", lambda *a, **k: SimpleNamespace(
            computer=SimpleNamespace(idle_timeout_minutes=15)
        )
    )
    stopped = []

    class _Manager:
        def list_sessions(self):
            return [_space(idle_minutes=60)]

        def get_session(self, session_id):
            return None

        def stop_session(self, session_id):
            stopped.append(session_id)

        def save_session(self, session):
            pass

        def log_activity(self, *args, **kwargs):
            pass

    project = SimpleNamespace(project_id="project-1", project_name="demo")
    monkeypatch.setattr(
        "codx.junior.browser.browser_manager.get_browser_manager",
        lambda settings: _Manager(),
    )

    slept = idle.run_cycle(projects=[project])

    assert list(slept) == ["project-1"]
    assert stopped == slept["project-1"]


def test_the_list_path_promotes_a_web_ide_that_finished_starting(monkeypatch):
    """
    The VSCodium stuck case: a container that answers while the record still
    says ``starting`` must be promoted by the list/heartbeat path.
    """
    session = _space(idle_minutes=0, status="starting")
    session.live_ready = None
    session.status_message = "The machine is still preparing itself"

    class _FakeDocker:
        def refresh_web_app_readiness(self, target):
            target.live_ready = True
            target.status = "running"
            target.status_message = None
            return True

    manager = BrowserManager.__new__(BrowserManager)
    manager.docker_manager = _FakeDocker()
    saved = []
    monkeypatch.setattr(manager, "save_session", lambda s: saved.append(s.id))
    monkeypatch.setattr(manager, "list_sessions", lambda: [session])

    sessions = manager.refresh_web_app_sessions()

    assert sessions[0].status == "running"
    assert sessions[0].live_ready is True
    assert saved == [session.id]


def test_a_desktop_is_not_probed_for_web_readiness(monkeypatch):
    session = _space(idle_minutes=0, status="running", live_view="selkies")
    probed = []

    class _FakeDocker:
        def refresh_web_app_readiness(self, target):
            probed.append(target.id)
            return True

    manager = BrowserManager.__new__(BrowserManager)
    manager.docker_manager = _FakeDocker()
    monkeypatch.setattr(manager, "save_session", lambda s: None)

    manager.refresh_web_app_sessions([session])

    assert probed == []
