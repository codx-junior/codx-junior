"""
Chat search never fails on a chat stamped by the browser.

``ChatSearcher._parse_timestamp`` was a copy of the one in ``chat_manager`` and
carried the same defect: a timezone-aware value (``...Z``, what
``Date.toISOString()`` sends) was returned as-is and compared against the naive
``from_date``/``to_date`` window, raising
``can't compare offset-naive and offset-aware datetimes``.
"""
from codx.junior.chat_searcher import ChatSearcher
from codx.junior.db import Chat

BROWSER_TS = "2026-01-01T10:00:00.000Z"


def test_a_browser_timestamp_is_parsed_as_a_naive_local_datetime():
    parsed = ChatSearcher._parse_timestamp(BROWSER_TS)
    assert parsed.tzinfo is None
    assert ChatSearcher._parse_timestamp("not a date") == ChatSearcher._parse_timestamp(None)


def test_chat_search_filters_a_browser_timestamp_without_raising():
    """The date window used to raise on any chat holding an aware value."""
    searcher = ChatSearcher()
    chats = [
        Chat(id="chat-1", name="screenshot edit", updated_at=BROWSER_TS),
        Chat(id="chat-2", name="screenshot old", updated_at="2020-01-01T00:00:00Z"),
    ]
    result = searcher.search(
        chats=chats,
        query="screenshot",
        from_date="2025-12-31T00:00:00",
        to_date="2026-12-31T00:00:00",
    )
    assert [row["chat"]["id"] for row in result["results"]] == ["chat-1"]
