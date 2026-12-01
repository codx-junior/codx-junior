"""
A chat that holds BOTH naive and timezone-aware timestamps never breaks a merge.

Reproduced bug (editing a picture of a just-sent message):

    PUT /api/chats/message -> 500
    {"detail": "Failed to update message: can't compare offset-naive and
                offset-aware datetimes"}

Mechanism: the browser creates the message of a turn and stamps
``updated_at``/``created_at`` with ``Date.toISOString()``
(``2026-01-01T10:00:00.000Z``, i.e. timezone-AWARE). ``save_chat`` persists it
verbatim. The server then stamps the re-saved message with
``datetime.now().isoformat()`` (naive). The next ``_merge_message_lists``
compares ``_parse_timestamp(aware)`` with ``_parse_timestamp(naive)`` and Python
refuses to compare the two, so the whole message write fails and the edited
picture is lost.

The fix normalises every parsed timestamp to the naive LOCAL wall clock — the
format the rest of the codebase persists with ``datetime.now()`` — so the two
families can always be compared and ordering stays correct.
"""
from datetime import datetime, timezone

import pytest

from codx.junior.chat_manager import ChatManager, _parse_timestamp
from codx.junior.db import Chat, Message
from codx.junior.settings import CODXJuniorSettings

# What ``new Date().toISOString()`` sends from the client.
BROWSER_TS = "2026-01-01T10:00:00.000Z"
# What the server persists with ``datetime.now().isoformat()``.
SERVER_TS = "2026-01-01T10:00:00"


def _same_instant_as_utc_marker(naive_local: str) -> str:
    """The SAME instant as *naive_local* (local wall clock), written with a ``Z``.

    Built from the runtime timezone so the expectation never depends on where
    the suite runs.
    """
    aware = datetime.fromisoformat(naive_local).astimezone(timezone.utc)
    return aware.isoformat().replace("+00:00", "Z")


class _EventManager:
    def __init__(self):
        self.messages = []

    def message_event(self, chat=None, message=None, **kwargs):
        self.messages.append(message)

    def __getattr__(self, name):
        def _noop(*args, **kwargs):
            return None

        return _noop


@pytest.fixture
def manager(tmp_path):
    root = tmp_path / "project"
    (root / ".codx").mkdir(parents=True, exist_ok=True)
    settings = CODXJuniorSettings(
        project_id="p1",
        project_name="project",
        abs_project_path=str(root),
        codx_path=str(root / ".codx"),
        task_workspace_isolation=False,
    )
    return ChatManager(settings=settings, event_manager=_EventManager())


def test_a_browser_timestamp_is_parsed_as_a_naive_local_datetime():
    parsed = _parse_timestamp(BROWSER_TS)
    assert parsed.tzinfo is None
    assert parsed.utcoffset() is None
    # The same instant written with and without the UTC marker must match.
    assert parsed == _parse_timestamp(_same_instant_as_utc_marker(SERVER_TS))
    assert parsed == _parse_timestamp(SERVER_TS)


def test_naive_and_aware_timestamps_can_be_compared():
    """The exact comparison that used to raise TypeError."""
    aware = _parse_timestamp(BROWSER_TS)
    naive = _parse_timestamp(SERVER_TS)
    assert isinstance(aware >= naive, bool)
    assert isinstance(naive < aware, bool)


def test_an_unparseable_timestamp_is_naive_too():
    assert _parse_timestamp(None).tzinfo is None
    assert _parse_timestamp("") == datetime.min
    assert _parse_timestamp("not a date") == datetime.min


def test_a_message_with_a_browser_timestamp_does_not_break_the_next_merge(manager):
    """Editing an image of a just-sent message re-saves it through this merge."""
    stored_message = Message(
        doc_id="m-1",
        role="user",
        content="see",
        created_at=BROWSER_TS,
        updated_at=BROWSER_TS,
    )
    manager.save_chat(chat=Chat(id="chat-1", name="chat", messages=[stored_message]))
    stored = manager.find_by_id(chat_id="chat-1")
    assert stored.messages[0].updated_at == BROWSER_TS

    # Exactly what the client sends when the image editor is applied: the whole
    # message, re-saved through update_message (server stamps a naive value).
    payload = {**stored.messages[0].model_dump(), "content": "see (edited)"}
    manager.update_message(chat=stored, message=Message(**payload))

    reloaded = manager.find_by_id(chat_id="chat-1")
    assert len(reloaded.messages) == 1, "the message was replaced, never duplicated"
    assert reloaded.messages[0].content == "see (edited)"


def test_the_newest_version_still_wins_across_the_two_formats():
    stored = Message(doc_id="m-1", role="user", content="old", updated_at=BROWSER_TS)
    newer = Message(
        doc_id="m-1",
        role="user",
        content="new",
        updated_at=_same_instant_as_utc_marker("2026-01-01T11:00:00"),
    )
    older = Message(
        doc_id="m-1",
        role="user",
        content="stale",
        updated_at=_same_instant_as_utc_marker("2026-01-01T09:00:00"),
    )

    merged = ChatManager._merge_message_lists(
        stored_messages=[stored], incoming_messages=[newer]
    )
    assert merged[0].content == "new", "an aware stored value must not block a newer write"

    merged = ChatManager._merge_message_lists(
        stored_messages=[newer], incoming_messages=[older]
    )
    assert merged[0].content == "new", "an older incoming message never regresses"
