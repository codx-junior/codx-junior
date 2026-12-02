"""Redeploy of a co-desktop: rebuild its container after the project moved.

A session record travels with the project (``.codx/browser_sessions``); the
container and the absolute host paths of the old machine do not. ``restart``
recovers what already exists, ``redeploy`` rebuilds it: the old container is
removed, the project folders are re-resolved against the project of THIS
machine and a fresh container is created. The profile and the VM disk are kept.
"""

import subprocess
from unittest.mock import Mock

import pytest

from codx.junior.browser.browser_manager import BrowserManager
from codx.junior.browser.docker_browser_manager import DockerBrowserManager
from codx.junior.browser.model import BrowserSession, SharedFolder

SESSION_ID = "12345678-aaaa-bbbb-cccc-ddddeeeeffff"


def _docker(tmp_path, project_root, monkeypatch):
    """Real share resolution, stubbed container lifecycle."""
    docker = DockerBrowserManager(
        str(tmp_path),
        traefik_domain="example.test",
        project_id="project-1",
        project_root_path=str(project_root),
        project_name="my-project",
    )
    docker.stopped = []
    docker.started = []
    monkeypatch.setattr(docker, "_ensure_image", lambda image=None: None)

    def start_container(session):
        docker.started.append(session.id)
        session.container_id = "container-new"
        session.status = "running"
        session.error = None
        session.mark_active()
        return session

    def stop_container(session, remove=True, fast=True):
        docker.stopped.append((session.container_id, remove))
        session.container_id = None

    monkeypatch.setattr(docker, "start_container", start_container)
    monkeypatch.setattr(docker, "stop_container", stop_container)
    return docker


def _manager(tmp_path, project_root, monkeypatch, session):
    """Manager whose record is fetched from memory and whose writes are captured."""
    docker = _docker(tmp_path, project_root, monkeypatch)
    manager = BrowserManager.__new__(BrowserManager)
    manager.docker_manager = docker
    manager.settings = Mock(project_id="project-1", abs_project_path=str(project_root))
    saved = []

    def get_session(session_id):
        return session if session.id == session_id else None

    monkeypatch.setattr(manager, "get_session", get_session)
    # The record is captured as a snapshot: the object is the same one the
    # manager mutates while the container starts.
    monkeypatch.setattr(
        manager,
        "_save_session_file",
        lambda item: saved.append(item.model_copy(deep=True)),
    )
    monkeypatch.setattr(manager, "forget_runtime", lambda session_id: None)
    monkeypatch.setattr(manager, "log_activity", lambda *args, **kwargs: {})
    return manager, docker, saved


def _project_roots(tmp_path):
    """The same project on the old machine and on the new one."""
    old_root = tmp_path / "old-machine" / "my-project"
    (old_root / "docs").mkdir(parents=True)
    new_root = tmp_path / "new-machine" / "my-project"
    (new_root / "docs").mkdir(parents=True)
    return old_root, new_root


def _migrated_session(old_root):
    """A record created on the old machine: absolute paths of that host."""
    session = BrowserSession(name="Co-desktop", kind="linux")
    session.id = SESSION_ID
    session.container_id = "container-old"
    session.container_name = "computer_12345678"
    session.status = "running"
    session.shared_folders = [
        SharedFolder(
            folder="docs",
            name="docs",
            host_path=str(old_root / "docs"),
            mount_path="/home/my-project/docs",
        )
    ]
    session.downloads_path = str(old_root / ".codx" / "browser_downloads" / SESSION_ID)
    session.downloads_folder = f".codx/browser_downloads/{SESSION_ID}"
    session.downloads_mount = f"/home/my-project/.codx/browser_downloads/{SESSION_ID}"
    session.downloads_own_mount = False
    return session


def test_redeploy_resolves_the_mounts_against_the_new_project(tmp_path, monkeypatch):
    old_root, new_root = _project_roots(tmp_path)
    session = _migrated_session(old_root)
    manager, docker, _saved = _manager(tmp_path, new_root, monkeypatch, session)

    redeployed = manager.redeploy_session(SESSION_ID)

    assert redeployed.status == "running"
    assert redeployed.container_id == "container-new"
    # Same folder, host path resolved inside the project of THIS machine
    assert [share.host_path for share in redeployed.shared_folders] == [
        str(new_root / "docs")
    ]
    assert redeployed.shared_folders[0].mount_path == "/home/my-project/docs"
    # The binds docker run creates carry no path of the old machine
    mounts = docker._build_share_mounts(redeployed)
    assert f"{new_root / 'docs'}:/home/my-project/docs" in mounts
    assert all(str(old_root) not in mount for mount in mounts)
    assert redeployed.downloads_path.startswith(str(new_root))


