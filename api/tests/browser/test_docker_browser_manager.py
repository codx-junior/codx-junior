"""Readiness of a web IDE (code-server / VSCodium Web) container.

The LinuxServer web-IDEs prepare their own files on the first boot
(``lsiown -R abc:abc /app/<app>``) and only then start listening. That phase can
last minutes, so the readiness wait must

* probe the public base path the session will actually open (VSCodium builds its
  workbench URLs from it, so a wrong path is a wrong machine), and
* publish what it is waiting for instead of blocking silently: the session card
  renders ``status_message``, which is how a user tells a slow boot from a hang.
"""

import subprocess
import urllib.error
import urllib.request

import pytest

from codx.junior.browser import docker_browser_manager as module
from codx.junior.browser.docker_browser_manager import DockerBrowserManager
from codx.junior.browser.model import BrowserSession

SESSION_ID = "59cce0ff-2f5a-4144-90a3-80048c39a4c5"
CONTAINER_NAME = "computer_59cce0ff"


def _manager(tmp_path, monkeypatch, progress=None):
    manager = DockerBrowserManager(
        str(tmp_path),
        traefik_domain="example.test",
        project_id="project-1",
        project_root_path=str(tmp_path / "project"),
        project_name="codx-junior",
    )
    (tmp_path / "project").mkdir(exist_ok=True)
    monkeypatch.setattr(manager, "_container_exists", lambda name: True)
    if progress is not None:
        manager.progress_sink = lambda session: progress.append(
            session.status_message
        )
    return manager


def _vscodium():
    session = BrowserSession(name="VSCodium", kind="linux", live_view="web")
    session.id = SESSION_ID
    session.image = "lscr.io/linuxserver/vscodium-web:latest"
    session.image_provider = "linuxserver"
    session.live_port = 8000
    session.strip_prefix = False
    session.traefik_path_prefix = f"/computer/{SESSION_ID}/"
    return session


class _Response:
    """Minimal ``urlopen`` result: the wait only reads ``status``."""

    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self, *args, **kwargs):
        return b"ok"


