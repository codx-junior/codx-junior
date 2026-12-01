"""A slow ``docker run`` must not lose the container it already created.

Reproduces the reported coworking failure: ``docker run -d`` for a desktop
image blocked past the client timeout on a slow host. The daemon had already
created ``computer_<id>`` (state ``created``), but the client was killed, no
container id was recorded and the session stayed in ``error`` with a raw
``subprocess.TimeoutExpired`` message. The run is now recovered by name.
"""

import subprocess

import pytest

from codx.junior.browser.docker_browser_manager import DockerBrowserManager
from codx.junior.browser.model import BrowserSession

SESSION_ID = "59cce0ff-2f5a-4144-90a3-80048c39a4c5"
CONTAINER_NAME = "computer_59cce0ff"


def _manager(tmp_path, monkeypatch):
    """Real command building, stubbed readiness probes."""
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


def _patch_docker(monkeypatch, state, container_exists=True):
    """``docker run`` times out; the daemon answers ps/start/rm afterwards."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        verb = cmd[1] if len(cmd) > 1 else ""
        if verb == "run":
            raise subprocess.TimeoutExpired(list(cmd), kwargs.get("timeout") or 0)
        if verb == "ps":
            stdout = f"container-id|{state}\n" if container_exists else ""
            return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="container-id\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    return calls


def test_a_timed_out_run_adopts_the_container_that_did_start(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    calls = _patch_docker(monkeypatch, "running")

    session = manager.start_container(_session())

    assert session.container_id == "container-id"
    assert session.container_name == CONTAINER_NAME
    assert session.status == "running"
    assert session.error is None
    # The daemon did start it: no second start, no removal.
    assert [cmd[1] for cmd in calls].count("start") == 0
    assert [cmd[1] for cmd in calls].count("rm") == 0


def test_a_timed_out_run_starts_the_container_it_created(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    calls = _patch_docker(monkeypatch, "created")

    session = manager.start_container(_session())

    assert session.container_id == "container-id"
    assert session.status == "running"
    assert session.error is None
    starts = [cmd for cmd in calls if cmd[1] == "start"]
    assert starts == [["docker", "start", "container-id"]]


def test_a_timed_out_run_without_container_reports_an_actionable_error(
    tmp_path, monkeypatch
):
    manager = _manager(tmp_path, monkeypatch)
    _patch_docker(monkeypatch, "running", container_exists=False)

    with pytest.raises(RuntimeError) as error:
        manager.start_container(_session())

    detail = str(error.value)
    assert CONTAINER_NAME in detail
    assert "no container" in detail
    assert "CODX_COMPUTER_RUN_TIMEOUT" in detail


def test_a_container_that_never_starts_is_removed(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    calls = _patch_docker(monkeypatch, "created")

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        verb = cmd[1] if len(cmd) > 1 else ""
        if verb == "run":
            raise subprocess.TimeoutExpired(list(cmd), kwargs.get("timeout") or 0)
        if verb == "ps":
            return subprocess.CompletedProcess(
                cmd, 0, stdout="container-id|created\n", stderr=""
            )
        if verb == "start":
            raise subprocess.TimeoutExpired(list(cmd), kwargs.get("timeout") or 0)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(RuntimeError) as error:
        manager.start_container(_session())

    assert "did not start" in str(error.value)
    # The half-broken container does not squat the session name.
    assert ["docker", "rm", "-f", "container-id"] in calls


def test_a_failing_start_surfaces_the_daemon_message(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(list(cmd))
        verb = cmd[1] if len(cmd) > 1 else ""
        if verb == "run":
            raise subprocess.TimeoutExpired(list(cmd), kwargs.get("timeout") or 0)
        if verb == "ps":
            return subprocess.CompletedProcess(
                cmd, 0, stdout="container-id|created\n", stderr=""
            )
        if verb == "start":
            return subprocess.CompletedProcess(
                cmd, 1, stdout="", stderr="Error response from daemon: boom"
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(RuntimeError) as error:
        manager.start_container(_session())

    assert "boom" in str(error.value)
    assert ["docker", "rm", "-f", "container-id"] in calls


def test_the_run_timeout_is_configurable(tmp_path, monkeypatch):
    monkeypatch.setenv("CODX_COMPUTER_RUN_TIMEOUT", "900")
    monkeypatch.setenv("CODX_COMPUTER_START_TIMEOUT", "300")
    monkeypatch.setenv("CODX_COMPUTER_WEB_READY_TIMEOUT", "900")
    manager = _manager(tmp_path, monkeypatch)

    assert manager.run_timeout == 900
    assert manager.start_timeout == 300
    assert manager.web_ready_timeout == 900


def test_a_web_ide_gets_its_own_readiness_budget(tmp_path, monkeypatch):
    """VSCodium Web prepares its bundle before listening: do not use 60 s."""
    manager = _manager(tmp_path, monkeypatch)
    seen = {}
    monkeypatch.setattr(
        manager,
        "_wait_for_web_ready",
        lambda session, name, timeout=None: seen.update(
            {"name": name, "timeout": timeout}
        ),
    )
    monkeypatch.setattr(
        manager,
        "_wait_for_container_ready",
        lambda name, timeout=None: seen.update({"name": name, "timeout": timeout}),
    )

    # ``_manager`` stubs the readiness dispatch: call the real one.
    DockerBrowserManager._wait_until_ready(manager, _session(), CONTAINER_NAME)

    assert seen["timeout"] == manager.web_ready_timeout
    assert seen["timeout"] > 60

    browser = BrowserSession(name="browse", kind="browser")
    browser.id = SESSION_ID
    DockerBrowserManager._wait_until_ready(manager, browser, "browser_59cce0ff")

    # A Chromium session keeps the plain budget: only the web IDEs are slow.
    assert seen["timeout"] == 60


def test_a_still_booting_web_ide_keeps_its_container(tmp_path, monkeypatch):
    """The reported coworking failure: the container is deleted mid-boot.

    VSCodium Web chowns `/app/vscodium-web` on the first boot; on a slow disk
    that outlives the readiness budget. Removing the container threw the work
    away, so every retry started from zero and the machine never came up.
    """
    manager = _manager(tmp_path, monkeypatch)
    calls = _patch_docker(monkeypatch, "running")

    def not_ready(session, name):
        raise TimeoutError(
            f"Web app {name} did not answer at http://{name}:8000/computer/x/ in"
            f" 600s (last error: Connection refused)"
        )

    monkeypatch.setattr(manager, "_wait_until_ready", not_ready)

    with pytest.raises(TimeoutError):
        manager.start_container(_session())

    # The container survives: its preparation is the progress the retry needs.
    assert [cmd[1] for cmd in calls].count("rm") == 0


def test_a_still_booting_web_ide_reports_starting_and_not_error(
    tmp_path, monkeypatch
):
    manager = _manager(tmp_path, monkeypatch)
    _patch_docker(monkeypatch, "running")
    monkeypatch.setattr(
        manager,
        "_wait_until_ready",
        lambda session, name: (_ for _ in ()).throw(TimeoutError("not ready in 600s")),
    )
    session = _session()

    with pytest.raises(TimeoutError):
        manager.start_container(session)

    assert session.status == "starting"
    assert session.container_id == "container-id"
    assert "still preparing" in (session.status_message or "")
    assert "not ready" in (session.error or "")


def test_a_broken_container_is_still_removed(tmp_path, monkeypatch):
    """A failure that is not a slow boot keeps the old behaviour."""
    manager = _manager(tmp_path, monkeypatch)
    calls = _patch_docker(monkeypatch, "running")
    monkeypatch.setattr(
        manager,
        "_wait_until_ready",
        lambda session, name: (_ for _ in ()).throw(
            RuntimeError(f"Web-app container {name} exited before becoming ready")
        ),
    )
    session = _session()

    with pytest.raises(RuntimeError):
        manager.start_container(session)

    assert ["docker", "rm", "-f", "container-id"] in calls
    assert session.status == "error"


def test_describe_error_explains_a_timeout(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    detail = manager.describe_error(
        subprocess.TimeoutExpired(["docker", "run", "-d", "image"], 180)
    )

    assert "'docker run' did not return within 180s" in detail
    assert "CODX_COMPUTER_RUN_TIMEOUT" in detail
    # The raw subprocess repr (the whole command line) never reaches the UI.
    assert "['docker'" not in detail
