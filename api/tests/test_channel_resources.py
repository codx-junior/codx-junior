"""
Channels keep a summary and a set of pinned resources next to their messages.

A channel is a Messenger conversation: a ``Chat`` with ``mode='channel'``. This
suite pins the contract the channel section (UI), the REST API
(``/api/channels``) and the assistant tools share:

* a resource can be pinned and unlinked, survives a save/load round trip and
  the same ``(kind, target)`` never duplicates;
* the summary is generated automatically and a summary written by the
  assistant/user is NOT silently replaced by the generated one;
* the ``channel_resources`` / ``channel_summary`` tools resolve the current
  channel and write through the same manager.

Run with::

    PYTHONPATH=api python -m pytest api/tests/test_channel_resources.py -q
"""
from __future__ import annotations

import os
import tempfile
import unittest
from types import SimpleNamespace

from codx.junior.channels.manager import ChannelError, ChannelManager
from codx.junior.channels.model import ChannelResource, normalize_kind
from codx.junior.chat_manager import ChatManager
from codx.junior.db import Chat, Message, coerce_channel_resources
from codx.junior.tools.channel_tools import channel_resources, channel_summary


class _Events:
    """Event manager double: every event is a no-op."""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class _Session:
    """Minimal project session exposing what the tools resolve."""

    def __init__(self, chat_manager, settings):
        self._chat_manager = chat_manager
        self.settings = settings

    def get_chat_manager(self):
        return self._chat_manager


def _channel(chat_id: str = "chan", name: str = "platform") -> Chat:
    """A channel chat with two members and two human messages."""
    now = "2026-12-02T10:00:00"
    return Chat(
        id=chat_id,
        name=name,
        mode="channel",
        board="messenger",
        column="tasks",
        users=["alice", "bob"],
        profiles=["reviewer"],
        created_at=now,
        updated_at=now,
        messages=[
            Message(
                doc_id="m1",
                role="user",
                user="alice",
                content="We need the invoices export reviewed",
                created_at=now,
                updated_at=now,
                done=True,
            ),
            Message(
                doc_id="m2",
                role="user",
                user="bob",
                content="I will link the spec",
                created_at=now,
                updated_at=now,
                done=True,
            ),
        ],
    )


