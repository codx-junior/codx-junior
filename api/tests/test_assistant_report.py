"""Tests of the voice assistant's ``report`` action (daily/evolution report).

The report is what the user hears when they ask "hazme el informe de hoy". The
tests pin the three promises of the action: the period is resolved from what a
person says, a closed card without a turn behind it is NOT counted as delivered
work, and an empty period is answered with "no data" instead of invented
numbers.
"""

import importlib
import json
from datetime import date, timedelta

import pytest

workspace = importlib.import_module("codx.junior.tools.assistant_workspace")


def _row(**kwargs):
    """One compact task row, as the cross-project read model returns it."""
    today = date.today().isoformat()
    row = {
        "id": "t1",
        "name": "Task",
        "project_id": "p1",
        "project_name": "Payments",
        "board": "kanban",
        "column": "done",
        "status": "done",
        "priority": "high",
        "progress": 100,
        "process_state": "idle",
        "process_error": None,
        "last_activity_at": today,
        "updated_at": today,
        "latest_message": {"role": "assistant", "content": "Delivered.", "error": None},
    }
    row.update(kwargs)
    return row


class FakeService:
    """Stand-in of ``TaskBoardService`` with the only method the report uses."""

    def __init__(self, rows):
        self.rows = rows

    def load_tasks(self, project_ids=None):  # noqa: D401 - mirrors the real API
        return self.rows


def _patch(monkeypatch, rows):
    monkeypatch.setattr(
        workspace, "_task_board_service", lambda user=None: FakeService(rows)
    )
    monkeypatch.setattr(workspace, "_catalog", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        workspace,
        "_git_activity",
        lambda *_args, **_kwargs: {"available": False, "commits": 0, "recent": []},
    )


def test_report_window_accepts_names_ranges_and_days():
    """A spoken period must resolve to a real, inclusive window."""
    assert workspace._report_window("today")["days"] == 1
    assert workspace._report_window("hoy")["period"] == "today"
    assert workspace._report_window("ayer")["period"] == "yesterday"
    assert workspace._report_window("semana")["days"] == 7
    assert workspace._report_window("", 5)["days"] == 5
    explicit = workspace._report_window("2026-04-01..2026-04-03")
    assert explicit["since_iso"] == "2026-04-01"
    assert explicit["until_iso"] == "2026-04-03"
    # An unknown token falls back to the daily default instead of guessing.
    assert workspace._report_window("whatever")["period"] == "last_2_days"


def test_report_evidence_separates_real_work_from_moved_cards():
    """A closed card is not proof of work; a failed turn is not a delivery."""
    assert workspace._report_evidence(_row()) == "delivered"
    assert (
        workspace._report_evidence(_row(progress=0, latest_message=None))
        == "closed_without_evidence"
    )
    assert (
        workspace._report_evidence(_row(status="doing", column="doing", process_error="boom"))
        == "failed"
    )
    assert (
        workspace._report_evidence(
            _row(status="todo", column="todo", progress=0, latest_message=None)
        )
        == "not_started"
    )


@pytest.mark.asyncio
async def test_report_classifies_the_period_and_never_inflates(monkeypatch):
    rows = [
        _row(id="t1", name="Delivered"),
        _row(id="t2", name="Closed without work", progress=0, latest_message=None),
        _row(
            id="t3",
            name="Running",
            status="doing",
            column="doing",
            progress=40,
            latest_message={"role": "assistant", "content": "Working", "error": None},
        ),
        _row(
            id="t4",
            name="Broken",
            status="doing",
            column="doing",
            process_error="Invalid API key",
        ),
        _row(id="t5", name="Never started", status="todo", column="todo", progress=0, latest_message=None),
    ]
    _patch(monkeypatch, rows)

    result = await workspace.assistant_workspace(action="report")

    body = json.loads(result.llm_response)
    totals = body["totals"]
    assert totals["has_data"] is True
    assert totals["tasks_in_period"] == 5
    assert totals["closed"] == 2
    assert totals["delivered"] == 1
    assert totals["closed_without_evidence"] == 1
    assert totals["in_progress"] == 1
    assert totals["failed"] == 1
    assert totals["not_started"] == 1
    assert totals["projects"] == 1
    assert body["by_status"]["done"] == 2
    assert body["projects"][0]["project_name"] == "Payments"
    assert body["projects"][0]["by_evidence"]["delivered"] == 1
    assert body["failed_tasks"][0]["process_error"] == "Invalid API key"
    assert "no evidence of work" in result.user_response
    # The spoken recap stays short enough to be heard in a call.
    assert result.user_response.count(".") <= 5


@pytest.mark.asyncio
async def test_report_says_there_is_no_data_instead_of_inventing(monkeypatch):
    old = (date.today() - timedelta(days=30)).isoformat()
    _patch(monkeypatch, [_row(id="t1", last_activity_at=old, updated_at=old)])

    result = await workspace.assistant_workspace(action="report", period="today")

    body = json.loads(result.llm_response)
    assert body["totals"]["has_data"] is False
    assert body["totals"]["tasks_in_period"] == 0
    assert body["period"]["key"] == "today"
    assert "no data" in result.user_response.lower()


@pytest.mark.asyncio
async def test_report_is_reachable_through_its_aliases(monkeypatch):
    _patch(monkeypatch, [_row(id="t1")])

    result = await workspace.assistant_workspace(action="informe", days=3)

    body = json.loads(result.llm_response)
    assert body["ok"] is True
    assert body["period"]["days"] == 3
