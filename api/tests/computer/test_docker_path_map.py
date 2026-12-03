"""Bind-mount sources must be translated to the Docker daemon's filesystem.

A coworking container is created by the *daemon*, which resolves every ``-v``
source in its own filesystem.  When the API runs in a DIND wrapper the daemon
sees ``/data/projects`` while the API sees ``/home/codx-junior-projects``.
Without a translation Docker creates an empty directory at the missing path and
the session starts with no profile, no CDP proxy and no project: the browser
answers on no CDP port and the desktop has no screen, which is exactly the
"the instance is created but does not work" report.

These tests pin the translation down without a real daemon.
"""

import json
import os
import subprocess

import pytest

from codx.junior.browser.docker_browser_manager import (
    DockerBrowserManager,
    _parse_path_map,
)
from codx.junior.browser.model import BrowserSession

SESSION_ID = "12345678-aaaa-bbbb-cccc-ddddeeeeffff"


def _manager(tmp_path, monkeypatch):
    manager = DockerBrowserManager(
        str(tmp_path),
        traefik_domain="example.test",
        project_id="project-1",
        project_root_path=str(tmp_path / "project"),
        project_name="my-project",
    )
    (tmp_path / "project").mkdir(exist_ok=True)
    monkeypatch.setattr(manager, "_ensure_image", lambda image=None: None)
    return manager


# ---------------------------------------------------------------------------
# Path mapping
# ---------------------------------------------------------------------------


