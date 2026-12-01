"""Regression tests for the ``project_manager`` write paths.

Both write actions of the tool (``_action_update_task`` and the comment append
used by ``request_help`` / ``request_changes``) must merge into the PERSISTED
card. Writing the caller's snapshot back in full reverted every field the call
did not send, so a partial update lost data: a ``wake_at``-only call undid a
move and a comment right after a move put the card back in its previous column.

Run with::

    PYTHONPATH=api python -m pytest api/tests/test_project_manager_tools.py -q
"""
from __future__ import annotations

import os
import tempfile
import unittest
from types import SimpleNamespace

from codx.junior.chat_manager import ChatManager
from codx.junior.db import Chat, Message
from codx.junior.tools.project_manager_tools import (
    _action_update_task,
    _append_comment,
)


class _Events:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


BOARD = "kanban"
COLUMNS = ("Backlog", "To Do", "Doing", "Review", "Done")


def _kanban() -> dict:
    return {
        "version": 0.1,
        "tags": {},
        "boards": {
            BOARD: {
                "title": BOARD,
                "columns": [{"title": column} for column in COLUMNS],
            }
        },
    }


def _card(chat_id: str) -> Chat:
    now = "2026-12-01T10:00:00"
    return Chat(
        id=chat_id,
        name="Card",
        description="card",
        board=BOARD,
        column="To Do",
        mode="task",
        users=["alice"],
        created_at=now,
        updated_at=now,
        messages=[
            Message(
                doc_id="m1",
                role="user",
                user="alice",
                content="go",
                created_at=now,
                updated_at=now,
                done=True,
            )
        ],
    )


def _update(manager: ChatManager, chat_id: str, **kwargs):
    """Call ``_action_update_task`` with the documented defaults."""
    params = dict(
        chat_manager=manager,
        event_manager=_Events(),
        chat_id=chat_id,
        board=None,
        column=None,
        sprints=None,
        sprint=None,
        status=None,
        priority=None,
        due_date=None,
        wake_at=None,
        progress=None,
        assignees=None,
        tags=None,
    )
    params.update(kwargs)
    return _action_update_task(**params)


class ProjectManagerWriteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.codx = os.path.join(self.tmp.name, ".codx")
        os.makedirs(os.path.join(self.codx, "tasks"), exist_ok=True)
        self.old_mode = os.environ.get("CODX_JUNIOR_CHAT_INDEX")
        os.environ["CODX_JUNIOR_CHAT_INDEX"] = "off"
        self.addCleanup(self._restore_mode)
        self.manager = ChatManager(
            settings=SimpleNamespace(
                codx_path=self.codx, project_id="p-test", project_name="p-test"
            ),
            event_manager=_Events(),
        )
        self.manager.save_kanban(kanban=_kanban())

    def _restore_mode(self) -> None:
        if self.old_mode is None:
            os.environ.pop("CODX_JUNIOR_CHAT_INDEX", None)
        else:
            os.environ["CODX_JUNIOR_CHAT_INDEX"] = self.old_mode

    def test_partial_update_keeps_the_fields_it_does_not_send(self):
        self.manager.save_chat(chat=_card("card-1"))
        _update(self.manager, "card-1", column="Doing", status="doing", progress=10)

        # A wake_at-only call: exactly the shape that used to revert the move.
        _update(self.manager, "card-1", wake_at="+2d")

        card = self.manager.find_by_id(chat_id="card-1")
        self.assertEqual("Doing", card.column)
        self.assertEqual("doing", card.status)
        self.assertEqual(10, card.progress)
        self.assertTrue(card.wake_at)

    def test_comment_after_a_move_keeps_the_move(self):
        self.manager.save_chat(chat=_card("card-2"))
        # A snapshot taken BEFORE the move, as a caller holding the card does.
        stale = self.manager.find_by_id(chat_id="card-2")
        self.assertEqual("To Do", stale.column)

        _update(self.manager, "card-2", column="Review")

        _append_comment(
            chat_manager=self.manager,
            chat=stale,
            content="moved to review",
            role="user",
            profiles=None,
            files=None,
            username="alice",
        )

        card = self.manager.find_by_id(chat_id="card-2")
        self.assertEqual("Review", card.column)
        self.assertEqual("moved to review", card.messages[-1].content)
        # The caller's snapshot is refreshed, so a later save cannot revert it.
        self.assertEqual("Review", stale.column)

    def test_unknown_column_is_rejected_and_changes_nothing(self):
        self.manager.save_chat(chat=_card("card-3"))

        with self.assertRaises(ValueError):
            _update(self.manager, "card-3", column="Nowhere")

        card = self.manager.find_by_id(chat_id="card-3")
        self.assertEqual("To Do", card.column)


if __name__ == "__main__":
    unittest.main()
