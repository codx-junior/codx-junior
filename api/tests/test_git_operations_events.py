"""
Long git operations delivered over Socket.IO events.

The Git view used to answer a remote sync / commit message / merge through a
blocking REST call: the operation finished, but the answer arrived after the
HTTP connection in front of the API had been cut, so the view reported a timeout
for work that had actually succeeded.

``codx.junior.sio.git_operations`` runs those operations off the request path and
answers with an event (``codx-junior-git-operation-response``). These tests pin
the contract of that module:

* every operation name the client routes is registered, and an unknown one is
  rejected without touching the engine,
* the response is *always* buildable (success, plain failure, credential
  request, conflict, exception) and mirrors the REST detail, so the client maps
  a socket failure exactly like the 400 of the endpoint,
* a stopped merge / rebase is a success (the conflict resolver needs the state),
* the credential of a remote operation is built from the payload only, and
  omitted when nothing was supplied.

Run with: ``pytest tests/test_git_operations_events.py``
"""

import asyncio

import pytest

from codx.junior.sio.git_operations import (
    GIT_OPERATION_REQUEST_EVENT,
    GIT_OPERATION_RESPONSE_EVENT,
    OPERATIONS,
    build_response,
    run_git_operation,
    supported_operations,
)

SUCCESS = {"success": True}


def run(coroutine):
    """Run one operation and return its response payload."""
    return asyncio.run(coroutine)


class FakeEngine:
    """Records the engine calls of the operations under test."""

    def __init__(self, results=None):
        self.calls = []
        self.results = results or {}

    def _answer(self, name, **kwargs):
        self.calls.append((name, kwargs))
        result = self.results.get(name, SUCCESS)
        if isinstance(result, Exception):
            raise result
        return result

    def fetch_remote(self, **kwargs):
        return self._answer("fetch_remote", **kwargs)

    def pull_remote(self, **kwargs):
        return self._answer("pull_remote", **kwargs)

    def push_remote(self, **kwargs):
        return self._answer("push_remote", **kwargs)

    async def generate_commit_message(self, **kwargs):
        return self._answer("generate_commit_message", **kwargs)

    def commit_changes(self, **kwargs):
        return self._answer("commit_changes", **kwargs)

    def merge_branches(self, **kwargs):
        return self._answer("merge_branches", **kwargs)

    def rebase_branch(self, **kwargs):
        return self._answer("rebase_branch", **kwargs)

    def create_branch(self, **kwargs):
        return self._answer("create_branch", **kwargs)

    def checkout_branch(self, **kwargs):
        return self._answer("checkout_branch", **kwargs)

    def delete_branch(self, **kwargs):
        return self._answer("delete_branch", **kwargs)

    def stage_files(self, *args, **kwargs):
        return self._answer("stage_files", args=args, **kwargs)

    def unstage_files(self, *args, **kwargs):
        return self._answer("unstage_files", args=args, **kwargs)

    def discard_files(self, *args, **kwargs):
        return self._answer("discard_files", args=args, **kwargs)

    async def validate_changes(self, **kwargs):
        return self._answer("validate_changes", **kwargs)


# ---------------------------------------------------------------------------
# Contract
# ---------------------------------------------------------------------------


def test_event_names_are_the_documented_pair():
    """The client correlates the response event by these exact names."""
    assert GIT_OPERATION_REQUEST_EVENT == "codx-junior-git-operation"
    assert GIT_OPERATION_RESPONSE_EVENT == "codx-junior-git-operation-response"


def test_every_operation_the_git_view_routes_is_registered():
    """`repo.js` routes these operations over events; each one must exist."""
    assert set(supported_operations()) == {
        "fetch",
        "pull",
        "push",
        "commit",
        "commit_message",
        "merge",
        "rebase",
        "create_branch",
        "checkout_branch",
        "delete_branch",
        "stage",
        "unstage",
        "discard",
        "validate",
    }
    assert all(spec.handler for spec in OPERATIONS.values())


def test_build_response_carries_the_result_or_the_error():
    """A response always reports exactly one of `result` / `error`."""
    ok = build_response("req-1", "fetch", result=SUCCESS)
    assert ok == {
        "request_id": "req-1",
        "operation": "fetch",
        "ok": True,
        "result": SUCCESS,
    }

    failed = build_response("req-2", "push", error="Permission denied")
    assert failed["ok"] is False
    assert failed["error"] == "Permission denied"
    # Without an explicit detail the message is the detail (the REST shape).
    assert failed["detail"] == "Permission denied"
    assert "result" not in failed


# ---------------------------------------------------------------------------
# Success paths
# ---------------------------------------------------------------------------


