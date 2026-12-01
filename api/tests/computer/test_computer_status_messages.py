"""A co-desktop start must explain itself: phases on the card, error on failure.

Reproduces the reported UX gap: pressing Start left the card silent for minutes
(image pull, ``docker run``, boot, readiness polling) and, when it failed, the
only trace was a toast — the card showed nothing. The manager now records a
``status_message`` per phase in the session record (so a polling card reads it)
and the ``computer_sessions`` collection event carries both the phase and the
server error.
"""

import subprocess

import pytest

from codx.junior.browser.docker_browser_manager import DockerBrowserManager
from codx.junior.browser.model import BrowserSession

SESSION_ID = "59cce0ff-2f5a-4144-90a3-80048c39a4c5"


def _manager(tmp_path, monkeypatch):
    """Real command building, stubbed image/readiness probes."""
    manager = DockerBrowserManager(
        str(tmp_path),
        traefik_domain="example.test",
        project_id="project-1",
        project_root_path=str(tmp_path / "project"),
        project_name="codx-junior",
    )
    (tmp_path / "project").mkdir(exist_ok=True)
    monkeypatch.setattr(manager, "_ensure_image", lambda image=None: None)
    monkeypatch.setattr(manager, "_apply_image_profile", lambda item: None)
    monkeypatch.setattr(
        manager, "_prepare_computer_agent", lambda session_id: "/tmp/agent.py"
    )
    monkeypatch.setattr(manager, "_remove_same_named_container", lambda name: None)
    monkeypatch.setattr(manager, "_wait_until_ready", lambda item, name: None)
    monkeypatch.setattr(manager, "_resolve_session_endpoints", lambda item, name: None)
    return manager


def _session():
    session = BrowserSession(name="vscodium", kind="linux", live_view="web")
    session.id = SESSION_ID
    session.image = "lscr.io/linuxserver/vscodium-web:latest"
    session.image_provider = "linuxserver"
    return session


def _patch_docker(monkeypatch, run_result):
    """``docker run`` answers with *run_result*; every other verb succeeds."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        verb = cmd[1] if len(cmd) > 1 else ""
        if verb == "run":
            return run_result(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


def _record_phases(manager, monkeypatch):
    """Capture what ``save_session`` persists, in order."""
    phases = []

    def fake_save(session):
        phases.append(session.status_message)
        return session

    monkeypatch.setattr(manager, "progress_sink", fake_save, raising=False)
    return phases


def test_a_start_reports_every_phase_to_the_card(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    _patch_docker(
        monkeypatch,
        lambda cmd: subprocess.CompletedProcess(cmd, 0, stdout="container-id\n", stderr=""),
    )
    phases = _record_phases(manager, monkeypatch)

    session = manager.start_container(_session())

    # The record is written at each phase, so a polling card never sees silence.
    assert any("Preparing the image" in (phase or "") for phase in phases)
    assert "Creating the container…" in phases
    assert "Waiting for the machine to answer…" in phases
    assert session.status == "running"
    assert session.status_message == "Machine ready"
    assert session.error is None


def test_a_failed_start_leaves_the_reason_on_the_card(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    _patch_docker(
        monkeypatch,
        lambda cmd: subprocess.CompletedProcess(
            cmd, 1, stdout="", stderr="Error response from daemon: no space left"
        ),
    )
    phases = _record_phases(manager, monkeypatch)
    session = _session()

    with pytest.raises(RuntimeError):
        manager.start_container(session)

    # The card shows the phase and, next to it, the server detail.
    assert session.status == "error"
    assert session.status_message == "Start failed"
    assert "no space left" in (session.error or "")
    assert "Start failed" in phases


def test_a_restart_reports_its_phases(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_container_exists", lambda container_id: True)
    _patch_docker(
        monkeypatch,
        lambda cmd: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
    )
    phases = _record_phases(manager, monkeypatch)
    session = _session()
    session.container_id = "container-id"

    manager.restart_container(session)

    assert "Restarting the container…" in phases
    assert "Waiting for the machine to answer…" in phases
    assert session.status_message == "Machine ready"


def test_the_progress_line_is_part_of_the_public_record():
    session = BrowserSession(name="vscodium", kind="linux")
    session.status = "creating"
    session.status_message = "Waiting for the machine to answer…"

    assert session.to_public_dict()["status_message"] == "Waiting for the machine to answer…"
    # A record written before this field existed still loads.
    assert BrowserSession(name="old", kind="linux").status_message is None


def test_the_collection_event_carries_the_phase_and_the_error(monkeypatch):
    from codx.junior.api import browser as browser_api

    captured = {}

    def fake_emit(collection, action, item=None, message=None, **kwargs):
        captured["item"] = item
        captured["message"] = message

    monkeypatch.setattr(
        "codx.junior.events.collection_events.emit_collection_event", fake_emit
    )
    session = BrowserSession(name="vscodium", kind="linux")
    session.status = "error"
    session.status_message = "Start failed"
    session.error = "Error response from daemon: no space left"

    browser_api._emit_session_status(session, "updated")

    assert captured["item"]["status_message"] == "Start failed"
    assert "no space left" in captured["item"]["error"]
    # With no explicit message the phase of the record is what the UI receives.
    assert captured["message"] == "Start failed"


def test_the_public_response_keeps_the_phase_and_the_error():
    """A polling client must see the same line the collection event carries."""
    from codx.junior.api.browser_models import BrowserSessionResponse

    session = _session()
    session.status = "error"
    session.status_message = "Start failed"
    session.error = "Docker run failed: no space left"

    public = BrowserSessionResponse(**session.to_public_dict())

    assert public.status_message == "Start failed"
    assert public.error == "Docker run failed: no space left"


def test_a_restart_is_starting_while_the_container_boots(tmp_path, monkeypatch):
    """Stopping the old container persists ``stopped``; the card must not stay there."""
    manager = _manager(tmp_path, monkeypatch)
    monkeypatch.setattr(manager, "_container_exists", lambda container_id: True)
    _patch_docker(
        monkeypatch,
        lambda cmd: subprocess.CompletedProcess(cmd, 0, stdout="", stderr=""),
    )
    seen = []
    monkeypatch.setattr(
        manager, "_wait_until_ready", lambda item, name: seen.append(item.status)
    )
    session = _session()
    session.container_id = "container-id"
    session.status = "stopped"

    manager.restart_container(session)

    assert seen == ["starting"]
    assert session.status == "running"