class ChannelManagerTest(unittest.TestCase):
    """The summary and the pinned resources of a channel."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.codx = os.path.join(self.tmp.name, ".codx")
        os.makedirs(os.path.join(self.codx, "tasks", "kanban", "tasks"))
        self.old_index = os.environ.get("CODX_JUNIOR_CHAT_INDEX")
        os.environ["CODX_JUNIOR_CHAT_INDEX"] = "off"
        self.addCleanup(self._restore_index)
        self.settings = SimpleNamespace(
            codx_path=self.codx, project_id="p-test", project_name="p-test"
        )
        self.chat_manager = ChatManager(settings=self.settings, event_manager=_Events())
        self.manager = ChannelManager(self.chat_manager, settings=self.settings)
        self.chat = self.chat_manager.save_chat(chat=_channel())

    def _restore_index(self) -> None:
        if self.old_index is None:
            os.environ.pop("CODX_JUNIOR_CHAT_INDEX", None)
        else:
            os.environ["CODX_JUNIOR_CHAT_INDEX"] = self.old_index

    # ── resources ────────────────────────────────────────────────────────
    def test_a_pinned_resource_survives_a_save_and_load_round_trip(self):
        self.manager.link(self.chat, "file", "./docs/spec.md", added_by="alice")
        self.manager.link(self.chat, "meet", "meet-42", title="Daily", added_by="alice")

        persisted = self.chat_manager.find_by_id("chan")
        self.assertEqual(
            [(item.kind, item.target) for item in persisted.linked_resources],
            [("file", "./docs/spec.md"), ("meet", "meet-42")],
        )
        self.assertEqual(persisted.linked_resources[1].title, "Daily")
        self.assertEqual(persisted.linked_resources[1].added_by, "alice")

    def test_pinning_the_same_resource_twice_renames_it_instead_of_duplicating(self):
        first = self.manager.link(self.chat, "url", "codx.local/roadmap")
        second = self.manager.link(self.chat, "link", "codx.local/roadmap", title="Roadmap")

        self.assertEqual(first.id, second.id)
        self.assertEqual(len(self.manager.resources(self.chat)), 1)
        # The kind alias is canonicalized and the bare host gets a scheme.
        self.assertEqual(second.kind, "url")
        self.assertEqual(second.target, "https://codx.local/roadmap")
        self.assertEqual(second.title, "Roadmap")

    def test_unlinking_removes_only_that_resource(self):
        keep = self.manager.link(self.chat, "chat", "other-chat")
        drop = self.manager.link(self.chat, "calendar", "event-7")

        self.manager.unlink(self.chat, drop.id)

        remaining = [item.id for item in self.manager.resources(self.chat)]
        self.assertEqual(remaining, [keep.id])
        with self.assertRaises(ChannelError):
            self.manager.unlink(self.chat, drop.id)

    def test_an_unknown_kind_is_refused_with_the_accepted_list(self):
        with self.assertRaises(ChannelError) as error:
            self.manager.link(self.chat, "pizza", "margherita")
        message = str(error.exception)
        self.assertIn("Unknown resource kind", message)
        self.assertIn("calendar", message)
        # Nothing half-pinned.
        self.assertEqual(self.manager.resources(self.chat), [])

    def test_an_empty_target_is_refused(self):
        with self.assertRaises(ChannelError):
            self.manager.link(self.chat, "file", "   ")

    def test_a_malformed_pinned_resource_does_not_break_the_chat(self):
        resources = coerce_channel_resources(
            [{"kind": "link", "target": "codx.local"}, "garbage", {"kind": "meet"}]
        )
        self.assertEqual(len(resources), 2)
        self.assertIsInstance(resources[0], ChannelResource)
        self.assertEqual(resources[0].kind, "url")
        # A raw dict never reaches model_dump (it would emit serializer noise).
        chat = Chat(id="c", linked_resources=[{"kind": "file", "target": "a.py"}])
        self.assertEqual(chat.model_dump()["linked_resources"][0]["target"], "a.py")

    # ── a stale snapshot never discards the section ──────────────────────
    def test_a_pin_made_mid_turn_survives_the_next_save_of_a_stale_snapshot(self):
        # The assistant loads the conversation when its turn starts...
        stale = self.chat_manager.find_by_id("chan")
        self.assertFalse(stale.channel_updated_at)
        # ...the user pins a task meanwhile...
        self.manager.link(self.chat, "task", "9247c5a6", added_by="alice")
        # ...and the turn saves its own document (it also edits metadata).
        stale.description = "edited by the agent"
        self.chat_manager.save_chat(chat=stale)

        persisted = self.chat_manager.find_by_id("chan")
        self.assertEqual(
            [(item.kind, item.target) for item in persisted.linked_resources],
            [("task", "9247c5a6")],
        )
        # Only the channel section is protected: the rest of the document is
        # the one that was saved.
        self.assertEqual(persisted.description, "edited by the agent")

    def test_an_unpin_made_mid_turn_survives_the_next_save_of_a_stale_snapshot(self):
        first = self.manager.link(self.chat, "task", "aaaa")
        self.manager.link(self.chat, "task", "bbbb")
        stale = self.chat_manager.find_by_id("chan")

        self.manager.unlink(self.chat, first.id)
        self.chat_manager.save_chat(chat=stale)

        persisted = self.chat_manager.find_by_id("chan")
        self.assertEqual([item.target for item in persisted.linked_resources], ["bbbb"])

    def test_a_summary_written_mid_turn_is_not_reverted_by_a_stale_save(self):
        stale = self.chat_manager.find_by_id("chan")

        self.manager.set_summary(self.chat, "- decision: export in CSV", source="user")
        self.chat_manager.save_chat(chat=stale)

        persisted = self.chat_manager.find_by_id("chan")
        self.assertEqual(persisted.summary, "- decision: export in CSV")
        self.assertEqual(persisted.summary_source, "user")

    def test_every_channel_write_stamps_the_section_watermark(self):
        self.assertFalse(self.chat.channel_updated_at)

        self.manager.link(self.chat, "url", "codx.local/roadmap")

        first = self.chat_manager.find_by_id("chan").channel_updated_at
        self.assertTrue(first)
        self.manager.set_summary(self.chat, "- keep it short")
        self.assertGreater(
            self.chat_manager.find_by_id("chan").channel_updated_at, first
        )

    # ── summary ──────────────────────────────────────────────────────────
    def test_the_automatic_summary_describes_the_channel_and_its_resources(self):
        self.manager.link(self.chat, "file", "docs/spec.md")

        summary = self.manager.payload(self.chat)["summary"]

        self.assertEqual(summary["source"], "auto")
        self.assertEqual(summary["stats"]["messages"], 2)
        self.assertEqual(summary["stats"]["participants"], 3)
        self.assertIn("#platform", summary["text"])
        self.assertIn("alice", summary["text"])
        self.assertIn("spec.md (file)", summary["text"])

    def test_a_written_summary_is_not_replaced_by_the_automatic_one(self):
        self.manager.set_summary(self.chat, "- decision: export in CSV", source="ai")

        payload = self.manager.payload(self.chat)

        self.assertEqual(payload["summary"]["source"], "ai")
        self.assertEqual(payload["summary"]["text"], "- decision: export in CSV")
        # A forced refresh (the explicit user action) does replace it.
        refreshed = self.manager.refresh(self.chat, force=True)
        self.assertEqual(refreshed["source"], "auto")
        self.assertIn("#platform", refreshed["text"])

    def test_an_old_written_summary_is_reported_as_stale(self):
        self.manager.set_summary(self.chat, "old news", source="ai")
        # The conversation moves on after the summary was written.
        stored = self.chat_manager.find_by_id("chan")
        stored.messages.append(
            Message(
                doc_id="m3",
                role="user",
                user="alice",
                content="new decision",
                created_at="2026-12-03T09:00:00",
                updated_at="2026-12-03T09:00:00",
                done=True,
            )
        )
        stored.summary_updated_at = "2026-12-02T11:00:00"
        self.chat_manager.save_chat(chat=stored)

        summary = ChannelManager(self.chat_manager).summary(self.chat_manager.find_by_id("chan"))

        self.assertTrue(summary["stale"])
        self.assertEqual(summary["text"], "old news")

    def test_the_payload_lists_the_kinds_the_client_can_offer(self):
        payload = self.manager.payload(self.chat)
        kinds = [entry["kind"] for entry in payload["kinds"]]
        self.assertIn("file", kinds)
        self.assertIn("meet", kinds)
        self.assertIn("computer", kinds)
        self.assertEqual(payload["is_channel"], True)
        self.assertEqual(normalize_kind("Coworking"), "computer")

    # ── tools ────────────────────────────────────────────────────────────
    def test_the_resource_tool_pins_and_lists_on_the_current_channel(self):
        session = _Session(self.chat_manager, self.settings)

        linked = channel_resources(
            action="link",
            kind="file",
            target="src/main.py",
            session=session,
            settings=self.settings,
            chat_id="chan",
        )
        self.assertIn("main.py", linked.user_response)
        self.assertIn("src/main.py", str(linked))

        listed = channel_resources(
            action="list", session=session, settings=self.settings, chat_id="chan"
        )
        # ToolResponse.__str__ is the LLM payload: the label is in the JSON.
        self.assertIn('"label": "main.py"', str(listed))
        self.assertEqual(len(self.chat_manager.find_by_id("chan").linked_resources), 1)

    def test_the_summary_tool_writes_the_summary_the_channel_shows(self):
        session = _Session(self.chat_manager, self.settings)

        result = channel_summary(
            action="set",
            text="- the export is reviewed by Bob",
            session=session,
            settings=self.settings,
            chat_id="chan",
        )
        self.assertIn("updated", result.user_response)

        payload = ChannelManager(self.chat_manager).payload(
            self.chat_manager.find_by_id("chan"), refresh=False
        )
        self.assertEqual(payload["summary"]["text"], "- the export is reviewed by Bob")
        self.assertEqual(payload["summary"]["source"], "ai")

    def test_a_tool_without_a_channel_explains_what_it_needs(self):
        # No project session at all: the tool says what it cannot reach.
        unreachable = channel_resources(action="list", session=None, settings=None)
        # The human line lives in ``user_response`` (``str()`` is the LLM JSON).
        self.assertIn("cannot reach the channels", unreachable.user_response)
        # A project, but no channel named and nothing injected: ask for one.
        unnamed = channel_resources(
            action="list",
            session=_Session(self.chat_manager, self.settings),
            settings=self.settings,
        )
        self.assertIn("name it", unnamed.user_response)

if __name__ == "__main__":
    unittest.main()
