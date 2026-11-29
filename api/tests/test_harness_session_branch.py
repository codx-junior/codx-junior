"""
Harness sessions are bound to a ticket branch and choose WHERE they run.

The harness new-ticket form no longer asks for a project: it asks for the branch
the ticket runs on and the workspace mode. These tests pin the backend contract
behind those controls:

* the created chat records the selected branch in its ``harness_mode`` metadata;
* the workspace mode (``worktree`` / ``current``) is persisted on the chat and
  reported by the summary (what the left bar and the header render);
* ``worktree`` (default) never switches the project checkout: the turn gets an
  isolated task worktree cut from the ticket branch;
* ``current`` checks out the selected branch and runs in the project checkout
  (a refused checkout is reported, never silently ignored);
* archiving by branch only touches the sessions of that branch.
"""

import pytest

from codx.junior.harness import sessions as harness_sessions


class _Settings:
    """Minimal project settings of a harness session."""

    project_id = "p1"
    codx_path = "/tmp/codx"
    abs_project_path = "/tmp/project"
    task_workspace_isolation = True


class _Manager:
    """ChatManager stand-in: keeps the saved chat and records archives."""

    def __init__(self):
        self.saved = None
        self.archived = []

    def list_chats(self):
        return []

    def find_by_id(self, chat_id):
        return None

    def save_chat(self, chat=None, chat_only=False):
        self.saved = chat
        return chat

    def archive_chat(self, chat_id=None, user=None):
        self.archived.append(chat_id)
        return {"chat_id": chat_id}


def _service(monkeypatch, selected="feature/branch-selector", active="main"):
    manager = _Manager()
    service = harness_sessions.HarnessSessionService(
        settings=_Settings(), chat_manager=manager
    )
    monkeypatch.setattr(service, "ensure_board", lambda: None)
    monkeypatch.setattr(
        harness_sessions, "project_checkout", lambda settings: "/tmp/project"
    )
    monkeypatch.setattr(harness_sessions, "is_git_repository", lambda path: True)
    monkeypatch.setattr(harness_sessions, "current_branch", lambda path: active)
    monkeypatch.setattr(
        harness_sessions,
        "branch_exists",
        lambda path, name: name in {selected, active},
    )
    checkouts = []

    def _checkout(path, name):
        checkouts.append(name)
        return True, ""

    monkeypatch.setattr(harness_sessions, "checkout_branch", _checkout)
    return service, manager, checkouts


def test_create_binds_the_ticket_to_the_selected_branch(monkeypatch):
    service, manager, checkouts = _service(monkeypatch)

    summary = service.create("Fix the login", branch="feature/branch-selector")

    assert manager.saved.meta_data["harness_mode"]["branch"] == "feature/branch-selector"
    assert summary["branch"] == "feature/branch-selector"


def test_create_defaults_to_the_worktree_workspace(monkeypatch):
    """The historical (and documented) mode is an isolated task worktree."""
    service, manager, checkouts = _service(monkeypatch)

    summary = service.create("Fix the login", branch="feature/branch-selector")

    # The main checkout is never switched by a worktree session.
    assert checkouts == []
    assert summary["workspace_mode"] == harness_sessions.WORKSPACE_WORKTREE
    assert (
        manager.saved.meta_data["harness_mode"]["workspace"]
        == harness_sessions.WORKSPACE_WORKTREE
    )


def test_create_defaults_to_the_current_branch_without_switching(monkeypatch):
    service, manager, checkouts = _service(monkeypatch)

    summary = service.create("Fix the login")

    assert checkouts == []
    assert summary["branch"] == "main"
    assert manager.saved.meta_data["harness_mode"]["branch"] == "main"


def test_current_workspace_checks_out_the_selected_branch(monkeypatch):
    service, manager, checkouts = _service(monkeypatch)

    summary = service.create(
        "Fix the login",
        branch="feature/branch-selector",
        workspace="current",
    )

    assert checkouts == ["feature/branch-selector"]
    assert summary["workspace_mode"] == harness_sessions.WORKSPACE_CURRENT
    assert (
        manager.saved.meta_data["harness_mode"]["workspace"]
        == harness_sessions.WORKSPACE_CURRENT
    )


def test_current_workspace_with_the_active_branch_does_not_switch(monkeypatch):
    service, _manager, checkouts = _service(monkeypatch)

    service.create("Fix the login", branch="main", workspace="current")

    assert checkouts == []


def test_a_failed_checkout_is_reported_instead_of_silently_using_another_branch(
    monkeypatch,
):
    service, manager, _ = _service(monkeypatch)
    monkeypatch.setattr(
        harness_sessions, "checkout_branch", lambda path, name: (False, "dirty tree")
    )

    try:
        service.create(
            "Fix the login",
            branch="feature/branch-selector",
            workspace="current",
        )
    except harness_sessions.HarnessSessionError as ex:
        assert "dirty tree" in str(ex)
    else:  # pragma: no cover - the checkout must not fail silently
        raise AssertionError("a refused checkout must raise HarnessSessionError")
    assert manager.saved is None


def test_an_unknown_workspace_mode_is_rejected(monkeypatch):
    service, manager, _ = _service(monkeypatch)

    with pytest.raises(harness_sessions.HarnessSessionError):
        service.create("Fix the login", workspace="container")
    assert manager.saved is None


def test_a_worktree_base_branch_must_exist(monkeypatch):
    service, manager, _ = _service(monkeypatch)

    with pytest.raises(harness_sessions.HarnessSessionError):
        service.create("Fix the login", branch="missing", workspace="worktree")
    assert manager.saved is None


def test_a_legacy_session_is_read_as_worktree(monkeypatch):
    """Sessions created before the option keep the historical mode."""
    service, manager, _ = _service(monkeypatch)

    service.create("Legacy ticket")
    chat = manager.saved
    chat.meta_data = {harness_sessions.prompts.HARNESS_META_KEY: {"enabled": True}}

    assert service.summary(chat)["workspace_mode"] == harness_sessions.WORKSPACE_WORKTREE


def test_archive_by_branch_only_touches_that_branch(monkeypatch):
    service, manager, _ = _service(monkeypatch)
    monkeypatch.setattr(
        service,
        "list",
        lambda limit=1000: [
            {"session_id": "a", "branch": "feature/branch-selector", "phase": "done"},
            {"session_id": "b", "branch": "main", "phase": "done"},
            {"session_id": "c", "branch": "feature/branch-selector", "phase": "running"},
        ],
    )

    result = service.archive(branch="feature/branch-selector")

    assert manager.archived == ["a", "c"]
    assert result["count"] == 2


def test_archive_done_only_touches_finished_sessions(monkeypatch):
    service, manager, _ = _service(monkeypatch)
    monkeypatch.setattr(
        service,
        "list",
        lambda limit=1000: [
            {"session_id": "a", "branch": "main", "phase": "done"},
            {"session_id": "b", "branch": "main", "phase": "running"},
        ],
    )

    service.archive(phase="done")

    assert manager.archived == ["a"]


def test_archive_all_sessions(monkeypatch):
    service, manager, _ = _service(monkeypatch)
    monkeypatch.setattr(
        service,
        "list",
        lambda limit=1000: [
            {"session_id": "a", "branch": "main", "phase": "done"},
            {"session_id": "b", "branch": "other", "phase": "running"},
        ],
    )

    result = service.archive(all_sessions=True)

    assert manager.archived == ["a", "b"]
    assert result["count"] == 2