def test_fetch_runs_with_the_remote_defaults_and_no_credential():
    """A fetch without a payload uses origin, prunes and sends no credential."""
    engine = FakeEngine()

    response = run(run_git_operation(engine, "fetch", request_id="req-1"))

    assert response["ok"] is True
    assert response["request_id"] == "req-1"
    assert response["result"] == SUCCESS
    assert engine.calls == [
        ("fetch_remote", {"remote": "origin", "prune": True, "credential": None})
    ]


def test_remote_operation_forwards_the_one_shot_credential():
    """The credential of the dialog travels with that single push only."""
    engine = FakeEngine()

    run(
        run_git_operation(
            engine,
            "push",
            params={
                "remote": "upstream",
                "branch": "fix-login",
                "set_upstream": False,
                "credential": {"username": "me", "token": "  secret-token  "},
            },
        )
    )

    name, kwargs = engine.calls[0]
    assert name == "push_remote"
    assert kwargs["remote"] == "upstream"
    assert kwargs["branch"] == "fix-login"
    assert kwargs["set_upstream"] is False
    assert kwargs["credential"] == {
        "username": "me",
        "password": "",
        "token": "secret-token",
    }


def test_empty_credential_is_reported_as_no_credential():
    """A blank credential object must not reach git as an empty credential."""
    engine = FakeEngine()

    run(
        run_git_operation(
            engine, "pull", params={"credential": {"username": "", "password": " "}}
        )
    )

    assert engine.calls[0][1]["credential"] is None


def test_commit_message_awaits_the_async_engine_call():
    """The AI message is async: the response carries its awaited result."""
    engine = FakeEngine(results={"generate_commit_message": {"success": True, "message": "fix: x"}})

    response = run(
        run_git_operation(engine, "commit_message", params={"hint": "fixes #42"})
    )

    assert response["ok"] is True
    assert response["result"]["message"] == "fix: x"
    assert engine.calls[0][0] == "generate_commit_message"
    assert engine.calls[0][1]["hint"] == "fixes #42"
    assert engine.calls[0][1]["include_body"] is True


def test_commit_uses_the_documented_defaults():
    """`stage_all` defaults to True and `skip_ciso` maps to `no_verify`."""
    engine = FakeEngine()

    run(run_git_operation(engine, "commit", params={"message": "fix: login"}))

    assert engine.calls[0] == (
        "commit_changes",
        {
            "message": "fix: login",
            "stage_all": True,
            "allow_empty": False,
            "no_verify": False,
        },
    )


def test_a_conflicted_merge_is_a_successful_response():
    """A stopped merge is not a failure: the resolver needs the conflict state."""
    conflict_state = {"operation": "merge", "files": ["app.py"]}
    engine = FakeEngine(
        results={
            "merge_branches": {
                "success": False,
                "conflicted": True,
                "conflict_state": conflict_state,
            }
        }
    )

    response = run(
        run_git_operation(engine, "merge", params={"from_branch": "feature"})
    )

    assert response["ok"] is True
    assert response["result"]["conflicted"] is True
    assert response["result"]["conflict_state"] == conflict_state


# ---------------------------------------------------------------------------
# Failure paths (the client maps them like the REST 400)
# ---------------------------------------------------------------------------


def test_rejected_remote_credentials_answer_a_credential_request():
    """Same machine readable detail as `_ensure_remote_success` in api/git.py."""
    engine = FakeEngine(
        results={
            "push_remote": {
                "success": False,
                "requires_credentials": True,
                "remote": "upstream",
                "operation": "push",
                "errors": ["Authentication failed"],
            }
        }
    )

    response = run(run_git_operation(engine, "push", request_id="req-9"))

    assert response["ok"] is False
    assert response["error"] == "Authentication failed"
    assert response["detail"] == {
        "requires_credentials": True,
        "remote": "upstream",
        "operation": "push",
        "message": "Authentication failed",
    }


def test_a_local_failure_answers_the_joined_errors_as_a_plain_detail():
    """A local operation never asks for credentials: the detail is the message."""
    engine = FakeEngine(
        results={"commit_changes": {"success": False, "errors": ["nothing to commit", ""]}}
    )

    response = run(run_git_operation(engine, "commit", params={"message": "fix: x"}))

    assert response["ok"] is False
    assert response["error"] == "nothing to commit"
    assert response["detail"] == "nothing to commit"


def test_a_failure_without_errors_uses_the_fallback_message():
    """An engine that answers `success=False` alone still produces a message."""
    engine = FakeEngine(results={"rebase_branch": {"success": False}})

    response = run(
        run_git_operation(engine, "rebase", params={"onto_branch": "main"})
    )

    assert response["ok"] is False
    assert response["error"] == "Git operation failed"


