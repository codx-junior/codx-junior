"""Commit log: every commit attempt is recorded with its result.

The commit history is the answer to "did my commit land?". It must therefore
keep the **failures** (a commit git refused is exactly the attempt the user needs
to see) and it must be written *before* git runs, so a process killed in the
middle of a commit leaves a ``running`` attempt behind instead of nothing.
"""

import json
import os

import pytest

from codx.junior.engine import commit_log


class FakeSettings:
    """Minimal project settings (the two paths the store uses)."""

    def __init__(self, tmp_path):
        self.codx_path = str(tmp_path / ".codx")
        self.abs_project_path = str(tmp_path)
        self.project_name = "demo"


class FakeEngine:
    """Engine double: records the call and answers a canned result."""

    def __init__(self, settings, result=None, error=None):
        self.settings = settings
        self._result = result or {
            "success": True,
            "commit": "a1b2c3d4e5f6",
            "short_commit": "a1b2c3d4",
            "files": ["api/x.py"],
        }
        self._error = error
        self.calls = []

    def _get_repo_root(self):
        return self.settings.abs_project_path

    def _run_git(self, args, cwd=None):
        return {"ok": True, "output": "main"}

    def commit_changes(self, message, stage_all=True, allow_empty=False, no_verify=False):
        self.calls.append(message)
        if self._error:
            raise RuntimeError(self._error)
        return dict(self._result)


def test_success_attempt_is_recorded(tmp_path):
    settings = FakeSettings(tmp_path)
    result = commit_log.record_commit(FakeEngine(settings), "feat: x", user="alice")

    assert result["success"] is True
    assert result["commit_log"]["status"] == "success"

    attempts = commit_log.list_attempts(settings)
    assert len(attempts) == 1
    attempt = attempts[0]
    assert attempt["status"] == "success"
    assert attempt["commit"] == "a1b2c3d4e5f6"
    assert attempt["short_commit"] == "a1b2c3d4"
    assert attempt["branch"] == "main"
    assert attempt["user"] == "alice"
    assert attempt["project"] == "demo"
    assert attempt["message"] == "feat: x"
    assert attempt["files"] == ["api/x.py"]
    assert attempt["file_count"] == 1
    assert attempt["started_at"] and attempt["finished_at"]
    assert attempt["duration_ms"] >= 0


def test_failed_attempt_keeps_the_error(tmp_path):
    settings = FakeSettings(tmp_path)
    engine = FakeEngine(
        settings, result={"success": False, "errors": ["nothing to commit"]}
    )

    result = commit_log.record_commit(engine, "x")

    assert result["success"] is False
    attempt = commit_log.list_attempts(settings)[0]
    assert attempt["status"] == "failed"
    assert "nothing to commit" in attempt["error"]
    assert commit_log.get_attempt(settings, attempt["id"])["status"] == "failed"


def test_raised_exception_is_recorded_and_reraised(tmp_path):
    settings = FakeSettings(tmp_path)

    with pytest.raises(RuntimeError):
        commit_log.record_commit(FakeEngine(settings, error="boom"), "x")

    attempt = commit_log.list_attempts(settings)[0]
    assert attempt["status"] == "failed"
    assert attempt["error"] == "boom"


def test_interrupted_attempt_stays_visible_as_running(tmp_path):
    settings = FakeSettings(tmp_path)
    attempt = commit_log.start_attempt(settings, message="wip")

    listed = commit_log.list_attempts(settings)
    assert listed[0]["id"] == attempt["id"]
    assert listed[0]["status"] == "running"

    commit_log.finish_attempt(settings, attempt, success=False, error="interrupted")
    assert commit_log.get_attempt(settings, attempt["id"])["status"] == "failed"


def test_history_is_newest_first_and_limited(tmp_path):
    settings = FakeSettings(tmp_path)
    engine = FakeEngine(settings)
    for message in ("one", "two", "three"):
        commit_log.record_commit(engine, message)

    attempts = commit_log.list_attempts(settings, limit=2)
    assert [item["message"] for item in attempts] == ["three", "two"]
    assert len(commit_log.list_attempts(settings)) == 3


def test_unknown_attempt_is_none(tmp_path):
    settings = FakeSettings(tmp_path)
    assert commit_log.get_attempt(settings, "commit-does-not-exist") is None


def test_missing_codx_path_never_breaks_the_commit(tmp_path):
    settings = FakeSettings(tmp_path)
    settings.codx_path = ""

    result = commit_log.record_commit(FakeEngine(settings), "x")

    assert result["success"] is True
    assert commit_log.list_attempts(settings) == []


def test_log_file_is_append_only_jsonl(tmp_path):
    settings = FakeSettings(tmp_path)
    commit_log.record_commit(FakeEngine(settings), "x", user="bob")

    path = commit_log.commit_log_path(settings)
    assert os.path.isfile(path)
    with open(path, "r", encoding="utf-8") as handle:
        events = [json.loads(line) for line in handle if line.strip()]

    assert [event["event"] for event in events] == ["start", "finish"]
    assert events[0]["user"] == "bob"
    assert events[1]["status"] == "success"
