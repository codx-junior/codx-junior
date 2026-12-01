"""Tests of the TaskBoardService read model itself.

The cross-project table has its own suite (``test_task_table.py``); this module
covers the **Work overview** entry point — the recap of the last X days that the
work area opens with, and the scope/period contract it must never break:

* the period defaults to 3 days, is clamped and produces one series point per
  day, so the dashboard always has a bar per day of the filter;
* only the requested projects are read, so a screen scoped to the active
  project never scans the whole installation (the reason the old Tasks screen
  failed once there were many tasks);
* a scope without any movement still answers with a readable headline instead
  of an empty screen.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

from codx.junior.task_board import TaskBoardService


def build_service(tasks=None) -> TaskBoardService:
    """Task board service with ONE project and an injected read model."""
    service = TaskBoardService(user=None)
    service._projects = [
        SimpleNamespace(
            project_id="p1", project_name="Project One", codx_path="/tmp/p1"
        )
    ]
    service._boards = {"p1": {}}
    service._company_teams = {}
    service._project_teams = {}
    service._tasks = list(tasks or [])
    return service


def task(
    task_id: str,
    *,
    status: str = "todo",
    updated_at: datetime = None,
    created_at: datetime = None,
) -> dict:
    """One row shaped like the table projection (only the fields read here)."""
    when = updated_at or datetime.now()
    return {
        "id": task_id,
        "name": f"Task {task_id}",
        "status": status,
        "priority": "medium",
        "project_id": "p1",
        "project_name": "Project One",
        "board": "Board A",
        "board_id": "p1::Board A",
        "column": "Todo",
        "due_date": None,
        "assignees": [],
        "created_at": (created_at or when).isoformat(),
        "updated_at": when.isoformat(),
        "last_activity_at": when.isoformat(),
        "responsible_kind": "user",
        "responsible_name": "alice",
    }


def test_overview_defaults_to_the_last_three_days():
    service = build_service([task("done", status="done")])

    overview = service.overview(project_ids=["p1"])

    today = date.today()
    assert overview.days == 3
    assert overview.until == today.isoformat()
    assert overview.since == (today - timedelta(days=2)).isoformat()
    # One series point per day of the filter: the dashboard can never show a
    # period without its bars.
    assert len(overview.series) == 3
    assert overview.series[-1].day == today.isoformat()
    assert overview.series[-1].completed == 1
    assert overview.totals.completed == 1
    assert overview.headline.startswith("1 completed in the last 3 day(s)")


def test_overview_period_is_clamped_and_sized_by_the_filter():
    service = build_service([])

    assert service.overview(project_ids=["p1"], days=0).days == 3
    assert service.overview(project_ids=["p1"], days=1000).days == 90
    assert len(service.overview(project_ids=["p1"], days=7).series) == 7


def test_overview_reads_only_the_requested_scope():
    service = build_service(
        [
            task("in-scope", status="done"),
            {**task("other-project", status="done"), "project_id": "p2"},
        ]
    )

    overview = service.overview(project_ids=["p1"])

    assert overview.scope_project_ids == ["p1"]
    assert overview.totals.completed == 1
    assert [row.id for row in overview.tasks] == ["in-scope"]


def test_overview_reports_an_empty_period_without_breaking():
    service = build_service(
        [task("old", status="todo", updated_at=datetime.now() - timedelta(days=30))]
    )

    overview = service.overview(project_ids=["p1"], days=3)

    assert overview.totals.completed == 0
    assert overview.totals.updated == 0
    assert overview.recap_total == 0
    assert overview.tasks == []
    assert overview.statuses == []
    assert overview.boards == []
    assert overview.headline.startswith("0 completed")
