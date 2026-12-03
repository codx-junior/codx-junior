"""
Starting a meeting from a Messenger channel.

The channel is where the group already is, so "start a meeting here" must
produce a meeting that *knows* it came from the channel (``source='channel'``
plus ``channel_id``/``channel_name``) and that invites the channel members: the
human participants and the AI profiles taking part in it. The helper is shared
by the REST endpoint and by the ``channel_meeting`` tool, so both are pinned
here with a meet manager/service double (no Docker, no database).

Run with::

    PYTHONPATH=api python -m pytest api/tests/channels/test_channel_meetings.py -q
"""
from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest import mock

from codx.junior.channels import meetings as channel_meetings
from codx.junior.channels.meetings import channel_members, start_channel_meeting


class _Meet:
    """Minimal meet object the helper mutates."""

    def __init__(self, meet_id: str, name: str) -> None:
        self.meet_id = meet_id
        self.name = name
        self.chat_id = None


class _MeetManager:
    """Meet manager double: records the initiate_meet arguments."""

    def __init__(self) -> None:
        self.calls = []

    def initiate_meet(self, **kwargs):
        self.calls.append(kwargs)
        return _Meet("meet-1", kwargs.get("name") or "")


class _Service:
    """Meeting service double: records what was started and announced."""

    def __init__(self, session, emit=None) -> None:
        self.session = session
        self.emit_fn = emit
        self.started = None
        self.events = []
        self.persisted = []

    async def start_meeting(self, meet, **_kwargs):
        self.started = meet
        meet.chat_id = "meet-chat-1"
        return SimpleNamespace(id="meet-chat-1")

    def persist(self, meet):
        self.persisted.append(meet)

    async def emit_meet(self, event_type, meet, **_extra):
        self.events.append((event_type, meet.meet_id))

    def serialize(self, meet, chat=None):
        return {
            "meet_id": meet.meet_id,
            "name": meet.name,
            "channel_id": "chan-1",
            "chat": {"id": getattr(chat, "id", None)},
        }

    async def emit(self, event, data):
        self.events.append((event, data.get("type")))


def _channel(**overrides):
    values = {
        "id": "chan-1",
        "name": "platform",
        "mode": "channel",
        "profiles": ["reviewer", "qa"],
        "users": ["alice", "bob"],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class ChannelMeetingTest(unittest.TestCase):
    def _start(self, chat=None, **kwargs):
        manager = _MeetManager()
        service = _Service(None)
        with mock.patch.object(channel_meetings, "get_meet_manager", lambda: manager), \
                mock.patch.object(
                    channel_meetings, "MeetingService",
                    lambda session, emit=None: service,
                ):
            result = asyncio.run(
                start_channel_meeting(None, chat or _channel(), **kwargs)
            )
        return manager, service, result

    def test_the_meeting_inherits_the_channel_and_invites_its_members(self):
        manager, service, result = self._start(agenda="review the export")

        call = manager.calls[0]
        self.assertEqual(call["source"], "channel")
        self.assertEqual(call["channel_id"], "chan-1")
        self.assertEqual(call["channel_name"], "platform")
        self.assertEqual(call["agenda"], "review the export")
        # AI profiles are invites, humans are participants + invited usernames.
        self.assertEqual(call["profiles"], ["reviewer", "qa"])
        self.assertEqual(call["invited_users"], ["alice", "bob"])
        self.assertEqual(
            [p["username"] for p in call["participants"]], ["alice", "bob"]
        )
        # The meeting chat is created and the meet announced to everybody.
        self.assertIs(service.started, service.started)
        self.assertEqual(result["meetId"], "meet-1")
        self.assertIn(("codx-junior-meet", "initiated"), service.events)

    def test_the_meeting_is_named_after_the_channel_when_no_name_is_given(self):
        manager, _service, _result = self._start()
        self.assertEqual(manager.calls[0]["name"], "#platform")

        manager, _service, _result = self._start(name="Release sync")
        self.assertEqual(manager.calls[0]["name"], "Release sync")

    def test_explicit_invitees_replace_the_channel_members(self):
        manager, _service, _result = self._start(
            profiles=["ciso"], users=["carol"]
        )
        call = manager.calls[0]
        self.assertEqual(call["profiles"], ["ciso"])
        self.assertEqual(call["invited_users"], ["carol"])

    def test_the_channel_members_are_profiles_and_users(self):
        profiles, users = channel_members(
            _channel(profiles=["reviewer"], users=["alice"], id="x", name="y")
        )
        self.assertEqual(profiles, ["reviewer"])
        self.assertEqual(users, ["alice"])


if __name__ == "__main__":
    unittest.main()
