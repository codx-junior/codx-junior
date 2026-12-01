"""Tests for the cross-project task table read model.

The task table is the replacement of the removed Management view: latest tasks
of every board, with board + column columns and the owning team lead. These
tests exercise the projection, filters and pagination without a real project
(tasks are injected directly, which is exactly what the service caches).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from codx.junior.task_board import TaskBoardService, invalidate_task_cache


def fake_chat(
    chat_id,
    *,
    name=None,
    board="Board A",
    column="Todo",
    status="todo",
    priority="medium",
    sprints=None,
    updated_at=None,
    description="",
    due_date="",
    assignees=None,
):
    """Build the subset of ``Chat`` the table projection reads."""
    now = updated_at or datetime(2026, 1, 1, 10, 0, 0)
    return SimpleNamespace(
        id=chat_id,
        name=name or f"Task {chat_id}",
        description=description,
        board=board,
        column=column,
        status=status,
        priority=priority,
        due_date=due_date,
        progress=0,
        assignees=list(assignees or []),
        tags=[],
        mode="task",
        run_status=None,
        is_template=False,
        created_at=now,
        updated_at=now,
        sprints=sprints or [],
    )


@pytest.fixture()
def service():
    """Task board service with a single project and an injected board catalog."""
    svc = TaskBoardService(user=None)
    svc._projects = [SimpleNamespace(project_id="p1", project_name="Project One", codx_path="/tmp/p1")]
    svc._boards = {
        "p1": {
            "board a": {
                "title": "Board A",
                "columns": [{"title": "Todo"}, {"title": "Doing"}],
                "team_id": "team-1",
            }
        }
    }
    svc._company_teams = {
        "team-1": {
            "id": "team-1",
            "name": "Core",
            "lead_kind": "user",
            "lead_name": "alice",
        }
    }
    svc._project_teams = {}
    return svc


def test_projection_carries_board_column_and_team_lead(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])

    task = service._task_from_chat(fake_chat("t1"), project, boards)

    assert task["board"] == "Board A"
    assert task["board_id"] == "p1::Board A"
    assert task["column"] == "Todo"
    assert task["team_name"] == "Core"
    assert task["responsible"] == "alice"


def test_legacy_sprint_membership_is_shown_on_its_board(service):
    """Tasks from the removed sprint boards keep their board/column."""
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    chat = fake_chat("t2", board="", column="", status="doing", sprints=["Board A"])

    task = service._task_from_chat(chat, project, boards)

    assert task["board"] == "Board A"
    # No column on the old task: the status matches the "Doing" column.
    assert task["column"] == "Doing"


def test_tasks_are_paginated_newest_first_with_filters(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    now = datetime(2026, 1, 1, 10, 0, 0)
    candidates = [
        fake_chat("old", name="Old bug", updated_at=now),
        fake_chat("new", name="New feature", board="Board A", column="Doing", updated_at=now + timedelta(hours=1)),
        fake_chat("other", name="Other board", board="Board B", column="Backlog", updated_at=now + timedelta(hours=2)),
    ]
    service._tasks = [
        service._task_from_chat(chat, project, boards) for chat in candidates
    ]

    page = service.tasks(page=1, page_size=2)

    assert page.total == 3
    assert page.total_pages == 2
    assert [task.id for task in page.tasks] == ["other", "new"]

    filtered = service.tasks(board="Board A")
    assert filtered.total == 2
    assert [task.id for task in filtered.tasks] == ["new", "old"]

    searched = service.tasks(q="bug")
    assert searched.total == 1
    assert searched.tasks[0].id == "old"

    by_column = service.tasks(column="Backlog")
    assert by_column.total == 1
    assert by_column.tasks[0].column == "Backlog"


def test_closed_tasks_are_excluded_when_requested(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(fake_chat("open", status="todo"), project, boards),
        service._task_from_chat(fake_chat("done", status="done"), project, boards),
    ]

    assert service.tasks(include_done=True).total == 2
    assert service.tasks(include_done=False).total == 1
    assert service.tasks(include_done=False).tasks[0].id == "open"


def test_metrics_and_project_scope(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(fake_chat("todo", status="todo", priority="high"), project, boards),
        service._task_from_chat(fake_chat("done", status="done"), project, boards),
        service._task_from_chat(fake_chat("other", board="Board B"), {
            "id": "p2", "name": "Project Two", "color": "#000"
        }, {}),
    ]

    page = service.tasks(project_ids=["p1"])

    assert page.total == 2
    assert page.metrics.total == 2
    assert page.metrics.active == 1
    assert page.metrics.done == 1
    assert page.metrics.completion == 50
    assert page.metrics.unassigned == 2
    assert {task.id for task in page.tasks} == {"done", "todo"}


def test_date_range_filter_pages_the_general_task_review(service):
    """The Follow-up review can page a date-scoped, project-scoped result."""
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(
            fake_chat("old", updated_at=datetime(2026, 1, 1, 10, 0, 0)),
            project,
            boards,
        ),
        service._task_from_chat(
            fake_chat("middle", updated_at=datetime(2026, 1, 10, 10, 0, 0)),
            project,
            boards,
        ),
        service._task_from_chat(
            fake_chat("newer", updated_at=datetime(2026, 1, 12, 10, 0, 0)),
            project,
            boards,
        ),
        service._task_from_chat(
            fake_chat("new", updated_at=datetime(2026, 1, 20, 10, 0, 0)),
            project,
            boards,
        ),
    ]

    first = service.tasks(
        project_ids=["p1"],
        from_date="2026-01-05",
        to_date="2026-01-15",
        page=1,
        page_size=1,
    )
    second = service.tasks(
        project_ids=["p1"],
        from_date="2026-01-05",
        to_date="2026-01-15",
        page=2,
        page_size=1,
    )

    assert first.total == 2
    assert first.total_pages == 2
    assert first.page_size == 1
    assert first.has_next is True
    assert [task.id for task in first.tasks] == ["newer"]
    assert second.has_prev is True
    assert [task.id for task in second.tasks] == ["middle"]


def test_team_filter_uses_the_board_owner(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(fake_chat("t1"), project, boards),
    ]

    assert service.tasks(team_id="team-1").total == 1
    assert service.tasks(team_id="team-2").total == 0


def test_followup_projection_carries_latest_message_unread_process_and_age(service):
    """The Follow-up row needs activity, unread and error signals."""
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    now = datetime(2026, 1, 1, 10, 0, 0)
    chat = fake_chat("t1", updated_at=now)
    chat.task_latest_message = {
        "role": "assistant",
        "user": "analyst",
        "content": "The login fix is blocked by the token TTL.",
        "created_at": "2026-01-01T10:00:00",
        "done": True,
    }
    chat.task_unread_count = 3
    chat.task_process_state = "error"
    chat.task_process_error = "run status: stalled"
    chat.task_last_activity_at = (datetime.utcnow() - timedelta(days=10)).isoformat()

    task = service._task_from_chat(chat, project, boards)

    assert task["latest_message"]["content"].startswith("The login fix")
    assert task["unread_count"] == 3
    assert task["process_state"] == "error"
    assert task["process_error"] == "run status: stalled"
    assert task["is_old"] is True
    assert task["age_days"] >= 10


def test_children_inherit_the_parent_board_responsible(service):
    boards = {
        "parent": {
            "id": "parent-id",
            "title": "Parent",
            "columns": [],
            "responsible_kind": "profile",
            "responsible_name": "analyst",
            "flow": "agile",
        },
        "child": {
            "id": "child-id",
            "title": "Child",
            "parent_id": "parent-id",
            "columns": [],
        },
        "own": {
            "id": "own-id",
            "title": "Own",
            "parent_id": "parent-id",
            "columns": [],
            "responsible_kind": "user",
            "responsible_name": "alice",
        },
    }

    child = service._board_owner("p1", boards["child"], boards)
    assert child["responsible_name"] == "analyst"
    assert child["responsible_source"] == "parent"
    assert child["flow"] == "agile"

    own = service._board_owner("p1", boards["own"], boards)
    assert own["responsible_name"] == "alice"
    assert own["responsible_source"] == "board"


def test_every_board_has_an_effective_responsible(service):
    board = {"id": "b1", "title": "Orphan", "columns": []}
    owner = service._board_owner("p1", board, {"orphan": board})

    assert owner["responsible_name"]
    assert owner["responsible_source"] in {"team", "default"}


def test_chat_annotation_computes_unread_and_process_state():
    from codx.junior.chat_manager import _annotate_task_activity

    messages = [
        SimpleNamespace(
            role="assistant",
            user="analyst",
            content="First answer",
            created_at="2026-01-01T10:00:00",
            updated_at="2026-01-01T10:00:00",
            done=True,
            error=None,
            read_by=["bob"],
            hide=False,
            unsent=False,
            doc_id="m1",
        ),
        SimpleNamespace(
            role="assistant",
            user="analyst",
            content="Second answer",
            created_at="2026-01-01T10:01:00",
            updated_at="2026-01-01T10:01:00",
            done=True,
            error=None,
            read_by=[],
            hide=False,
            unsent=False,
            doc_id="m2",
        ),
    ]
    chat = SimpleNamespace(
        messages=messages,
        run_status="running",
        harness_status=None,
        external_status=None,
        harness_metadata={},
        updated_at="2026-01-01T10:01:00",
        task_latest_message=None,
        task_unread_count=0,
        task_process_state="",
        task_process_error=None,
        task_last_activity_at=None,
    )

    _annotate_task_activity(chat, unread_for="bob")

    assert chat.task_unread_count == 1
    assert chat.task_latest_message["content"] == "Second answer"
    assert chat.task_process_state == "running"
    assert chat.task_last_activity_at == "2026-01-01T10:01:00"


def test_multi_select_filters_accept_lists(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    now = datetime(2026, 1, 1, 10, 0, 0)
    first = fake_chat("first", board="Board A", column="Todo", status="todo", updated_at=now)
    first.assignees = ["alice"]
    second = fake_chat("second", board="Board A", column="Doing", status="doing", updated_at=now + timedelta(hours=1))
    second.assignees = ["bob"]
    third = fake_chat("third", board="Board B", column="Backlog", status="done", updated_at=now + timedelta(hours=2))
    service._tasks = [
        service._task_from_chat(chat, project, boards)
        for chat in (first, second, third)
    ]

    assert service.tasks(board_ids=["p1::Board A"]).total == 2
    assert service.tasks(board_ids=["p1::Board A", "p1::Board B"]).total == 3
    assert service.tasks(columns=["Todo", "Backlog"]).total == 2
    assert service.tasks(statuses=["todo", "done"]).total == 2
    assert service.tasks(assignees=["alice", "carol"]).total == 1


def test_scoped_request_only_reads_the_requested_projects(monkeypatch):
    """Many tasks must not fail the screen: only the requested scope is read.

    The Tasks / Planning screens open on the CURRENT project, so one request
    must touch one project instead of the whole installation catalogue.
    """
    import codx.junior.chat_manager as chat_manager

    invalidate_task_cache()
    read_projects = []

    class FakeChatManager:
        def __init__(self, settings=None, **_kwargs):
            self.settings = settings

        def list_chats(self, unread_for=None):
            read_projects.append(self.settings.project_id)
            return [fake_chat(f"task-{self.settings.project_id}")]

    monkeypatch.setattr(chat_manager, "ChatManager", FakeChatManager)

    def build() -> TaskBoardService:
        svc = TaskBoardService(user=None)
        svc._projects = [
            SimpleNamespace(
                project_id=pid, project_name=f"Project {pid}", codx_path=f"/tmp/{pid}"
            )
            for pid in ("p1", "p2", "p3")
        ]
        svc._boards = {
            "p1": {"board a": {"title": "Board A", "columns": [{"title": "Todo"}]}},
            "p2": {},
            "p3": {},
        }
        svc._company_teams = {}
        svc._project_teams = {}
        return svc

    try:
        page = build().tasks(project_ids=["p1"])

        assert read_projects == ["p1"]
        assert [task.id for task in page.tasks] == ["task-p1"]
        assert {board.project_id for board in page.boards} == {"p1"}

        # A second scoped request is served from the per-scope cache.
        cached = build().tasks(project_ids=["p1"])
        assert [task.id for task in cached.tasks] == ["task-p1"]
        assert read_projects == ["p1"]
    finally:
        invalidate_task_cache()


def test_plan_builds_the_roadmap_prediction_and_early_alarms(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    today = date.today()
    chats = [
        fake_chat(
            "overdue", name="Ship invoice", priority="high",
            due_date=(today - timedelta(days=2)).isoformat(),
        ),
        fake_chat("today", name="Review release", due_date=today.isoformat()),
        fake_chat(
            "soon", name="Fix login",
            due_date=(today + timedelta(days=2)).isoformat(),
        ),
        fake_chat(
            "later", name="Refactor",
            due_date=(today + timedelta(days=20)).isoformat(),
        ),
        fake_chat("done", name="Ship docs", status="done", updated_at=datetime.now()),
    ]
    service._tasks = [service._task_from_chat(chat, project, boards) for chat in chats]

    plan = service.plan(project_ids=["p1"], horizon_days=14, velocity_window_days=14)

    assert plan.today == today.isoformat()
    assert plan.scope_project_ids == ["p1"]
    assert plan.total == 5

    prediction = plan.prediction
    assert prediction.overdue_tasks == 1
    assert prediction.due_soon_tasks == 1
    assert prediction.completed_in_window == 1
    assert prediction.status == "critical"
    assert prediction.projected_days_to_clear > 14
    assert prediction.projected_clear_date is not None

    buckets = {bucket.key: bucket for bucket in plan.buckets}
    assert [bucket.key for bucket in plan.buckets] == [
        "overdue", "today", "this_week", "next_week", "later", "no_due_date",
    ]
    assert buckets["overdue"].open == 1
    assert buckets["today"].open == 1
    assert buckets["this_week"].open == 1
    assert buckets["later"].open == 1
    assert buckets["no_due_date"].total == 1

    kinds = [alarm.kind for alarm in plan.alarms]
    assert kinds[0] == "overdue"  # most severe first
    assert set(kinds) >= {"overdue", "due_today", "due_soon", "at_risk"}
    assert plan.alarm_counts["critical"] == 1


def test_plan_flags_a_stalled_scope_without_completions(service):
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(
            fake_chat(
                "open",
                due_date=(date.today() + timedelta(days=5)).isoformat(),
                updated_at=datetime(2020, 1, 1, 10, 0, 0),
            ),
            project,
            boards,
        )
    ]

    plan = service.plan(project_ids=["p1"])

    assert plan.prediction.velocity_per_day == 0
    assert plan.prediction.projected_days_to_clear is None
    assert plan.prediction.status == "at_risk"
    assert "progress" in plan.prediction.detail.lower()


def test_plan_describes_the_board_flow_and_the_hybrid_team(service):
    """A manager follows the BOARDS: flow per column plus the AI/human split."""
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    today = date.today()
    # "analyst" is an AI profile of the project, "alice" is a human user.
    service._profile_names_by_project = {"p1": {"analyst"}}
    chats = [
        fake_chat("flight", column="Doing", status="doing", assignees=["alice"]),
        fake_chat(
            "late",
            column="Todo",
            status="todo",
            assignees=["analyst"],
            due_date=(today - timedelta(days=1)).isoformat(),
        ),
        fake_chat(
            "blocked",
            column="Todo",
            status="onhold",
            assignees=["alice", "analyst"],
        ),
        fake_chat(
            "shipped",
            column="Doing",
            status="done",
            assignees=["alice"],
            updated_at=datetime.now(),
        ),
    ]
    service._tasks = [service._task_from_chat(chat, project, boards) for chat in chats]

    plan = service.plan(project_ids=["p1"])

    board = {item.id: item for item in plan.boards}["p1::Board A"]
    # Navigation identity and ownership: what the planning card opens.
    assert board.title == "Board A"
    assert board.project_name == "Project One"
    assert board.team_name == "Core"
    assert board.responsible == "alice"
    assert board.is_sprint is False and board.parent_title == ""
    # Flow: the columns of the board design with their work in progress.
    assert [column.title for column in board.columns] == ["Todo", "Doing"]
    columns = {column.title: column for column in board.columns}
    assert columns["Todo"].open == 2 and columns["Doing"].open == 1
    assert columns["Todo"].blocked == 1
    assert columns["Doing"].done == 1
    assert columns["Todo"].share == 67
    assert board.open == 3
    assert board.in_flight == 1
    assert board.blocked == 1
    assert board.overdue == 1
    assert board.done_in_window == 1
    # Hybrid team: the AI profile and the human are never mixed up.
    assert board.ai_open == 2
    assert board.human_open == 2
    assert board.ai_share == 50
    people = {person.name: person for person in board.people}
    assert people["analyst"].kind == "profile"
    assert people["alice"].kind == "user"
    assert people["alice"].open == 2
    assert people["analyst"].open == 2
    assert board.health == "critical"
    assert "past the deadline" in board.headline


def test_plan_nests_sprints_under_their_parent_and_lists_empty_boards(service):
    """Sprints hang from their parent board and empty boards stay navigable."""
    service._boards["p1"] = {
        "board a": {"title": "Board A", "columns": [{"title": "Todo"}]},
        "sprint 12": {
            "title": "Sprint 12",
            "columns": [{"title": "Todo"}, {"title": "Doing"}],
            "parent_id": "Board A",
        },
        "design": {"title": "Design review", "columns": [{"title": "Todo"}]},
    }
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(
            fake_chat("t1", board="Sprint 12", column="Doing", status="doing"),
            project,
            boards,
        )
    ]

    plan = service.plan(project_ids=["p1"])

    by_title = {board.title: board for board in plan.boards}
    assert set(by_title) == {"Board A", "Sprint 12", "Design review"}
    assert by_title["Sprint 12"].is_sprint is True
    assert by_title["Sprint 12"].parent_title == "Board A"
    assert by_title["Sprint 12"].open == 1
    assert by_title["Board A"].is_sprint is False
    # A declared board without work is still part of the roadmap: the manager
    # can open it and review its design.
    assert by_title["Design review"].open == 0
    assert by_title["Design review"].health == "on_track"
    assert by_title["Design review"].headline.startswith("Empty board")
    # The most urgent board comes first.
    assert plan.boards[0].title == "Sprint 12"


def test_http_plan_endpoint_serves_the_planning_view(monkeypatch, service):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import codx.junior.api.tasks as tasks_api
    from codx.junior.model.model import CodxUser

    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    service._tasks = [
        service._task_from_chat(
            fake_chat(
                "late",
                name="Late task",
                due_date=(date.today() - timedelta(days=1)).isoformat(),
            ),
            project,
            boards,
        )
    ]
    monkeypatch.setattr(tasks_api, "TaskBoardService", lambda user=None: service)

    app = FastAPI()
    app.include_router(tasks_api.router, prefix="/api")
    app.dependency_overrides[tasks_api.get_authenticated_user] = lambda: CodxUser(
        username="planner", role="admin"
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/tasks/plan", params={"project_ids": "p1", "horizon_days": "7"}
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["horizon_days"] == 7
    assert body["scope_project_ids"] == ["p1"]
    assert body["prediction"]["overdue_tasks"] == 1
    assert body["alarms"][0]["kind"] == "overdue"
    # The planning payload is also the navigator to the boards.
    assert body["boards"][0]["id"] == "p1::Board A"
    assert body["boards"][0]["columns"][0]["title"] == "Todo"


# ── Work overview: the recap of the last X days ────────────────────────────


def _overview_dataset(service):
    """One task of every interesting age, injected into the read model."""
    project = {"id": "p1", "name": "Project One", "color": "#fff"}
    boards = service._board_catalog(service._projects[0])
    now = datetime.now()

    done_today = fake_chat("done-today", name="Ship invoice", status="done", updated_at=now)
    done_previous = fake_chat(
        "done-old",
        name="Old delivery",
        status="done",
        updated_at=now - timedelta(days=4),
    )
    created_recent = fake_chat(
        "new-task",
        name="Fresh bug",
        column="Doing",
        status="doing",
        updated_at=now - timedelta(days=2),
    )
    created_recent.created_at = now - timedelta(days=2)
    stale = fake_chat(
        "stale", name="Forgotten", status="todo", updated_at=now - timedelta(days=40)
    )

    service._tasks = [
        service._task_from_chat(chat, project, boards)
        for chat in (done_today, done_previous, created_recent, stale)
    ]


def test_overview_recaps_the_period_with_its_status_and_boards(service):
    """The Work overview is the recap a manager reads before Planning."""
    _overview_dataset(service)
    today = date.today()

    overview = service.overview(project_ids=["p1"], days=3)

    assert overview.days == 3
    assert overview.today == today.isoformat()
    assert overview.since == (today - timedelta(days=2)).isoformat()
    assert overview.until == today.isoformat()
    assert overview.scope_project_ids == ["p1"]

    totals = overview.totals
    assert totals.completed == 1
    assert totals.created == 2
    assert totals.updated == 2
    # The previous period is the delta the dashboard shows next to the numbers.
    assert totals.completed_previous == 1
    assert totals.open == 2
    assert totals.throughput_per_day == pytest.approx(1 / 3, rel=1e-2)

    # One point per day of the period, the completion on the last one.
    assert len(overview.series) == 3
    assert overview.series[-1].completed == 1
    assert overview.series[-1].activity == 1

    # The recap rows are the tasks that moved inside the period, newest first.
    assert [task.id for task in overview.tasks] == ["done-today", "new-task"]
    assert overview.recap_total == 2

    statuses = {status.status: status for status in overview.statuses}
    assert statuses["done"].total == 1
    assert statuses["done"].closed is True
    assert statuses["doing"].label == "In progress"
    assert sum(status.total for status in overview.statuses) == 2

    boards = {board.id: board for board in overview.boards}
    assert boards["p1::Board A"].completed == 1
    assert boards["p1::Board A"].created == 2
    assert boards["p1::Board A"].open == 2
    assert boards["p1::Board A"].is_sprint is False

    assert "1 completed in the last 3 day(s)" in overview.headline


def test_overview_period_filter_drives_the_recap(service):
    """The X days are a real filter: 1 day excludes what a 3-day recap shows."""
    _overview_dataset(service)

    narrow = service.overview(project_ids=["p1"], days=1)
    wide = service.overview(project_ids=["p1"], days=3, limit=1)

    assert narrow.days == 1
    assert len(narrow.series) == 1
    assert narrow.totals.completed == 1
    assert narrow.totals.created == 1
    assert narrow.recap_total == 1

    # `limit` bounds the rows, never the recap total.
    assert len(wide.tasks) == 1
    assert wide.recap_total == 2


def test_http_overview_endpoint_serves_the_work_overview(monkeypatch, service):
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import codx.junior.api.tasks as tasks_api
    from codx.junior.model.model import CodxUser

    _overview_dataset(service)
    monkeypatch.setattr(tasks_api, "TaskBoardService", lambda user=None: service)

    app = FastAPI()
    app.include_router(tasks_api.router, prefix="/api")
    app.dependency_overrides[tasks_api.get_authenticated_user] = lambda: CodxUser(
        username="planner", role="admin"
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/tasks/overview", params={"project_ids": "p1", "days": "3"}
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["days"] == 3
    assert body["scope_project_ids"] == ["p1"]
    assert len(body["series"]) == 3
    assert body["totals"]["completed"] == 1
    assert body["boards"][0]["id"] == "p1::Board A"
    assert body["tasks"][0]["id"] == "done-today"