def test_redeploy_removes_the_container_of_the_old_machine(tmp_path, monkeypatch):
    old_root, new_root = _project_roots(tmp_path)
    session = _migrated_session(old_root)
    manager, docker, _saved = _manager(tmp_path, new_root, monkeypatch, session)

    manager.redeploy_session(SESSION_ID)

    assert docker.stopped == [("container-old", True)]
    assert docker.started == [SESSION_ID]


def test_redeploy_persists_the_record_before_the_slow_half(tmp_path, monkeypatch):
    old_root, new_root = _project_roots(tmp_path)
    session = _migrated_session(old_root)
    manager, _docker, saved = _manager(tmp_path, new_root, monkeypatch, session)

    manager.redeploy_session(SESSION_ID)

    # Written with the re-resolved mounts before the container starts (a failed
    # start then keeps them) and again once it is running.
    assert len(saved) == 2
    assert saved[0].status == "creating"
    assert saved[-1].status == "running"


def test_redeploy_persists_the_error_and_raises(tmp_path, monkeypatch):
    old_root, new_root = _project_roots(tmp_path)
    session = _migrated_session(old_root)
    manager, docker, saved = _manager(tmp_path, new_root, monkeypatch, session)

    def boom(item):
        raise RuntimeError("docker is not reachable")

    monkeypatch.setattr(docker, "start_container", boom)

    with pytest.raises(RuntimeError):
        manager.redeploy_session(SESSION_ID)

    # The card never stays stuck in "creating"
    assert saved[-1].status == "error"
    assert "docker is not reachable" in saved[-1].error


def test_redeploy_of_a_session_without_project_access_keeps_it_isolated(
    tmp_path, monkeypatch
):
    _old_root, new_root = _project_roots(tmp_path)
    session = BrowserSession(name="Isolated", kind="linux")
    session.id = SESSION_ID
    manager, docker, _saved = _manager(tmp_path, new_root, monkeypatch, session)

    redeployed = manager.redeploy_session(SESSION_ID)

    assert redeployed.shared_folders == []
    # Downloads stay in the session folder: the project is not mounted back
    assert all(str(new_root) not in mount for mount in docker._build_share_mounts(redeployed))


def test_redeploy_of_an_unknown_session_returns_none(tmp_path, monkeypatch):
    _old_root, new_root = _project_roots(tmp_path)
    session = _migrated_session(_old_root)
    manager, docker, _saved = _manager(tmp_path, new_root, monkeypatch, session)

    assert manager.redeploy_session("00000000-0000-0000-0000-000000000000") is None
    assert docker.started == []


# -----------------------------------------------------------------------------
# The network + the error reported to the user
# -----------------------------------------------------------------------------

def _docker_manager(tmp_path, monkeypatch, networks, own):
    """Manager whose daemon answers are stubbed (no docker needed)."""
    docker = DockerBrowserManager(
        str(tmp_path),
        project_root_path=str(tmp_path / "project"),
        project_name="my-project",
    )
    monkeypatch.setattr(docker, "_listed_networks", lambda: list(networks))
    monkeypatch.setattr(docker, "_own_networks", lambda: list(own))
    return docker


def test_the_network_is_resolved_against_this_host(tmp_path, monkeypatch):
    """A stale default name must not break `docker run` on the new machine."""
    docker = _docker_manager(
        tmp_path,
        monkeypatch,
        networks=["bridge", "codx-junior-internal", "codx-proxy"],
        own=["codx-proxy", "codx-junior-internal"],
    )
    # The old default (codx-junior_default) is not on this host at all.
    assert docker.network == "codx-junior-internal"


def test_the_resolved_network_is_cached(tmp_path, monkeypatch):
    docker = _docker_manager(tmp_path, monkeypatch, ["codx-junior-internal"], ["codx-junior-internal"])
    calls = []
    monkeypatch.setattr(
        docker, "_listed_networks", lambda: calls.append("listed") or ["codx-junior-internal"]
    )
    assert docker.network == docker.network
    assert len(calls) == 1
    # refresh=True asks the daemon again (the deployment may have changed).
    docker.resolve_network(refresh=True)
    assert len(calls) == 2