def test_an_engine_exception_becomes_an_error_response():
    """A raising engine must answer, not leave the client without a response."""
    engine = FakeEngine(results={"checkout_branch": RuntimeError("branch is locked")})

    response = run(
        run_git_operation(engine, "checkout_branch", params={"branch": "main"})
    )

    assert response["ok"] is False
    assert response["error"] == "branch is locked"


def test_unknown_operation_is_rejected_without_calling_the_engine():
    """The registry is the only accepted surface; nothing else reaches git."""
    engine = FakeEngine()

    response = run(run_git_operation(engine, "rm -rf", request_id="req-3"))

    assert response["ok"] is False
    assert "Unsupported git operation" in response["error"]
    assert "fetch" in response["error"]
    assert engine.calls == []


@pytest.mark.parametrize(
    "operation,params",
    [
        ("commit", {}),
        ("create_branch", {}),
        ("checkout_branch", {"branch": "  "}),
        ("delete_branch", {}),
        ("merge", {}),
        ("rebase", {}),
    ],
)
def test_missing_required_parameters_are_rejected(operation, params):
    """A required parameter that is empty never reaches the engine."""
    engine = FakeEngine()

    response = run(run_git_operation(engine, operation, params=params))

    assert response["ok"] is False
    assert "Missing required parameter" in response["error"]
    assert engine.calls == []


def test_a_missing_session_answers_an_error_instead_of_silence():
    """Without a project session the operation cannot run: say so."""
    response = run(run_git_operation(None, "fetch"))

    assert response["ok"] is False
    assert "project session" in response["error"]


def test_stage_forwards_the_paths_to_the_engine():
    """`repo.js` sends `{ paths }`; a bare string is accepted too."""
    engine = FakeEngine()

    response = run(
        run_git_operation(engine, "stage", params={"paths": ["a.py", " b.py "]})
    )

    assert response["ok"] is True
    assert engine.calls == [("stage_files", {"args": (["a.py", "b.py"],)})]

    engine = FakeEngine()
    run(run_git_operation(engine, "stage", params={"paths": "only.py"}))
    assert engine.calls == [("stage_files", {"args": (["only.py"],)})]


def test_unstage_forwards_the_paths_to_the_engine():
    """Unstaging stays a write: it must reach the engine with its paths."""
    engine = FakeEngine()

    response = run(run_git_operation(engine, "unstage", params={"paths": ["a.py"]}))

    assert response["ok"] is True
    assert engine.calls == [("unstage_files", {"args": (["a.py"],)})]


def test_discard_keeps_the_staged_files_by_default():
    """The REST route treats `include_staged` as true unless told otherwise."""
    engine = FakeEngine()
    run(run_git_operation(engine, "discard", params={"paths": ["a.py"]}))
    assert engine.calls == [
        ("discard_files", {"args": (["a.py"],), "include_staged": True})
    ]

    engine = FakeEngine()
    run(
        run_git_operation(
            engine, "discard", params={"paths": ["a.py"], "include_staged": False}
        )
    )
    assert engine.calls == [
        ("discard_files", {"args": (["a.py"],), "include_staged": False})
    ]


def test_validate_runs_the_ai_review_with_the_request_payload():
    """The AI review reads the whole change: it is delivered by event."""
    engine = FakeEngine(results={"validate_changes": {"success": True, "review": "ok"}})

    response = run(
        run_git_operation(
            engine,
            "validate",
            params={
                "profiles": ["reviewer"],
                "source": "local",
                "staged": False,
                "instructions": "be strict",
            },
        )
    )

    assert response["ok"] is True
    assert response["result"]["review"] == "ok"
    name, kwargs = engine.calls[0]
    assert name == "validate_changes"
    assert kwargs["profiles"] == ["reviewer"]
    assert kwargs["source"] == "local"
    assert kwargs["staged_only"] is False
    assert kwargs["instructions"] == "be strict"
    assert kwargs["paths"] is None


def test_a_failed_validation_answers_the_rest_message():
    """`api/git.py` answers "Validation failed"; the event must say the same."""
    engine = FakeEngine(results={"validate_changes": {"success": False, "errors": []}})

    response = run(run_git_operation(engine, "validate"))

    assert response["ok"] is False
    assert response["error"] == "Validation failed"
    assert response["detail"] == "Validation failed"


def test_a_validation_refused_by_the_engine_is_reported():
    """A ValueError (unknown profile) must answer, never raise on the socket."""
    engine = FakeEngine(results={"validate_changes": ValueError("unknown profile: x")})

    response = run(run_git_operation(engine, "validate"))

    assert response["ok"] is False
    assert response["error"] == "unknown profile: x"
