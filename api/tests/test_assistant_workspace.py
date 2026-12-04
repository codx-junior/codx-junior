"""Tests of the voice assistant's workspace tool.

The tool is the bridge between a spoken turn and the project/task services. The
tests pin the contract: compact workspace facts, delegated task operations,
UI intents for "open ..." and a clear refusal when switching project would
detach an active voice call.
"""

import json
from types import SimpleNamespace

import pytest

import importlib

workspace = importlib.import_module("codx.junior.tools.assistant_workspace")


class FakeSettings:
    def __init__(self, project_id="p1", name="Payments"):
        self.project_id = project_id
        self.project_name = name
        self.codx_path = f"/tmp/{project_id}/.codx"
        self.abs_project_path = f"/tmp/{project_id}"


def fake_task(task_id="t1", name="Fix login", column="doing", board="kanban"):
    return SimpleNamespace(
        id=task_id,
        name=name,
        column=column,
        board=board,
        status="in-progress",
        updated_at="2026-12-01T08:00:00",
        priority="high",
        is_template=False,
        pending_count=0,
        task_process_state="",
        task_process_error=None,
    )


@pytest.fixture
def settings():
    return FakeSettings()


#: Summary the harness session service returns for a task created by voice.
HARNESS_SESSION = {
    "session_id": "h9",
    "name": "Fix login",
    "board": "Harness",
    "column": "Working",
    "status": "doing",
    "phase": "running",
}


@pytest.fixture
def harness_sessions(monkeypatch):
    """Create every voice task through the harness service (the real path).

    Patches :func:`codx.junior.tools.assistant_workspace._harness_session`, the
    only seam between the voice tool and ``HarnessSessionService``, and records
    what the tool asked the harness to create.
    """
    calls = []

    def fake_harness_session(project, *, name="", description="", profiles=None):
        calls.append(
            {
                "project": project,
                "name": name,
                "description": description,
                "profiles": profiles,
            }
        )
        return dict(HARNESS_SESSION, name=name or HARNESS_SESSION["name"])

    monkeypatch.setattr(workspace, "_harness_session", fake_harness_session)
    return calls


@pytest.mark.asyncio
async def test_overview_reports_projects_and_active_task_counts(monkeypatch, settings):
    other = FakeSettings("p2", "Website")
    monkeypatch.setattr(workspace, "_catalog", lambda *_args: {"p1": settings, "p2": other})
    monkeypatch.setattr(
        workspace, "_tasks", lambda _settings: [fake_task(), fake_task("t2", "Signup", "todo")]
    )
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: True)

    result = await workspace.assistant_workspace("overview", settings=settings)

    body = json.loads(result.llm_response)
    assert body["ok"] is True
    assert body["project_count"] == 2
    assert body["active_project"]["name"] == "Payments"
    assert body["active_tasks"]["total"] == 2
    assert body["active_tasks"]["by_column"]["doing"] == 1
    assert body["voice_call_active"] is True
    assert "2 project" in result.user_response


@pytest.mark.asyncio
async def test_project_status_resolves_a_project_by_name(monkeypatch, settings):
    website = FakeSettings("p2", "Website")
    monkeypatch.setattr(workspace, "_catalog", lambda *_args: {"p1": settings, "p2": website})
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [fake_task()])
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: False)

    result = await workspace.assistant_workspace(
        "project_status", project="Website", settings=settings
    )

    body = json.loads(result.llm_response)
    assert body["project"]["name"] == "Website"
    assert "Website: 1 task" in result.user_response


@pytest.mark.asyncio
async def test_create_task_is_a_harness_session(monkeypatch, settings, harness_sessions):
    """A task created by voice lands in the harness, not on a plain board."""

    async def fake_project_manager(**kwargs):
        raise AssertionError("a voice task must not create a plain board card")

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    result = await workspace.assistant_workspace(
        "create_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
    )

    assert harness_sessions[0]["project"] is settings
    assert harness_sessions[0]["name"] == "Fix login"
    assert harness_sessions[0]["description"] == "The login form times out after 30s."
    assert harness_sessions[0]["profiles"] == ["codx-junior"]

    body = json.loads(result.llm_response)
    assert body["status"] == "created"
    assert body["task"]["id"] == "h9"
    assert body["task"]["harness"] is True
    assert "harness view" in result.user_response