def test_the_most_specific_mount_wins(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    manager._path_map_cache = [
        ("/home/codx-junior/codx-junior", "/data/dev/source"),
        ("/home/codx-junior-projects", "/data/projects"),
        ("/home/codx-junior", "/data/home"),
    ]
    # Nested mount wins over its parent, prefix matching keeps the suffix.
    assert (
        manager.daemon_path("/home/codx-junior/codx-junior/.codx/x.py")
        == "/data/dev/source/.codx/x.py"
    )
    assert (
        manager.daemon_path("/home/codx-junior-projects/acme/docs")
        == "/data/projects/acme/docs"
    )
    assert manager.daemon_path("/home/codx-junior/.venv") == "/data/home/.venv"
    # A folder with the same prefix but no separator is not a child.
    assert (
        manager.daemon_path("/home/codx-junior-projects2")
        == "/home/codx-junior-projects2"
    )
    # Paths outside every mount are already in daemon coordinates.
    assert manager.daemon_path("/tmp/agent.py") == "/tmp/agent.py"


def test_the_env_override_is_parsed(monkeypatch):
    pairs = _parse_path_map(
        "/home/codx-junior-projects=/data/projects,"
        "/home/codx-junior/codx-junior=/data/dev/source"
    )
    assert pairs[0] == (
        "/home/codx-junior/codx-junior",
        "/data/dev/source",
    )
    assert ("/home/codx-junior-projects", "/data/projects") in pairs
    # Malformed entries are ignored instead of crashing a session start.
    assert _parse_path_map("nonsense") == []
    assert _parse_path_map("a=b=c") == []
    assert _parse_path_map("") == []


def test_the_api_container_mounts_are_detected(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    mounts = [
        {
            "Type": "bind",
            "Source": "/data/projects",
            "Destination": "/home/codx-junior-projects",
        },
        {
            "Type": "bind",
            "Source": "/data/dev/source",
            "Destination": "/home/codx-junior/codx-junior",
        },
        # A named volume source is a daemon directory: never translate a path
        # inside it as if it were a user folder.
        {"Type": "volume", "Source": "/var/lib/docker/volumes/x", "Destination": "/v"},
    ]

    def fake_run(cmd, **kwargs):
        assert cmd[:2] == ["docker", "inspect"]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(mounts), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    pairs = manager._own_bind_mounts()
    assert pairs == [
        ("/home/codx-junior/codx-junior", "/data/dev/source"),
        ("/home/codx-junior-projects", "/data/projects"),
    ]
    assert manager.daemon_path("/home/codx-junior-projects/acme") == "/data/projects/acme"


# ---------------------------------------------------------------------------
# Command rewriting
# ---------------------------------------------------------------------------


def test_only_the_bind_sources_are_rewritten(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    manager._path_map_cache = [
        ("/home/codx-junior-projects", "/data/projects"),
    ]
    cmd = [
        "docker", "run", "-d",
        "-v", "/home/codx-junior-projects/acme/docs:/home/acme/docs:ro",
        "-v", "/var/run/docker.sock:/var/run/docker.sock",
        "--volume", "/home/codx-junior-projects/acme:/config",
        "--label", "traefik.http.routers.x.rule=Host(`example.test`)",
        "lscr.io/linuxserver/webtop:debian-kde",
    ]

    translated = manager._translate_bind_sources(cmd)

    assert translated[4] == "/data/projects/acme/docs:/home/acme/docs:ro"
    # Unmapped sources keep their path; destinations are never touched.
    assert translated[6] == "/var/run/docker.sock:/var/run/docker.sock"
    assert translated[8] == "/data/projects/acme:/config"
    assert translated[9:11] == cmd[9:11]
    # The input command is not mutated.
    assert cmd[4] == "/home/codx-junior-projects/acme/docs:/home/acme/docs:ro"


def test_start_container_runs_the_translated_mounts(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    manager._path_map_cache = [(str(tmp_path), "/data/nested")]
    monkeypatch.setattr(manager, "_prepare_cdp_proxy", lambda sid: "/tmp/proxy.py")
    monkeypatch.setattr(manager, "_remove_same_named_container", lambda name: None)
    monkeypatch.setattr(manager, "_wait_until_ready", lambda item, name: None)
    monkeypatch.setattr(manager, "_resolve_session_endpoints", lambda item, name: None)
    captured = []

    def fake_run_container(cmd, session, container_name):
        captured.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="container-id\n", stderr="")

    monkeypatch.setattr(manager, "_run_container", fake_run_container)

    session = BrowserSession(name="Browser")
    session.id = SESSION_ID
    started = manager.start_container(session)

    cmd = captured[0]
    sources = [
        cmd[index + 1].partition(":")[0]
        for index, arg in enumerate(cmd)
        if arg == "-v"
    ]
    # The profile and the CDP proxy live under the sessions folder: both are
    # translated. Their container destinations stay what the session expects.
    assert f"/data/nested/{SESSION_ID}/chromium_profile" in sources
    assert "/tmp/proxy.py" in sources
    assert f"/data/nested/{SESSION_ID}/chromium_profile:/config" in cmd
    assert "/tmp/proxy.py:/cdp_proxy.py:ro" in cmd
    assert started.status == "running"


# ---------------------------------------------------------------------------
# A failed image preparation is a start failure with a reason
# ---------------------------------------------------------------------------


def test_an_image_failure_is_recorded_on_the_session(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)

    def fail(image=None):
        raise RuntimeError("Could not pull Docker image 'x': no space left")

    monkeypatch.setattr(manager, "_ensure_image", fail)
    session = BrowserSession(name="Browser")
    session.id = SESSION_ID

    with pytest.raises(RuntimeError):
        manager.start_container(session)

    assert session.status == "error"
    assert session.status_message == "Start failed"
    assert "no space left" in (session.error or "")


# ---------------------------------------------------------------------------
# The profile must belong to the user the container runs as
# ---------------------------------------------------------------------------

requires_root = pytest.mark.skipif(
    os.geteuid() != 0, reason="chown assertions need root (container user creation)"
)


def _owned_project(tmp_path, uid=1234, gid=5678):
    """Project folder owned by a non-root user, like a real host folder."""
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    os.chown(project, uid, gid)
    return project, uid, gid


@requires_root
def test_the_container_user_is_the_stack_standard(tmp_path, monkeypatch):
    for name in ("CODX_COMPUTER_UID", "CODX_COMPUTER_GID", "CODX_UID", "CODX_GID"):
        monkeypatch.delenv(name, raising=False)
    manager = _manager(tmp_path, monkeypatch)
    project, uid, gid = _owned_project(tmp_path)
    manager.project_root_path = str(project)

    # The folder owner (1234 here, 1001 on the deployment) does NOT decide the
    # identity: 1000:1000 is what every image of the stack is built for, and the
    # folders are migrated to it instead.
    assert manager._runtime_user() == (1000, 1000)

    session = BrowserSession(name="Browser")
    session.id = SESSION_ID
    env = manager._user_env_args(session)
    assert "PUID=1000" in env and "PGID=1000" in env


@requires_root
def test_an_operator_pin_still_moves_the_container_user(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    project, uid, gid = _owned_project(tmp_path)
    manager.project_root_path = str(project)
    monkeypatch.setenv("CODX_COMPUTER_UID", str(uid))
    monkeypatch.setenv("CODX_COMPUTER_GID", str(gid))
    assert manager._runtime_user() == (uid, gid)


@requires_root
def test_kasm_keeps_its_uid_and_uses_the_standard_group(tmp_path, monkeypatch):
    for name in ("CODX_COMPUTER_UID", "CODX_COMPUTER_GID", "CODX_UID", "CODX_GID"):
        monkeypatch.delenv(name, raising=False)
    manager = _manager(tmp_path, monkeypatch)
    project, _, gid = _owned_project(tmp_path)
    manager.project_root_path = str(project)
    session = BrowserSession(name="Kasm", kind="linux", image_provider="kasmweb")

    # Kasmweb is built around uid 1000 and ignores PUID, so it already matches
    # the standard identity and needs no derivative.
    monkeypatch.setenv("CODX_COMPUTER_KASM_UID", "1000")
    assert manager._container_user(session) == (1000, 1000)
    monkeypatch.setenv("CODX_COMPUTER_KASM_UID", "not-a-number")
    assert manager._container_user(session) == (1000, 1000)


@requires_root
def test_the_profile_tree_is_handed_to_the_container_user(tmp_path, monkeypatch):
    manager = _manager(tmp_path, monkeypatch)
    project, uid, gid = _owned_project(tmp_path)
    manager.project_root_path = str(project)
    profile = tmp_path / "profile"
    preferences = profile / ".config" / "chromium" / "Default" / "Preferences"
    preferences.parent.mkdir(parents=True)
    preferences.write_text("{}", encoding="utf-8")
    downloads = tmp_path / "downloads"
    downloads.mkdir()

    session = BrowserSession(name="Browser")
    session.id = SESSION_ID
    session.downloads_path = str(downloads)
    session.downloads_own_mount = False

    expected_uid, expected_gid = manager._runtime_user()
    assert manager._ensure_session_writable(session, str(profile)) == (
        expected_uid,
        expected_gid,
    )

    # Chromium (running as the container user) can now write its profile. A
    # root-owned profile made it exit with
    # "chrome_crashpad_handler: --database is required".
    assert os.stat(profile).st_uid == expected_uid
    assert os.stat(preferences).st_uid == expected_uid
    assert os.stat(downloads).st_uid == expected_uid
