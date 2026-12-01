"""Regression tests: a partial card write must merge into the PERSISTED card.

Every ``project_manager`` write path (``update_task``, ``request_help`` /
comment, ``request_changes``) used to write back a stale in-memory copy of the
card in full, so a call silently reverted the fields it did not send: a
``wake_at``-only update dropped the previous move (column/status/progress) and
the following move dropped the ``wake_at``.

Run with::

    PYTHONPATH=api python -m pytest api/tests/chat/test_chat_manager_merge.py -q
"""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from codx.junior.chat_manager import ChatManager
from codx.junior.db import Chat, Message
from codx.junior.tools.project_manager_tools import _append_comment


class _Events:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def _chat(chat_id: str, name: str, content: str, user: str = "alice") -> Chat:
    now = "2026-11-21T10:00:00"
    return Chat(
        id=chat_id,
        name=name,
        description=f"about {name}",
        board="kanban",
        column="tasks",
        mode="task",
        users=[user],
        created_at=now,
        updated_at=now,
        messages=[
            Message(
                doc_id="m1",
                role="user",
                user=user,
                content=content,
                created_at=now,
                updated_at=now,
                done=True,
            )
        ],
    )


class ChatManagerMergeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.codx = os.path.join(self.tmp.name, ".codx")
        self.tasks = os.path.join(self.codx, "tasks", "kanban", "tasks")
        os.makedirs(self.tasks)
        self.old_mode = os.environ.get("CODX_JUNIOR_CHAT_INDEX")
        # The tree scan is the ambiguous path the fix has to disambiguate, so
        # the index (a write-through O(1) lookup) is not used here.
        os.environ["CODX_JUNIOR_CHAT_INDEX"] = "off"
        self.addCleanup(self._restore_mode)
        self.manager = ChatManager(
            settings=SimpleNamespace(
                codx_path=self.codx, project_id="p-test", project_name="p-test"
            ),
            event_manager=_Events(),
        )

    def _restore_mode(self) -> None:
        if self.old_mode is None:
            os.environ.pop("CODX_JUNIOR_CHAT_INDEX", None)
        else:
            os.environ["CODX_JUNIOR_CHAT_INDEX"] = self.old_mode

    def _save(self, chat: Chat) -> Chat:
        return self.manager.save_chat(chat=chat)

    def test_partial_update_keeps_the_fields_it_does_not_send(self):
        self._save(_chat("a", "Alpha", "first"))
        stale = self.manager.find_by_id("a")

        # A move made from a fresh read.
        moved = self.manager.find_by_id("a")
        self.manager.update_chat_metadata(
            chat=moved,
            metadata={"column": "doing", "status": "doing", "progress": 40},
        )

        # The wake_at-only call carrying the STALE snapshot: the exact shape
        # that used to revert the move.
        self.manager.update_chat_metadata(
            chat=stale, metadata={"wake_at": "2026-12-05T09:00:00"}
        )

        persisted = self.manager.find_by_id("a")
        self.assertEqual(persisted.column, "doing")
        self.assertEqual(persisted.status, "doing")
        self.assertEqual(persisted.progress, 40)
        self.assertEqual(str(persisted.wake_at), "2026-12-05T09:00:00")

    def test_comment_after_a_move_keeps_the_move(self):
        self._save(_chat("a", "Alpha", "first"))
        stale = self.manager.find_by_id("a")

        moved = self.manager.find_by_id("a")
        self.manager.update_chat_metadata(
            chat=moved, metadata={"column": "review", "status": "doing"}
        )

        message = _append_comment(
            chat_manager=self.manager,
            chat=stale,
            content="evidence: pytest passed",
            role="user",
            profiles=None,
            files=None,
            username="alice",
        )
        self.assertEqual(message.content, "evidence: pytest passed")

        persisted = self.manager.find_by_id("a")
        self.assertEqual(persisted.column, "review")
        self.assertEqual(persisted.status, "doing")
        self.assertEqual(len(persisted.messages), 2)
        self.assertEqual(persisted.messages[-1].content, "evidence: pytest passed")

    def test_duplicate_card_file_newest_copy_wins(self):
        chat = self._save(_chat("a", "Alpha", "first"))

        # Leftover of an interrupted move: a copy in the previous column folder
        # holding the OLD column, written before the live card.
        legacy_dir = os.path.join(self.codx, "tasks", "kanban", "backlog")
        os.makedirs(legacy_dir, exist_ok=True)
        legacy_path = os.path.join(legacy_dir, os.path.basename(chat.file_path))
        with open(chat.file_path, encoding="utf-8") as handle:
            document = json.load(handle)
        document["column"] = "backlog"
        with open(legacy_path, "w", encoding="utf-8") as handle:
            json.dump(document, handle)
        os.utime(legacy_path, (1, 1))

        found = self.manager.find_by_id("a")
        self.assertIsNotNone(found)
        self.assertEqual(found.column, "tasks")
        self.assertEqual(found.file_path, chat.file_path)


if __name__ == "__main__":
    unittest.main()