@pytest.mark.asyncio
async def test_create_task_honours_an_explicit_destination(
    monkeypatch, settings, harness_sessions
):
    """An explicit board/column/priority moves the created session there."""
    calls = []

    async def fake_project_manager(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(user_response="Moved", llm_response='{"ok": true}')

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    await workspace.assistant_workspace(
        "create_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
        board="Bugs",
        column="Backlog",
        priority="high",
    )

    assert harness_sessions[0]["project"] is settings
    assert calls[0]["action"] == "update_task"
    assert calls[0]["chat_id"] == "h9"
    assert calls[0]["settings"] is settings
    assert calls[0]["board"] == "Bugs"
    assert calls[0]["column"] == "Backlog"
    assert calls[0]["priority"] == "high"


@pytest.mark.asyncio
async def test_created_tasks_always_carry_the_codx_junior_profile(
    monkeypatch, settings, harness_sessions
):
    """A spoken turn delegates the work: the session runs the codx-junior profile."""

    async def fake_project_manager(**kwargs):
        return SimpleNamespace(user_response="✅ started", llm_response='{"ok": true}')

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    await workspace.assistant_workspace(
        "create_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
    )

    assert harness_sessions[0]["profiles"] == ["codx-junior"]


@pytest.mark.asyncio
async def test_extra_profiles_are_kept_after_codx_junior(
    monkeypatch, settings, harness_sessions
):
    async def fake_project_manager(**kwargs):
        return SimpleNamespace(user_response="Task created", llm_response='{"ok": true}')

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    await workspace.assistant_workspace(
        "create_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
        profiles=["@qa", "codx-junior"],
    )

    # codx-junior drives the background turn and is never duplicated.
    assert harness_sessions[0]["profiles"] == ["codx-junior", "qa"]


@pytest.mark.asyncio
async def test_start_task_creates_the_task_with_the_codx_junior_profile(
    monkeypatch, settings, harness_sessions
):
    calls = []

    async def fake_project_manager(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            user_response="✅ started", llm_response=json.dumps({"task": {"id": "h9"}})
        )

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    await workspace.assistant_workspace(
        "start_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
    )

    assert harness_sessions[0]["profiles"] == ["codx-junior"]
    assert [call["action"] for call in calls] == ["request_changes"]
    assert calls[0]["chat_id"] == "h9"


@pytest.mark.asyncio
async def test_update_task_does_not_invent_profiles(monkeypatch, settings):
    calls = []

    async def fake_project_manager(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(user_response="Moved", llm_response='{"ok": true}')

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [fake_task()])

    await workspace.assistant_workspace(
        "update_task", settings=settings, task="Fix login", status="review"
    )

    assert "profiles" not in calls[0]


@pytest.mark.asyncio
async def test_update_task_resolves_the_task_by_name(monkeypatch, settings):
    calls = []

    async def fake_project_manager(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(user_response="Moved", llm_response='{"ok": true}')

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [fake_task()])

    await workspace.assistant_workspace(
        "update_task",
        settings=settings,
        task="Fix login",
        status="review",
    )

    assert calls[0]["action"] == "update_task"
    assert calls[0]["chat_id"] == "t1"
    assert calls[0]["status"] == "review"


@pytest.mark.asyncio
async def test_open_task_emits_the_ui_intent(monkeypatch, settings):
    emitted = []
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [fake_task()])
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: True)
    monkeypatch.setattr(workspace, "_emit_ui", emitted.append)

    result = await workspace.assistant_workspace(
        "open_task", settings=settings, task="Fix login"
    )

    assert emitted[0]["action"] == "open_chat"
    assert emitted[0]["target"] == "t1"
    assert emitted[0]["project_id"] == "p1"
    assert json.loads(result.llm_response)["dispatched"] is True


@pytest.mark.asyncio
async def test_open_project_is_refused_during_a_call(monkeypatch, settings):
    emitted = []
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: True)
    monkeypatch.setattr(workspace, "_emit_ui", emitted.append)

    result = await workspace.assistant_workspace(
        "open_project",
        settings=settings,
        project="Payments",
    )

    body = json.loads(result.llm_response)
    assert body["ok"] is False
    assert body["reason"] == "voice_call_active"
    assert "end the call" in result.user_response.lower()
    assert emitted == []


@pytest.mark.asyncio
async def test_support_searches_the_bundled_docs(monkeypatch, tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "voice-conversation.md").write_text(
        "# Voice conversation\n\nBarge-in stops the assistant when the user talks.",
        encoding="utf-8",
    )
    monkeypatch.setattr(workspace, "DOCS_ROOTS", (str(docs),))

    result = await workspace.assistant_workspace(
        "support", query="barge-in interruption", settings=None
    )

    body = json.loads(result.llm_response)
    assert body["ok"] is True
    assert body["support"]["results"]
    assert "Barge-in" in body["support"]["results"][0]["snippet"]


@pytest.mark.asyncio
async def test_create_task_starts_the_task_immediately(
    monkeypatch, settings, harness_sessions
):
    """A spoken "create X" also runs X: the session carries codx-junior."""
    calls = []

    async def fake_project_manager(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            user_response="⏳ processing started in the background.",
            llm_response=json.dumps({"status": "queued", "task_id": "h9"}),
        )

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    result = await workspace.assistant_workspace(
        "create_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
    )

    # The session is created and its first turn is queued right away.
    assert [call["action"] for call in calls] == ["request_changes"]
    assert calls[0]["chat_id"] == "h9"
    assert calls[0]["wait"] is False

    body = json.loads(result.llm_response)
    assert body["started"] is True
    assert body["task_id"] == "h9"
    assert "Started in the background" in result.user_response


@pytest.mark.asyncio
async def test_create_task_survives_a_start_that_cannot_be_queued(
    monkeypatch, settings, harness_sessions
):
    """A failing start is reported, never raised: the call keeps going."""

    async def fake_project_manager(**kwargs):
        raise ValueError("task 'h9' not found")

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    result = await workspace.assistant_workspace(
        "create_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
    )

    body = json.loads(result.llm_response)
    assert body["started"] is False
    assert body["start_reason"] == "start_failed"
    assert "could not start it" in result.user_response


@pytest.mark.asyncio
async def test_start_task_does_not_start_a_created_task_twice(
    monkeypatch, settings, harness_sessions
):
    """`start_task` queues one turn: creating for it must not start the task."""
    calls = []

    async def fake_project_manager(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            user_response="✅ started",
            llm_response=json.dumps({"status": "created", "task": {"id": "h9"}}),
        )

    monkeypatch.setattr(workspace, "project_manager", fake_project_manager)
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])

    await workspace.assistant_workspace(
        "start_task",
        settings=settings,
        name="Fix login",
        description="The login form times out after 30s.",
    )

    assert [call["action"] for call in calls] == ["request_changes"]
