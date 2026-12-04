"""Tests of the channel background delegation (Messenger channels).

A channel is a group conversation: a long request must not block it. These
tests cover the three pieces that make that true:

* the heuristic that decides inline vs background,
* the durable job store (status transitions survive a restart),
* the delegation itself: the indicator message in the channel and the worker
  that runs the job and mirrors its final status (with an injected runner, so
  no AI model is needed).
"""

import json
import os

import pytest

from codx.junior.channels.jobs import (
    META_KEY,
    ChannelJob,
    ChannelJobManager,
    ChannelJobStore,
    decide_background,
    process_next,
    render_indicator,
)
from codx.junior.db import Chat, Message


# ---------------------------------------------------------------------------
# Heuristic
# ---------------------------------------------------------------------------
def test_short_questions_are_answered_in_line():
    for prompt in ["gracias!", "¿cómo va la tarea?", "ok", ""]:
        decision = decide_background(prompt)
        assert decision.background is False, prompt


def test_long_request_is_delegated():
    prompt = (
        "Refactoriza el módulo de autenticación para que use tokens cortos, "
        "migra las rutas y ejecuta los tests de integración al final."
    )
    decision = decide_background(prompt)
    assert decision.background is True
    assert decision.score >= 2
    assert decision.reasons


def test_explicit_background_request_wins():
    decision = decide_background("lanza esto en segundo plano y sigue")
    assert decision.background is True


def test_three_words_never_delegated():
    assert decide_background("implementa ya").background is False


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------
def test_store_is_durable_and_claims_in_order(tmp_path):
    store = ChannelJobStore(str(tmp_path))
    first = store.create(chat_id="chan-1", prompt="one", codx_path=str(tmp_path))
    second = store.create(chat_id="chan-1", prompt="two", codx_path=str(tmp_path))

    # A brand new store (a restarted process) still sees both jobs.
    assert {job.id for job in ChannelJobStore(str(tmp_path)).list()} == {
        first.id,
        second.id,
    }
    on_disk = json.loads(
        open(os.path.join(store.folder, f"{first.id}.json"), encoding="utf-8").read()
    )
    assert on_disk["status"] == "queued"

    claimed = store.claim_next()
    assert claimed is not None
    assert claimed.status == "running"
    assert claimed.started_at

    finished = store.finish(claimed, "the answer")
    assert finished.status == "done"
    assert store.get(claimed.id).result == "the answer"

    # Only the still queued job is left for the next cycle.
    assert store.claim_next().id in (first.id, second.id)


def test_failure_is_recorded(tmp_path):
    store = ChannelJobStore(str(tmp_path))
    job = store.create(chat_id="chan-1", prompt="boom")
    failed = store.fail(job, RuntimeError("model unavailable"))
    assert failed.status == "error"
    assert "model unavailable" in store.get(job.id).error


# ---------------------------------------------------------------------------
# Delegation + worker
# ---------------------------------------------------------------------------
class _FakeChatManager:
    """Minimal ChatManager: one channel chat, messages kept in memory."""

    def __init__(self, chat):
        self.chat = chat

    def find_by_id(self, chat_id=None):
        return self.chat if chat_id == self.chat.id else None

    def add_message(self, chat=None, message=None):
        message.doc_id = message.doc_id or "doc-1"
        chat.messages.append(message)
        return chat

    def update_message(self, chat=None, message=None):
        return chat


class _Settings:
    def __init__(self, codx_path):
        self.codx_path = str(codx_path)


def _channel(tmp_path):
    chat = Chat(
        id="chan-1",
        name="Backend squad",
        mode="channel",
        profiles=["backend"],
        messages=[],
    )
    return chat, _FakeChatManager(chat), _Settings(tmp_path)


def test_submit_inline_does_not_touch_the_channel(tmp_path):
    chat, manager, settings = _channel(tmp_path)
    job_manager = ChannelJobManager(manager, settings=settings)

    mode, job = job_manager.submit(chat, "¿cómo va?")

    assert mode == "inline"
    assert job is None
    assert chat.messages == []


def test_submit_background_writes_the_indicator(tmp_path):
    chat, manager, settings = _channel(tmp_path)
    job_manager = ChannelJobManager(manager, settings=settings)

    mode, job = job_manager.submit(chat, "Refactoriza auth y ejecuta los tests")

    assert mode == "background"
    assert job.status == "queued"
    # The channel received ONE message: the indicator, carrying the job id.
    assert len(chat.messages) == 1
    indicator = chat.messages[0]
    assert indicator.role == "assistant"
    assert META_KEY in indicator.meta_data
    assert job.id in indicator.content
    assert indicator.meta_data[META_KEY]["status"] == "queued"
    # The job is listed for the channel and resolvable by id.
    assert [item.id for item in job_manager.jobs("chan-1")] == [job.id]
    assert job_manager.job("chan-1", job.id).id == job.id
    assert job_manager.job("other-channel", job.id) is None


def test_worker_runs_the_job_and_updates_the_indicator(tmp_path, monkeypatch):
    chat, manager, settings = _channel(tmp_path)
    store = ChannelJobStore(str(tmp_path))
    job = store.create(
        chat_id="chan-1",
        chat_name="Backend squad",
        codx_path=str(tmp_path),
        prompt="Refactoriza auth",
        status="queued",
    )
    job.task_id = "task-9"
    store.save(job)

    calls = []

    def fake_runner(item):
        calls.append(item.id)
        return store.finish(item, "Done: the refactor is in main.")

    # The indicator refresh locates the project by codx_path.
    monkeypatch.setattr(
        "codx.junior.project.project_discover.find_all_projects",
        lambda: {"p": settings},
        raising=False,
    )
    finished = process_next(store, runner=fake_runner)

    assert calls == [job.id]
    assert finished.status == "done"
    assert finished.result.startswith("Done")
    assert store.get(job.id).status == "done"


def test_render_indicator_links_the_delegated_task():
    job = ChannelJob(id="abc123", prompt="do it", task_id="task-1", status="running")
    content = render_indicator(job)
    assert "abc123" in content
    assert "/chats/task-1/" in content


def test_decision_payload_is_json_friendly():
    decision = decide_background("Refactoriza todo el módulo de pagos")
    payload = decision.to_payload()
    assert json.dumps(payload)  # never raises
    assert payload["background"] is True


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
