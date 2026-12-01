"""
Tests for the "Restarting turn…" notice.

A turn interrupted by an application restart is RESUMED by the API (see
``turn_recovery``), so the user must be told what is happening with
info/warning colours — never with an error:

* the notice carries ``type="notification"`` (routes the socket event) AND
  ``level`` (the severity the client paints),
* the repaired message says the turn is restarted automatically and is tagged
  ``meta_data.interrupted`` so the transcript renders it as a warning.

Run with::

    cd api && pytest tests/chat/test_turn_restart_notice.py -q
"""

from types import SimpleNamespace

from codx.junior.chat.turn_recovery import ChatTurnRecovery
from codx.junior.chat.turn_store import (
    INTERRUPTED_ERROR,
    INTERRUPTED_NOTE,
    STATUS_CANCELLED,
    get_turn_store,
)


def _chat(chat_id="chat-1"):
    return SimpleNamespace(id=chat_id, owner_project_id="project-1")


def test_interrupted_text_announces_the_automatic_restart():
    """The wording says the API restarts the turn — it is not a failure."""
    note = INTERRUPTED_NOTE.lower()
    assert "interrupted" in note
    assert "restarting the turn automatically" in note
    assert "restarted automatically" in INTERRUPTED_ERROR.lower()


def test_notification_carries_the_severity_level(tmp_path, monkeypatch):
    """`level` is what the client paints; `type` keeps routing the event."""
    recorded = {}

    class FakeEventManager:
        def __init__(self, codx_path=None):
            recorded["codx_path"] = codx_path

        def send_notification(self, **kwargs):
            recorded.update(kwargs)

    import codx.junior.events.event_manager as event_manager

    monkeypatch.setattr(event_manager, "EventManager", FakeEventManager)

    store = get_turn_store(str(tmp_path))
    record = store.begin(_chat())
    assert record is not None

    worker = ChatTurnRecovery(interval_seconds=60)
    worker._notify(record, "Restarting turn…", level="warning")

    assert recorded["type"] == "notification"  # socket routing
    assert recorded["level"] == "warning"  # info/warning colours, no error
    assert recorded["text"] == "Restarting turn…"
    assert recorded["chat"] == {"id": "chat-1"}

    store.finalize(record, STATUS_CANCELLED, error="test cleanup")


def test_resuming_an_interrupted_turn_announces_the_restart(tmp_path, monkeypatch):
    """The resume path informs the user before re-running the turn."""
    codx_path = str(tmp_path)
    store = get_turn_store(codx_path)
    record = store.begin(_chat())
    assert record is not None
    store.mark_running(record)

    notices = []
    worker = ChatTurnRecovery(interval_seconds=60)
    monkeypatch.setattr(
        worker,
        "_notify",
        lambda *args, **kwargs: notices.append((args[1], kwargs.get("level"))),
    )
    monkeypatch.setattr(worker, "_repair_chat", lambda *args, **kwargs: None)
    monkeypatch.setattr(worker, "_audit", lambda *args, **kwargs: None)
    # Never touch a model: the execution is out of scope here.
    monkeypatch.setattr(worker, "_run_in_thread", lambda *args, **kwargs: None)
    # Simulate the previous process being gone: the lock is free, the record is
    # orphaned, and the heartbeat is fresh (restart, not stall).
    monkeypatch.setattr(store, "is_owned", lambda turn_id: False)
    monkeypatch.setattr(store, "is_stale", lambda *args, **kwargs: False)
    monkeypatch.setattr(store, "claim", lambda item: True)

    settings = SimpleNamespace(codx_path=codx_path, project_id="project-1")
    outcome = worker._recover_record(settings, store, record)

    assert outcome == "recovered"
    assert notices, "the user must be told the turn is being restarted"
    text, level = notices[0]
    assert "Restarting turn" in text
    assert level == "warning"

    store.finalize(record, STATUS_CANCELLED, error="test cleanup")