def test_an_explicit_network_always_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("CODX_BROWSER_NETWORK", "my-custom-net")
    docker = _docker_manager(tmp_path, monkeypatch, ["bridge"], [])
    assert docker.network == "my-custom-net"


def test_the_default_name_is_used_when_it_exists(tmp_path, monkeypatch):
    docker = _docker_manager(
        tmp_path, monkeypatch, ["bridge", "codx-junior_default"], []
    )
    assert docker.network == "codx-junior_default"


def test_bridge_is_the_last_resort(tmp_path, monkeypatch):
    docker = _docker_manager(tmp_path, monkeypatch, ["bridge"], [])
    assert docker.network == "bridge"


def test_a_missing_network_is_explained_in_the_error(tmp_path, monkeypatch):
    docker = _docker_manager(tmp_path, monkeypatch, ["codx-junior-internal"], ["codx-junior-internal"])
    detail = docker.describe_error(
        RuntimeError("Docker run failed: network codx-junior_default not found")
    )
    # The daemon message survives verbatim …
    assert "network codx-junior_default not found" in detail
    # … and the user is told how to fix it.
    assert "docker network create" in detail
    assert "CODX_BROWSER_NETWORK" in detail
    assert "codx-junior-internal" in detail


def test_describe_error_keeps_other_failures_verbatim(tmp_path, monkeypatch):
    docker = _docker_manager(tmp_path, monkeypatch, ["bridge"], [])
    assert docker.describe_error(RuntimeError("image not found")) == "image not found"
    # Long docker output is truncated: the record travels to the browser.
    assert len(docker.describe_error(RuntimeError("x" * 9000))) == 4000


def test_the_network_argument_can_be_replaced(tmp_path, monkeypatch):
    docker = _docker_manager(tmp_path, monkeypatch, ["bridge"], [])
    cmd = ["docker", "run", "--network", "codx-junior_default", "-d", "image"]
    assert docker._with_network(cmd, "codx-junior-internal") == [
        "docker", "run", "--network", "codx-junior-internal", "-d", "image"
    ]
    # A command without --network is left untouched.
    assert docker._with_network(["docker", "ps"], "x") == ["docker", "ps"]


def test_a_failed_run_retries_with_the_resolved_network(tmp_path, monkeypatch):
    """The real bug: `docker run` failed on a network that is not on this host."""
    docker = DockerBrowserManager(
        str(tmp_path),
        project_root_path=str(tmp_path / "project"),
        project_name="my-project",
    )
    # The daemon still listed the old name when the command was built (the
    # compose stack was renamed meanwhile / the record came from another host).
    listed = {"networks": ["codx-junior_default"]}
    monkeypatch.setattr(docker, "_listed_networks", lambda: list(listed["networks"]))
    monkeypatch.setattr(docker, "_own_networks", lambda: [])
    assert docker.network == "codx-junior_default"

    session = BrowserSession(name="Co-desktop", kind="browser")
    session.id = SESSION_ID
    monkeypatch.setattr(docker, "_ensure_image", lambda image=None: None)
    monkeypatch.setattr(docker, "_remove_same_named_container", lambda name: None)
    monkeypatch.setattr(docker, "_wait_until_ready", lambda item, name: None)
    monkeypatch.setattr(docker, "_resolve_session_endpoints", lambda item, name: None)
    monkeypatch.setattr(docker, "_prepare_cdp_proxy", lambda session_id: "/tmp/x.py")
    # This test counts the ``docker run`` calls: keep the bind-path detection
    # (an extra ``docker inspect``) out of the fake daemon conversation.
    docker._path_map_cache = []

    calls = []

    def fake_run(cmd, **kwargs):
        if "image" in cmd[:2]:
            # The warmed-image lookup (codx.junior.computer.warm) is one
            # ``docker image inspect``, not a run: answer it as "present".
            return subprocess.CompletedProcess(cmd, 0, stdout="[]", stderr="")
        calls.append(list(cmd))
        if len(calls) == 1:
            listed["networks"] = ["codx-junior-internal"]
            return subprocess.CompletedProcess(
                cmd, 1, stdout="",
                stderr="docker: Error response from daemon: network codx-junior_default not found",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="container-id\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    started = docker.start_container(session)

    assert len(calls) == 2, calls
    first_network = calls[0][calls[0].index("--network") + 1]
    second_network = calls[1][calls[1].index("--network") + 1]
    assert first_network == "codx-junior_default"
    assert second_network == "codx-junior-internal"
    assert started.container_id == "container-id"
