"""The background restart must await the async manager coroutine.

``BrowserManager.restart_session`` is ``async``.  The background helper used
``asyncio.to_thread`` on it, which only produced the coroutine object: the
restart never ran and the session card stayed on "Restarting the machine…"
forever (the machine was never started).  This test pins the awaited call.
"""

import asyncio

from codx.junior.api.browser import _restart_session_in_background
from codx.junior.browser.model import BrowserSession


class _FakeManager:
    """Minimal manager exposing the coroutine the endpoint awaits."""

    def __init__(self, session):
        self.session = session
        self.calls = []

    async def restart_session(self, session_id):
        self.calls.append(("restart", session_id))
        self.session.status = "running"
        self.session.status_message = "Machine ready"
        return self.session

    async def warm_runtime(self, session):
        self.calls.append(("warm", session.id))

    def get_session(self, session_id):
        return self.session

    def save_session(self, session):
        self.calls.append(("save", session.id))


def test_the_background_restart_awaits_the_manager():
    session = BrowserSession(name="vscodium", kind="linux", live_view="web")
    session.id = "59cce0ff-2f5a-4144-90a3-80048c39a4c5"
    session.status = "starting"
    session.status_message = "Restarting the machine…"
    manager = _FakeManager(session)

    restarted = asyncio.run(
        _restart_session_in_background(manager, session, settings=None)
    )

    assert restarted is session
    assert manager.calls[0] == ("restart", session.id)
    assert ("warm", session.id) in manager.calls
    assert session.status == "running"


def test_a_remote_restart_is_not_mistaken_for_a_failure():
    """Even without a runtime to warm, the record is returned and reported."""
    session = BrowserSession(name="remote", kind="remote")
    session.id = "12345678-aaaa-bbbb-cccc-ddddeeeeffff"
    manager = _FakeManager(session)

    restarted = asyncio.run(
        _restart_session_in_background(manager, session, settings=None)
    )

    assert restarted is session
    assert manager.calls[0][0] == "restart"
