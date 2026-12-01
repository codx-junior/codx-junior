"""
Tests for the recovery worker that must ALWAYS end up running after a restart.

An application restart (or a crash) leaves the durable turn records on disk and
the API is expected to restart every one of those turns. Two things used to
break that promise:

* the single-instance election ran once at startup: when the previous process
  still held the lock (the real log line was *"already owned by another API
  worker; this process will not sweep"*), the new process stayed WITHOUT a
  sweeper forever, so not a single interrupted turn was restarted;
* a resume that failed with attempts left was written as a TERMINAL failure, so
  the turn never restarted again either (*"turn '…' failed: LLM model not
  found"*, attempt 1/3).

Run with::

    cd api && pytest tests/chat/test_turn_recovery_takeover.py -q
"""

import os
import time
from types import SimpleNamespace

import codx.junior.chat.turn_recovery as turn_recovery
import codx.junior.utils.single_instance as single_instance
from codx.junior.chat.turn_recovery import ChatTurnRecovery, RecoveryElection
from codx.junior.chat.turn_store import (
    STATUS_CANCELLED,
    STATUS_QUEUED,
    get_turn_store,
)


def _chat(chat_id="chat-1"):
    return SimpleNamespace(id=chat_id, owner_project_id="project-1")


def _wait(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class _FakeWorker:
    """Stand-in for :class:`ChatTurnRecovery`: no threads, no sweeps."""

    created = []

    def __init__(self, *args, **kwargs):
        self.stop_event = kwargs.get("stop_event")
        self._instance_lock = None
        self.running = False
        _FakeWorker.created.append(self)

    def start(self):
        self.running = True
        return self

    def stop(self):
        self.running = False


def test_standby_takes_over_when_the_previous_owner_is_gone(monkeypatch):
    """A restart race must not leave the process without a sweeper."""
    calls = {"n": 0}
    handle = object()

    def fake_acquire(name):
        calls["n"] += 1
        # First election loses (previous process still holds the lock), the
        # retry wins once that process is really gone.
        return None if calls["n"] <= 2 else handle

    monkeypatch.setattr(single_instance, "acquire_single_instance", fake_acquire)
    monkeypatch.setattr(turn_recovery, "ChatTurnRecovery", _FakeWorker)
    monkeypatch.setattr(turn_recovery, "_WORKER", None)
    _FakeWorker.created.clear()

    election = RecoveryElection(retry_seconds=0.1)
    try:
        election.start()
        assert election.worker is None, "the standby must not steal a live lock"
        assert _wait(lambda: election.worker is not None), "the standby never took over"
        worker = election.worker
        assert worker.running is True
        assert worker._instance_lock is handle
        assert turn_recovery.get_turn_recovery() is worker
    finally:
        election.stop()

    assert election.worker is None
    assert worker.running is False


def test_start_turn_recovery_keeps_trying_after_a_restart_race(monkeypatch):
    """`start_turn_recovery` must recover the sweep it lost at boot."""
    calls = {"n": 0}

    def fake_acquire(name):
        calls["n"] += 1
        # The startup election can only lose while the other process lives.
        return None if calls["n"] <= 2 else object()

    monkeypatch.setattr(single_instance, "acquire_single_instance", fake_acquire)
    monkeypatch.setattr(turn_recovery, "ChatTurnRecovery", _FakeWorker)
    monkeypatch.setattr(turn_recovery, "_WORKER", None)
    monkeypatch.setattr(turn_recovery, "_ELECTION", None)
    _FakeWorker.created.clear()

    try:
        # Race: another process still owns the sweep at startup.
        assert turn_recovery.start_turn_recovery() is None
        assert _wait(lambda: turn_recovery.get_turn_recovery() is not None), (
            "the process never installed a recovery sweeper"
        )
    finally:
        turn_recovery.stop_turn_recovery()

    assert turn_recovery.get_turn_recovery() is None


def _run_failing_turn(
    store,
    record,
    monkeypatch,
    worker,
    message="model temporarily unavailable",
):
    """Run one resume attempt that fails, the way the sweeper runs it."""
    monkeypatch.setattr(store, "is_owned", lambda turn_id: True)
    monkeypatch.setattr(worker, "_repair_chat", lambda *args, **kwargs: None)

    def boom(*args, **kwargs):
        raise RuntimeError(message)

    monkeypatch.setattr(worker, "_execute", boom)
    worker._run_in_thread(SimpleNamespace(codx_path=store.codx_path), store, record)


def test_a_failed_resume_is_requeued_while_attempts_remain(tmp_path, monkeypatch):
    """One failed attempt is not the end: the next sweep restarts the turn."""
    codx_path = str(tmp_path)
    store = get_turn_store(codx_path)
    record = store.begin(_chat("chat-retry"))
    assert record is not None
    store.mark_running(record)
    record.attempts = 1
    store.save(record)

    worker = ChatTurnRecovery(interval_seconds=60)
    events = []
    monkeypatch.setattr(worker, "_audit", lambda rec, event, **kw: events.append(event))

    _run_failing_turn(store, record, monkeypatch, worker)

    latest = store.load(record.turn_id)
    assert latest is not None, "a retryable failure must keep the turn record"
    assert latest.status == STATUS_QUEUED, "the next sweep must pick it up again"
    assert "model temporarily unavailable" in (latest.error or "")
    assert "turn_retry_scheduled" in events

    store.finalize(latest, STATUS_CANCELLED, error="test cleanup")


def test_a_failed_resume_fails_the_turn_at_the_attempt_bound(tmp_path, monkeypatch):
    """The retry loop is bounded: the last attempt is terminal."""
    codx_path = str(tmp_path)
    store = get_turn_store(codx_path)
    record = store.begin(_chat("chat-terminal"))
    assert record is not None
    store.mark_running(record)
    record.attempts = record.max_attempts
    store.save(record)

    worker = ChatTurnRecovery(interval_seconds=60)
    events = []
    monkeypatch.setattr(worker, "_audit", lambda rec, event, **kw: events.append(event))

    _run_failing_turn(store, record, monkeypatch, worker)

    assert "turn_retry_scheduled" not in events
    assert "turn_failed" in events
    assert record.turn_id not in {item.turn_id for item in store.list_active()}


def test_a_non_retryable_failure_is_not_retried(tmp_path, monkeypatch):
    """A 401 / missing model fails once: no attempt budget is burned on it."""
    codx_path = str(tmp_path)
    store = get_turn_store(codx_path)
    record = store.begin(_chat("chat-401"))
    assert record is not None
    store.mark_running(record)
    record.attempts = 1
    store.save(record)

    worker = ChatTurnRecovery(interval_seconds=60)
    events = []
    monkeypatch.setattr(worker, "_audit", lambda rec, event, **kw: events.append(event))

    _run_failing_turn(
        store,
        record,
        monkeypatch,
        worker,
        message="Error code: 401 - {'message': 'Authentication Fails'}",
    )

    assert "turn_retry_scheduled" not in events, (
        "a terminal provider error must not be re-queued"
    )
    assert "turn_failed" in events
    assert record.turn_id not in {item.turn_id for item in store.list_active()}, (
        "the turn must be closed instead of staying 'processing'"
    )


def test_the_error_classifier_separates_transient_from_terminal():
    """Only the failures no retry can fix are terminal."""
    from codx.junior.chat.turn_errors import explain_terminal_error, is_terminal_error

    assert is_terminal_error("LLM model not found: ")
    assert is_terminal_error("Error code: 401 - Authentication Fails")
    assert is_terminal_error("invalid_api_key")
    assert not is_terminal_error("model temporarily unavailable")
    assert not is_terminal_error("Connection reset by peer")
    assert not is_terminal_error(None)
    assert "API key" in explain_terminal_error("401 Authentication Fails")
    assert "model" in explain_terminal_error("LLM model not found: ")


def test_orphan_lock_files_are_pruned(tmp_path):
    """Finalization leaves the lock file behind: the sweep cleans it up."""
    store = get_turn_store(str(tmp_path))
    live = store.begin(_chat("chat-live"))
    assert live is not None
    done = store.begin(_chat("chat-done"))
    assert done is not None
    store.finalize(done, STATUS_CANCELLED, error="test cleanup")

    orphan = os.path.join(store.directory, "00000000-0000-4000-8000-00000000dead.lock")
    with open(orphan, "w", encoding="utf-8"):
        pass
    old = time.time() - 3600
    os.utime(orphan, (old, old))
    os.utime(store.lock_path(done.turn_id), (old, old))

    assert store.prune_orphan_locks() == 2
    assert not os.path.exists(orphan)
    assert not os.path.exists(store.lock_path(done.turn_id))
    assert os.path.exists(store.lock_path(live.turn_id)), "a live turn keeps its lock"

    store.finalize(live, STATUS_CANCELLED, error="test cleanup")
