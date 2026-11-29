"""Redeploy of a co-desktop: rebuild its container after the project moved.

A session record travels with the project (``.codx/browser_sessions``); the
container and the absolute host paths of the old machine do not. ``restart``
recovers what already exists, ``redeploy`` rebuilds it: the old container is
removed, the project folders are re-resolved against the project of THIS
machine and a fresh container is created. The profile and the VM disk are kept.
"""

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
