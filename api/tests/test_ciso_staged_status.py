"""CISO status and stamp of the staged files.

The pre-commit hook already stores a one-commit approval (``--approve``) keyed
by the fingerprint of the staged content. The Git view needs the same decision
from the API: "is the gate needed, are there issues, or is this exact content
already stamped?" so that "Skip CISO checks" is no longer a blind checkbox.

These tests lock the state machine of :func:`staged_status` and the stamp
lifecycle (:func:`approve_staged` / :func:`revoke_staged`) without a repository:
git and the scanner are replaced, the decision is what is verified.
"""

from types import SimpleNamespace

import pytest

from codx.junior.security.ciso import precommit


class Finding:
    """Minimal stand-in for a scanner finding (no credential inside)."""

    def __init__(self, path="docs/card.json", rule_id="aws-access-key", severity="high"):
        self.path = path
        self.rule_id = rule_id
        self.severity = severity
        self.category = "secrets"
        self.line = 3


@pytest.fixture
def ciso(monkeypatch):
    """Patch the git/scanner boundary of the gate with an in-memory store."""
    store = {}

    state = {
        "patch": "diff --git a/docs/card.json b/docs/card.json\n+AKIA...\n",
        "findings": [],
        "blocking": [],
        "fingerprint": "fp-current",
    }

    monkeypatch.setattr(precommit, "staged_diff", lambda repo_path=None: state["patch"])
    monkeypatch.setattr(precommit, "staged_content", lambda path, repo_path=None: None)
    monkeypatch.setattr(
        precommit, "relevant_findings", lambda findings: state["findings"]
    )
    monkeypatch.setattr(
        precommit, "blocking_findings", lambda findings, categories: state["blocking"]
    )
    monkeypatch.setattr(
        precommit, "index_fingerprint", lambda findings, repo_path=None: state["fingerprint"]
    )
    monkeypatch.setattr(precommit, "read_approval", lambda repo_path=None: store.get("record"))
    monkeypatch.setattr(precommit, "clear_approval", lambda repo_path=None: store.pop("record", None) is not None)

    def record_approval(findings, fingerprint, ttl=precommit.DEFAULT_APPROVAL_TTL, repo_path=None):
        import time as _time

        record = {
            "fingerprint": fingerprint,
            "paths": sorted({f.path for f in findings}),
            "rules": sorted({f.rule_id for f in findings}),
            "findings": len(findings),
            "created_at": int(_time.time()),
            "expires_at": int(_time.time() + ttl),
        }
        store["record"] = record
        return record

    monkeypatch.setattr(precommit, "record_approval", record_approval)
    return SimpleNamespace(state=state, store=store)


def test_nothing_staged_is_reported_as_empty(ciso):
    ciso.state["patch"] = ""

    status = precommit.staged_status()

    assert status["state"] == precommit.STATE_EMPTY
    assert status["staged"] is False
    assert status["blocking"] == 0
    assert "nothing is staged" in status["message"]


def test_clean_index_needs_no_stamp(ciso):
    ciso.state["findings"] = []
    ciso.state["blocking"] = []

    status = precommit.staged_status()

    assert status["state"] == precommit.STATE_CLEAN
    assert status["approval_applies"] is False
    assert status["paths"] == []


def test_blocking_findings_are_reported_with_paths_and_rules(ciso):
    ciso.state["findings"] = [Finding(), Finding(rule_id="private-key")]
    ciso.state["blocking"] = [Finding(), Finding(rule_id="private-key")]

    status = precommit.staged_status()

    assert status["state"] == precommit.STATE_FINDINGS
    assert status["blocking"] == 2
    assert status["paths"] == ["docs/card.json"]
    assert status["rules"] == ["aws-access-key", "private-key"]
    # Only the location and the rule are exposed, never the matched secret.
    assert "excerpt" not in status["details"][0]
    assert "AKIA" not in str(status["details"])


def test_approving_the_index_stamps_it_for_one_commit(ciso):
    ciso.state["blocking"] = [Finding()]

    stamped = precommit.approve_staged(ttl=600)
    assert stamped["state"] == precommit.STATE_APPROVED
    assert stamped["approval_applies"] is True
    assert stamped["approval"]["findings"] == 1
    assert stamped["approval"]["remaining"] > 0
    # The record holds what was reviewed, never the content.
    record = ciso.store["record"]
    assert record["paths"] == ["docs/card.json"]
    assert "AKIA" not in str(record)


def test_editing_the_index_invalidates_the_stamp(ciso):
    ciso.state["blocking"] = [Finding()]
    precommit.approve_staged()
    # The staged content changed after the approval: the fingerprint no longer
    # matches, so the decision no longer applies (nothing is exempt by path).
    ciso.state["fingerprint"] = "fp-edited"

    status = precommit.staged_status()

    assert status["state"] == precommit.STATE_FINDINGS
    assert status["approval_applies"] is False
    assert status["approval"] is not None


def test_an_expired_stamp_does_not_approve_anything(ciso):
    ciso.state["blocking"] = [Finding()]
    precommit.approve_staged(ttl=60)

    status = precommit.staged_status(now=10**12)

    assert status["approval_applies"] is False
    assert status["approval"]["remaining"] == 0


def test_revoking_drops_the_stamp(ciso):
    ciso.state["blocking"] = [Finding()]
    precommit.approve_staged()

    status = precommit.revoke_staged()

    assert status["revoked"] is True
    assert status["state"] == precommit.STATE_FINDINGS
    assert status["approval"] is None


def test_a_clean_index_is_never_stamped(ciso):
    ciso.state["blocking"] = []

    status = precommit.approve_staged()

    assert status["state"] == precommit.STATE_CLEAN
    assert ciso.store.get("record") is None


def test_the_status_uses_the_repository_the_caller_names(monkeypatch):
    """The API serves many projects: the repo path must reach every git call."""
    seen = {}

    def fake_staged_diff(repo_path=None):
        seen["diff"] = repo_path
        return ""

    monkeypatch.setattr(precommit, "staged_diff", fake_staged_diff)

    precommit.staged_status("/tmp/some-project")

    assert seen["diff"] == "/tmp/some-project"


def test_the_api_exposes_the_ciso_status_and_stamp_routes():
    """The Git view calls these three routes; keep them wired."""
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "codx/junior/api/git.py").read_text()
    assert '@router.get("/git/repo/ciso/staged")' in source
    assert '@router.post("/git/repo/ciso/staged/approve")' in source
    assert '@router.post("/git/repo/ciso/staged/revoke")' in source
    assert "precommit.staged_status(_ciso_repo_path(request))" in source
    assert "precommit.approve_staged(ttl, _ciso_repo_path(request))" in source
