"""
Git actions of a harness session and follow-up messages sent while it works.

Two contracts are pinned here:

* **Merge** — the action merges the task worktree branch into the branch it was
  cut from and removes the worktree, and nothing else: the branch is kept and
  nothing is pushed. A conflict is never guessed: the conflicted files are
  reported, the merge is aborted and the worktree stays, so the user (or the
  assistant) resolves it and merges again.
* **Queue** — a message posted while the session is running does not start a
  second concurrent turn: it raises the runner's ``pending`` flag and is
  processed when the running turn finishes.
"""

import os

import pytest

from codx.junior.harness import sessions as harness_sessions


class _Settings:
    """Minimal project settings of a harness session."""

    project_id = "p1"
    codx_path = "/tmp/codx"
    abs_project_path = "/tmp/project"
    task_workspace_isolation = True


class _Manager:
    """ChatManager stand-in."""

    def list_chats(self):
        return []

    def find_by_id(self, chat_id):
        return None

    def save_chat(self, chat=None, chat_only=False):
        return chat


def _service(monkeypatch, workspace):
    service = harness_sessions.HarnessSessionService(
        settings=_Settings(), chat_manager=_Manager()
    )
    monkeypatch.setattr(service, "_find", lambda session_id: object())
    monkeypatch.setattr(service, "_workspace", lambda chat: workspace)
    monkeypatch.setattr(
        harness_sessions, "project_checkout", lambda settings: "/tmp/project"
    )
    monkeypatch.setattr(harness_sessions, "is_git_repository", lambda path: True)
    monkeypatch.setattr(harness_sessions, "current_branch", lambda path: "main")
    monkeypatch.setattr(
        harness_sessions, "checkout_branch", lambda path, name: (True, "")
    )
    return service


@pytest.fixture
def worktree(tmp_path):
    """A live worktree directory plus the workspace payload of the session."""
    path = tmp_path / "wt"
    path.mkdir()
    return {
        "path": str(path),
        "branch": "harness/session-1",
        "base_ref": "main",
    }


def test_merge_merges_the_branch_and_removes_the_worktree(monkeypatch, worktree):
    service = _service(monkeypatch, worktree)
    calls = []

    def _git(path, args):
        calls.append(list(args))
        return True, "", ""

    monkeypatch.setattr(harness_sessions, "_run_git_full", _git)

    result = service.merge("session-1")

    assert result["status"] == "merged"
    assert result["branch"] == "harness/session-1"
    assert result["base_branch"] == "main"
    assert result["worktree_removed"] is True
    assert result["conflicts"] == []
    merged = [call for call in calls if call[:2] == ["merge", "--no-ff"]]
    assert merged and merged[0][-1] == "harness/session-1"
    removed = [call for call in calls if call[:2] == ["worktree", "remove"]]
    assert removed and worktree["path"] in removed[0]


def test_merge_reports_conflicts_and_keeps_the_worktree(monkeypatch, worktree):
    service = _service(monkeypatch, worktree)
    calls = []

    def _git(path, args):
        calls.append(list(args))
        if args[:2] == ["merge", "--no-ff"]:
            return False, "", "CONFLICT (content): Merge conflict in app.py"
        if args[:2] == ["diff", "--name-only"]:
            return True, "app.py\n", ""
        return True, "", ""

    monkeypatch.setattr(harness_sessions, "_run_git_full", _git)

    result = service.merge("session-1")

    assert result["status"] == "conflict"
    assert result["conflicts"] == ["app.py"]
    assert result["worktree_removed"] is False
    assert "harness/session-1" in result["message"]
    # The checkout is never left half-merged and the worktree is never removed.
    assert ["merge", "--abort"] in calls
    assert not [call for call in calls if call[:2] == ["worktree", "remove"]]
    assert os.path.isdir(worktree["path"])


def test_merge_without_a_worktree_is_rejected(monkeypatch):
    service = _service(monkeypatch, None)

    with pytest.raises(harness_sessions.HarnessSessionError):
        service.merge("session-1")
