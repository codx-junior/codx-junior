"""Web IDE readiness: never expose a live view that answers 502.

A LinuxServer web IDE (code-server, VSCodium Web) chowns its whole bundled
application on the first boot (``lsiown -R /app/<app>``).  On a slow disk that
takes longer than the readiness budget, and while it runs the container has no
listener: the public ``/computer/<id>/`` route is registered by Traefik anyway,
so the iframe received a proxy error page (the "Cloudflare error" the user
reported).  Two behaviours keep that from happening:

* ``live_ready`` is False until the application answers, so the client renders
  the "preparing" state instead of embedding the route;
* reading the session promotes it to running once the port answers, which is
  what the web IDE status line promises: the container is kept and the IDE opens
  by itself, no retry needed.
"""

import socket
import urllib.error
from unittest.mock import Mock

import pytest

from codx.junior.browser.docker_browser_manager import DockerBrowserManager
from codx.junior.browser.model import BrowserSession

SESSION_ID = "59cce0ff-2f5a-4144-90a3-80048c39a4c5"


def _manager(tmp_path):
    return DockerBrowserManager(
        str(tmp_path),
        traefik_domain="dev.example.test",
        project_id="project-1",
        project_root_path=str(tmp_path),
        project_name="my-project",
    )


def _web_session(**kwargs):
    session = BrowserSession(
        id=SESSION_ID,
        name="vscodium",
        kind="linux",
        image="lscr.io/linuxserver/vscodium-web:latest",
        image_provider="linuxserver",
        live_view="web",
        live_port=8000,
        container_name="computer_59cce0ff",
        status="running",
        vnc_path=f"/computer/{SESSION_ID}/",
        vnc_url=f"http://dev.example.test/computer/{SESSION_ID}/",
    )
    for key, value in kwargs.items():
        setattr(session, key, value)
    return session


def test_live_ready_defaults_to_unknown():
    """A session that never went through a web readiness wait is not "ready"."""
    assert _web_session().live_ready is None


def test_web_app_serving_is_false_while_the_port_is_closed(tmp_path, monkeypatch):
    manager = _manager(tmp_path)

    def refuse(*args, **kwargs):
        raise ConnectionRefusedError("connection refused")

    monkeypatch.setattr(socket, "create_connection", refuse)
    assert manager._web_app_serving(_web_session()) is False


def test_web_app_serving_is_true_when_the_ide_answers(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    seen = {}

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def accept(address, timeout=None):
        seen["address"] = address
        return _Conn()

    monkeypatch.setattr(socket, "create_connection", accept)
    assert manager._web_app_serving(_web_session()) is True
    assert seen["address"] == ("computer_59cce0ff", 8000)


def test_refresh_keeps_a_preparing_ide_out_of_the_live_view(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    manager.save_session = Mock()
    session = _web_session(status_message="The IDE is still preparing its files…")
    monkeypatch.setattr(manager, "_web_app_serving", lambda _session: False)

    assert manager.refresh_web_app_readiness(session) is True
    assert session.live_ready is False
    manager.save_session.assert_called_once()


def test_refresh_promotes_the_session_once_the_ide_answers(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    manager.save_session = Mock()
    session = _web_session(
        status="starting",
        status_message="The machine is still preparing itself; retry the start…",
    )
    monkeypatch.setattr(manager, "_web_app_serving", lambda _session: True)

    assert manager.refresh_web_app_readiness(session) is True
    assert session.live_ready is True
    assert session.status == "running"
    assert session.status_message is None
    manager.save_session.assert_called_once_with(session)


def test_refresh_ignores_desktops_and_idles_on_a_ready_ide(tmp_path, monkeypatch):
    manager = _manager(tmp_path)
    manager.save_session = Mock()
    probe = Mock(return_value=True)
    monkeypatch.setattr(manager, "_web_app_serving", probe)

    desktop = _web_session(kind="linux", live_view="selkies")
    assert manager.refresh_web_app_readiness(desktop) is False
    assert probe.call_count == 0

    ready = _web_session(live_ready=True, status="running", status_message=None)
    assert manager.refresh_web_app_readiness(ready) is False
    assert probe.call_count == 0
    manager.save_session.assert_not_called()


def test_wait_for_web_ready_flags_not_ready_before_probing(tmp_path, monkeypatch):
    """The wait marks the session not-ready, so a failed start never looks ready."""
    manager = _manager(tmp_path)
    manager.save_session = Mock()
    session = _web_session()
    monkeypatch.setattr(manager, "_container_exists", lambda _name: True)

    def refuse(*args, **kwargs):
        # No probe may leave the process: a host DNS search domain or an
        # ``http_proxy`` would answer for a container name that cannot exist.
        raise urllib.error.URLError("name resolution failed")

    monkeypatch.setattr("urllib.request.urlopen", refuse)

    with pytest.raises(TimeoutError):
        manager._wait_for_web_ready(session, "computer_59cce0ff", timeout=0.2)

    assert session.live_ready is False


def test_the_web_ide_message_does_not_ask_for_a_retry(tmp_path):
    """A web IDE is promoted by the API, so its status line must not say "retry".

    The card renders only ``status_message``: it used to hardcode a second hint
    ("the web IDE unpacks its own files on the first start ..."), so the reason
    for the wait moved into this string.  Asking for a manual retry contradicted
    both that explanation and ``refresh_web_app_readiness``.
    """
    message = _manager(tmp_path)._preparing_message(_web_session())

    assert "preparing itself" in message
    assert "unpacks its own files" in message
    assert "kept" in message
    assert "by itself" in message
    assert "retry the start" not in message


def test_a_desktop_or_a_vm_still_asks_for_the_retry(tmp_path):
    """Nothing promotes a desktop/VM on its own: there the retry is real."""
    manager = _manager(tmp_path)

    assert "retry the start" in manager._preparing_message(
        _web_session(live_view="selkies")
    )
    assert "retry the start" in manager._preparing_message(
        _web_session(kind="windows", live_view=None)
    )
