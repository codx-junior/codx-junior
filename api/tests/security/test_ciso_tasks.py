"""Tests for ``GET /api/ciso/tasks`` — the work items created from findings.

The CISO screen creates real project chats (a remediation task, or a review
conversation with the ``ciso`` profile) and the security view must be able to
list and reopen them. The listing is derived from the chat store, so these
tests use a chat-manager stub and exercise both the pure helper and the HTTP
endpoint (the route needs the codx_path session and an authenticated caller).

Covered:
    * remediation tasks and ciso reviews are listed, unrelated chats are not;
    * a chat is recognised by its ``ciso`` tag, by its ``ciso`` profile and by
      the ``CISO`` board (records created before the tag convention);
    * ``kind`` separates tasks from reviews and ``counts`` matches the list;
    * the scan id of a task is read from its description;
    * the ``query`` filter matches name, tag, file and scan id;
    * newest first, and the ``limit`` bounds the payload.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import os
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

API_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if API_ROOT not in sys.path:  # pragma: no cover - direct script execution
    sys.path.insert(0, API_ROOT)

from codx.junior.api import ciso  # noqa: E402
from codx.junior.api.ciso import (  # noqa: E402
    is_ciso_work_item,
    list_work_items,
    work_item_payload,
)
from codx.junior.db import Chat  # noqa: E402
from codx.junior.security.user_management import get_authenticated_user  # noqa: E402


def _task_chat(chat_id: str, name: str, updated_at: str, **kwargs) -> Chat:
    """A remediation task as the findings panel creates it."""
    # ``POST /api/chats/tasks`` stores remediation cards with mode="chat" on a
    # kanban board; only the tags/board identify them. Keep the fixture honest.
    defaults = dict(
        id=chat_id,
        name=name,
        mode="chat",
        board="kanban",
        column="tasks",
        status="todo",
        priority="high",
        tags=["security", "ciso"],
        description=(
            "# CISO findings to fix\n\n- Scan: `scan-abc123`\n- Selected findings: **2**"
        ),
        file_list=["api/auth/login.py"],
        updated_at=updated_at,
        created_at=updated_at,
    )
    defaults.update(kwargs)
    return Chat(**defaults)


def _review_chat(chat_id: str, name: str, updated_at: str, **kwargs) -> Chat:
    """A conversation opened with the ciso profile."""
    defaults = dict(
        id=chat_id,
        name=name,
        mode="chat",
        board="CISO",
        column="Review",
        tags=["ciso", "security", "review"],
        profiles=["ciso"],
        description="Conversation with the CISO profile about findings and rule quality.",
        updated_at=updated_at,
        created_at=updated_at,
    )
    defaults.update(kwargs)
    return Chat(**defaults)


class FakeChatManager:
    """Only what ``list_work_items`` needs: the chat list."""

    def __init__(self, chats) -> None:
        self.chats = list(chats)
        self.calls = []

    def list_chats(self, include_archived: bool = False):
        self.calls.append({"include_archived": include_archived})
        return list(self.chats)


class FakeSession:
    def __init__(self, chat_manager, task_manager=None) -> None:
        self.chat_manager = chat_manager
        self.task_manager = task_manager
        self.settings = None

    def get_chat_manager(self):
        return self.chat_manager

    def get_task_manager(self):
        if self.task_manager is None:
            raise AssertionError("this test does not provide a task manager")
        return self.task_manager


def _client(session) -> TestClient:
    app = FastAPI()
    app.include_router(ciso.router)
    app.dependency_overrides[get_authenticated_user] = lambda: None

    @app.middleware("http")
    async def attach_session(request, call_next):
        request.state.codx_junior_session = session
        return await call_next(request)

    return TestClient(app)


@pytest.fixture()
def chat_manager() -> FakeChatManager:
    return FakeChatManager(
        [
            _task_chat("task-1", "CISO: fix 2 findings", "2024-05-02T10:00:00"),
            _review_chat("review-1", "CISO review · abc123", "2024-05-03T09:00:00"),
            # Same tag, other profile signal: created before the tag existed.
            Chat(
                id="review-legacy",
                name="CISO security review",
                mode="chat",
                board="CISO",
                column="Review",
                updated_at="2024-05-01T08:00:00",
                created_at="2024-05-01T08:00:00",
            ),
            # Unrelated work: never on the CISO tasks tab.
            Chat(
                id="task-other",
                name="Fix login timeout",
                mode="task",
                board="kanban",
                column="tasks",
                tags=["bug"],
                updated_at="2024-05-04T10:00:00",
                created_at="2024-05-04T10:00:00",
            ),
        ]
    )


def test_lists_only_work_items_generated_from_findings(chat_manager):
    payload = list_work_items(chat_manager)
    assert [item["id"] for item in payload["items"]] == [
        "review-1",
        "task-1",
        "review-legacy",
    ]
    assert payload["total"] == 3
    assert payload["counts"] == {"task": 1, "review": 2}


def test_kind_filter_separates_remediation_tasks_from_reviews(chat_manager):
    tasks = list_work_items(chat_manager, kind="task")
    assert [item["id"] for item in tasks["items"]] == ["task-1"]
    assert tasks["counts"] == {"task": 1, "review": 0}

    reviews = list_work_items(chat_manager, kind="review")
    assert [item["id"] for item in reviews["items"]] == ["review-1", "review-legacy"]

    # An unknown kind must never hide everything silently.
    assert list_work_items(chat_manager, kind="nonsense")["total"] == 3


def test_task_payload_carries_the_scan_and_the_files(chat_manager):
    item = next(
        entry for entry in list_work_items(chat_manager)["items"] if entry["id"] == "task-1"
    )
    assert item["scan_id"] == "scan-abc123"
    assert item["files"] == ["api/auth/login.py"]
    assert item["board"] == "kanban"
    assert item["column"] == "tasks"
    assert item["status"] == "todo"
    assert item["priority"] == "high"
    assert item["kind"] == "task"
    assert "ciso" in item["tags"]


def test_query_filter_matches_name_tag_file_and_scan(chat_manager):
    assert [i["id"] for i in list_work_items(chat_manager, query="login.py")["items"]] == [
        "task-1"
    ]
    assert [i["id"] for i in list_work_items(chat_manager, query="scan-abc123")["items"]] == [
        "task-1"
    ]
    assert [i["id"] for i in list_work_items(chat_manager, query="review")["items"]] == [
        "review-1",
        "review-legacy",
    ]
    assert list_work_items(chat_manager, query="nothing-matches")["items"] == []


def test_limit_bounds_the_payload_but_not_the_total(chat_manager):
    payload = list_work_items(chat_manager, limit=1)
    assert len(payload["items"]) == 1
    assert payload["total"] == 3


def test_payload_handles_a_chat_without_ciso_metadata():
    # A conversation without the review markers is a card: the only CISO chats
    # that open a review are the ones POST /api/ciso/chat stamps (CISO board).
    payload = work_item_payload(Chat(id="plain", name="Plain chat", mode="chat"))
    assert payload["kind"] == "task"
    assert payload["scan_id"] == ""

    review = work_item_payload(
        Chat(id="legacy", name="CISO review", mode="chat", board="CISO", column="Review")
    )
    assert review["kind"] == "review"


def test_remediation_card_created_as_chat_is_a_task():
    """A real card (mode=chat, kanban board, security+ciso tags) is a task."""
    card = Chat(
        id="card-real",
        name="CISO: fix 2 finding(s) from Working tree + untracked",
        mode="chat",
        board="kanban",
        column="tasks",
        tags=["security", "ciso"],
        description="Scan: `scan-20261201-101100-abc123`",
    )
    assert is_ciso_work_item(card) is True
    payload = work_item_payload(card)
    assert payload["kind"] == "task"
    assert payload["scan_id"] == "scan-20261201-101100-abc123"

    manager = FakeChatManager([card])
    fix_tasks = list_work_items(manager, kind="task")
    assert [item["id"] for item in fix_tasks["items"]] == ["card-real"]
    assert fix_tasks["counts"] == {"task": 1, "review": 0}


def test_endpoint_returns_the_items_and_passes_archived_flag(chat_manager):
    client = _client(FakeSession(chat_manager))
    response = client.get("/ciso/tasks?include_archived=1")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["counts"] == {"task": 1, "review": 2}
    assert [item["id"] for item in body["items"]] == [
        "review-1",
        "task-1",
        "review-legacy",
    ]
    assert chat_manager.calls == [{"include_archived": True}]


def test_endpoint_filters_by_kind_over_http(chat_manager):
    client = _client(FakeSession(chat_manager))
    body = client.get("/ciso/tasks?kind=task&limit=10").json()
    assert [item["id"] for item in body["items"]] == ["task-1"]
    assert body["total"] == 1


# ---------------------------------------------------------------------------
# POST /api/ciso/tasks — create a remediation task from findings
# ---------------------------------------------------------------------------
class RecordingTaskManager:
    """Stands in for ``TaskManager``: records the call and stores the card."""

    def __init__(self, chat_manager) -> None:
        self.chat_manager = chat_manager
        self.calls = []

    def create_task(self, **kwargs):
        self.calls.append(kwargs)
        card = Chat(
            id=f"created-{len(self.calls)}",
            name=kwargs.get("name", ""),
            description=kwargs.get("description", ""),
            mode="chat",
            board=kwargs.get("board") or "kanban",
            column=kwargs.get("column") or "tasks",
            priority=kwargs.get("priority"),
            tags=list(kwargs.get("tags") or []),
            profiles=list(kwargs.get("profiles") or []),
            file_list=list(kwargs.get("files") or []),
        )
        self.chat_manager.chats.append(card)
        return card


@pytest.fixture()
def started_turns(monkeypatch):
    """Record the background turns the CISO endpoints start."""
    turns = []

    def _start(session, chat):
        turns.append(getattr(chat, "id", ""))

    monkeypatch.setattr(ciso, "_start_turn_in_background", _start)
    return turns


def _task_payload(**kwargs):
    payload = {
        "name": "CISO: fix 2 finding(s) from Working tree",
        "description": "# CISO findings to fix\n\n- Scan: `scan-abc123`",
        "scan_id": "scan-abc123",
        "priority": "high",
        "files": ["api/auth/login.py"],
        "tags": ["security", "ciso"],
    }
    payload.update(kwargs)
    return payload


def test_task_endpoint_always_stamps_the_codx_junior_profile(chat_manager, started_turns):
    manager = RecordingTaskManager(chat_manager)
    client = _client(FakeSession(chat_manager, manager))

    response = client.post("/ciso/tasks", json=_task_payload(profiles=["ciso"]))

    assert response.status_code == 201
    body = response.json()
    assert body["chat"]["profiles"] == ["codx-junior", "ciso"]
    assert body["profiles"] == ["codx-junior", "ciso"]
    created = manager.calls[0]
    # The harness profile is stamped without the caller having to ask for it.
    assert created["profiles"][0] == "codx-junior"
    assert created["tags"] == ["security", "ciso"]
    assert created["board"] == "kanban"
    assert created["column"] == "tasks"
    assert created["priority"] == "high"
    assert created["files"] == ["api/auth/login.py"]
    assert created["name"].startswith("CISO: fix")
    assert "Scan: `scan-abc123`" in created["description"]


def test_task_endpoint_starts_the_first_turn_immediately(chat_manager, started_turns):
    manager = RecordingTaskManager(chat_manager)
    client = _client(FakeSession(chat_manager, manager))

    body = client.post("/ciso/tasks", json=_task_payload()).json()

    assert body["started"] is True
    assert started_turns == [body["chat"]["id"]]


def test_task_endpoint_can_be_created_without_starting(chat_manager, started_turns):
    manager = RecordingTaskManager(chat_manager)
    client = _client(FakeSession(chat_manager, manager))

    body = client.post("/ciso/tasks", json=_task_payload(auto_start=False)).json()

    assert body["started"] is False
    assert started_turns == []
    assert manager.calls[0]["profiles"] == ["codx-junior"]


def test_task_endpoint_requires_name_and_description(chat_manager, started_turns):
    manager = RecordingTaskManager(chat_manager)
    client = _client(FakeSession(chat_manager, manager))

    response = client.post("/ciso/tasks", json={"name": "", "description": ""})

    assert response.status_code == 422
    assert "description" in response.json()["detail"]
    assert manager.calls == []
    assert started_turns == []


def test_the_created_task_is_a_ciso_work_item_on_the_tasks_tab(chat_manager, started_turns):
    manager = RecordingTaskManager(chat_manager)
    client = _client(FakeSession(chat_manager, manager))
    client.post("/ciso/tasks", json=_task_payload())
    client.post("/ciso/tasks", json=_task_payload(auto_start=False))

    items = client.get("/ciso/tasks?kind=task").json()["items"]
    ids = [item["id"] for item in items]
    assert "created-1" in ids and "created-2" in ids
    created = next(item for item in items if item["id"] == "created-1")
    assert created["kind"] == "task"
    assert created["scan_id"] == "scan-abc123"
    assert created["profiles"] == ["codx-junior"]