def test_the_probe_uses_the_public_base_path_of_the_session(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    probed = []

    def fake_urlopen(request, timeout=None, context=None):
        probed.append(request.full_url)
        return _Response(200)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    manager._wait_for_web_ready(_vscodium(), CONTAINER_NAME, timeout=5)

    # VSCodium Web serves under the Traefik prefix: that is readiness.
    assert probed == [f"http://{CONTAINER_NAME}:8000/computer/{SESSION_ID}/"]


def test_a_slow_ide_reports_its_phase_while_waiting(tmp_path, monkeypatch):
    progress = []
    manager = _manager(tmp_path, monkeypatch, progress)
    # Report on every poll so a one second budget still publishes a phase.
    monkeypatch.setattr(module, "READY_PROGRESS_INTERVAL", 0.0)

    def refused(request, timeout=None, context=None):
        raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

    monkeypatch.setattr(urllib.request, "urlopen", refused)

    with pytest.raises(TimeoutError) as error:
        manager._wait_for_web_ready(_vscodium(), CONTAINER_NAME, timeout=1)

    # The card explains the wait instead of showing a mute spinner.
    assert any("preparing its files" in (line or "") for line in progress)
    assert "did not answer" in str(error.value)


def test_an_auth_error_means_the_server_is_up(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    def unauthorized(request, timeout=None, context=None):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", unauthorized)

    # Returns instead of waiting for a 2xx that never comes.
    manager._wait_for_web_ready(_vscodium(), CONTAINER_NAME, timeout=1)


def test_the_web_ready_budget_is_configurable(tmp_path, monkeypatch):
    monkeypatch.setenv("CODX_COMPUTER_WEB_READY_TIMEOUT", "1200")

    manager = _manager(tmp_path, monkeypatch)

    assert manager.web_ready_timeout == 1200


# ---------------------------------------------------------------------------
# Traefik discovery: the coworking container must be visible to the proxy
#
# The bundled Traefik constrains its Docker provider to
# ``Label(`codx.local`,`true`)``.  A container without that label is ignored,
# its router is never created, and the app URL is answered by the codx-junior
# catch-all router (the SPA) instead of the machine.
# ---------------------------------------------------------------------------
def test_the_live_view_route_carries_the_traefik_discovery_label(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    for kind, prefix, router in (
        ("browser", f"/browser/{SESSION_ID}/", "codx-browser-59cce0ff"),
        ("linux", f"/computer/{SESSION_ID}/", "codx-computer-59cce0ff"),
    ):
        labels = manager._build_traefik_labels(
            router_name=router,
            session_id=SESSION_ID,
            path_prefix=prefix,
        )

        assert "codx.local=true" in labels, kind
        # Still a real route, not only the discovery label.
        assert f"traefik.http.routers.{router}.rule=Host(`example.test`) && PathPrefix(`{prefix}`)" in labels


def test_the_run_command_exposes_the_machine_to_traefik(tmp_path, monkeypatch):
    """The label must reach ``docker run``: a label list is not a container."""
    for kind, prefix, container, router in (
        ("browser", f"/browser/{SESSION_ID}/", "browser_59cce0ff", "codx-browser-59cce0ff"),
        ("linux", f"/computer/{SESSION_ID}/", "computer_59cce0ff", "codx-computer-59cce0ff"),
    ):
        manager = _manager(tmp_path / kind, monkeypatch)
        session = BrowserSession(name=kind, kind=kind)
        session.id = SESSION_ID
        session.image = (
            "lscr.io/linuxserver/chromium:latest" if kind == "browser"
            else "lscr.io/linuxserver/vscodium-web:latest"
        )

        cmd = manager._build_run_command(
            session=session,
            container_name=container,
            profile_path=str(tmp_path / kind / "profile"),
            path_prefix=prefix,
            router_name=router,
        )

        assert "codx.local=true" in cmd, kind
        # ``docker run … -l codx.local=true``: the label is passed as a flag.
        assert cmd[cmd.index("codx.local=true") - 1] == "-l", kind


# ---------------------------------------------------------------------------
# Restarts: labels are immutable, so an old container must be recreated
# ---------------------------------------------------------------------------
def test_the_label_check_reads_docker_inspect(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    payloads = {
        "with": '{"codx.local":"true","traefik.enable":"true"}',
        "without": '{"traefik.enable":"true"}',
    }

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, payloads[cmd[-1]], "")

    monkeypatch.setattr(module.subprocess, "run", fake_run)

    assert manager._container_has_label("with", "codx.local=true") is True
    assert manager._container_has_label("without", "codx.local=true") is False


def test_a_restart_recreates_a_container_built_before_the_label(tmp_path, monkeypatch):
    """A container without the label can never be routed: recreate it."""
    manager = _manager(tmp_path, monkeypatch)
    monkeypatch.setattr(
        manager, "_ensure_session_writable", lambda session, path: (1000, 1000)
    )
    session = _vscodium()
    session.container_id = "container-from-before"
    session.container_name = CONTAINER_NAME
    session.status = "running"
    calls = []
    monkeypatch.setattr(manager, "_container_has_label", lambda cid, label: False)
    monkeypatch.setattr(
        manager,
        "stop_container",
        lambda s, remove=False: calls.append(("stop", remove)),
    )
    monkeypatch.setattr(
        manager, "start_container", lambda s: calls.append(("start", None)) or s
    )

    manager.restart_container(session)

    assert calls == [("stop", True), ("start", None)]
    assert session.container_id is None


def test_a_restart_keeps_a_container_that_already_has_the_label(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    monkeypatch.setattr(
        manager, "_ensure_session_writable", lambda session, path: (1000, 1000)
    )
    session = _vscodium()
    session.container_id = "container-with-label"
    session.container_name = CONTAINER_NAME
    started = []
    monkeypatch.setattr(manager, "_container_has_label", lambda cid, label: True)
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda cmd, **kw: started.append(cmd)
        or subprocess.CompletedProcess(cmd, 0, "", ""),
    )
    monkeypatch.setattr(manager, "_wait_until_ready", lambda s, name: None)
    monkeypatch.setattr(manager, "_resolve_session_endpoints", lambda s, name: None)
    recreated = []
    monkeypatch.setattr(manager, "start_container", lambda s: recreated.append(s) or s)

    manager.restart_container(session)

    assert started == [["docker", "start", "container-with-label"]]
    assert recreated == []
    assert session.status == "running"
