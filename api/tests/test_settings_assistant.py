"""
Tests for the approval-gated settings assistant.

The contract under test is the GATE: the model can only create a proposal, and
the settings are written exclusively by ``apply_change`` (the human click).
"""

import json

import pytest

from codx.junior import settings_assistant as assistant


class FakeSettings:
    """Minimal stand-in for CODXJuniorSettings (path + project identity)."""

    project_id = "project-1"

    def __init__(self, root):
        self.abs_project_path = str(root)

    def dict(self):
        return {
            "project_id": "project-1",
            "project_name": "Demo",
            "features": {"voice": False},
        }


@pytest.fixture
def project(tmp_path):
    return FakeSettings(tmp_path)


@pytest.fixture
def global_settings(monkeypatch):
    """Replace the real GlobalSettings file with an in-memory document."""
    state = {
        "document": {
            "llm_model": "model-a",
            "ai_profiles": {"codx-junior": {"model": "model-a"}},
            "features": {"voice": False},
            # Credentials the live settings always carry: a proposal must never
            # copy them into the store, and an apply must never lose them.
            "ai_providers": [
                {"name": "Deepseek", "api_key": "sk-live-raw-key-1234567890"}
            ],
            "user_logins": [
                {
                    "username": "admin",
                    "password": "$2b$12$hash",
                    "token": "eyJhbGciOiJIUzI1NiJ9.payload.signature",
                }
            ],
            "secret": "session-secret-value",
        },
        "writes": [],
    }

    def _document():
        return json.loads(json.dumps(state["document"]))

    def _apply(document):
        state["writes"].append(json.loads(json.dumps(document)))

    monkeypatch.setattr(assistant, "_global_document", _document)
    monkeypatch.setattr(assistant, "_apply_global", _apply)
    return state


def test_propose_is_only_a_pending_change(project, global_settings):
    change = assistant.create_change(
        project,
        scope="global",
        changes=[{"path": "features.voice", "value": True}],
        reason="Enable the voice feature",
    )

    assert change["status"] == "pending"
    assert change["scope"] == "global"
    # Nothing was written: the gate is the human approval.
    assert global_settings["writes"] == []
    assert global_settings["document"]["features"]["voice"] is False
    assert assistant.list_changes(project) == [change]


def test_apply_writes_the_approved_document(project, global_settings):
    change = assistant.create_change(
        project,
        scope="global",
        changes=[{"path": "features.voice", "value": True}],
    )

    applied = assistant.apply_change(project, change["id"], user="admin")

    assert applied["status"] == "applied"
    assert applied["applied_by"] == "admin"
    assert len(global_settings["writes"]) == 1
    document = global_settings["writes"][0]
    assert document["features"]["voice"] is True
    # Untouched sections survive the patch.
    assert document["llm_model"] == "model-a"


def test_entries_record_the_before_and_after_values(project, global_settings):
    change = assistant.create_change(
        project,
        scope="global",
        changes=[{"path": "ai_profiles.codx-junior.model", "value": "model-b"}],
    )

    entry = change["entries"][0]
    assert entry["path"] == "ai_profiles.codx-junior.model"
    assert entry["before"] == "model-a"
    assert entry["after"] == "model-b"
    assert entry["had_previous"] is True


def test_a_change_cannot_be_applied_twice(project, global_settings):
    change = assistant.create_change(
        project, scope="global", changes=[{"path": "features.voice", "value": True}]
    )
    assistant.apply_change(project, change["id"])

    with pytest.raises(ValueError):
        assistant.apply_change(project, change["id"])


def test_discard_keeps_the_settings_untouched(project, global_settings):
    change = assistant.create_change(
        project, scope="global", changes=[{"path": "features.voice", "value": True}]
    )

    discarded = assistant.discard_change(project, change["id"], user="admin")

    assert discarded["status"] == "discarded"
    assert global_settings["writes"] == []
    assert assistant.list_changes(project) == []


def test_a_change_needs_at_least_one_entry(project, global_settings):
    with pytest.raises(ValueError):
        assistant.create_change(project, scope="global", changes=[])


def test_project_scope_refuses_to_retarget_the_project(project):
    with pytest.raises(ValueError):
        assistant.create_change(
            project, scope="project", changes=[{"path": "project_id", "value": "other"}]
        )


def test_project_apply_refuses_another_project(project, monkeypatch):
    change = assistant.create_change(
        project, scope="project", changes=[{"path": "features.voice", "value": True}]
    )
    # An older version stored the whole document with the proposal: a tampered or
    # hand-edited one must not be applied to another project.
    stored = assistant._load(project)
    stored[0]["document"] = {"project_id": "project-2", "features": {"voice": True}}
    assistant._save(project, stored)

    with pytest.raises(ValueError):
        assistant.apply_change(project, change["id"])


def test_unknown_change_is_a_key_error(project):
    with pytest.raises(KeyError):
        assistant.apply_change(project, "set-does-not-exist")


def test_render_change_states_the_gate(project, global_settings):
    change = assistant.create_change(
        project, scope="global", changes=[{"path": "features.voice", "value": True}]
    )

    text = assistant.render_change(change)

    assert change["id"] in text
    assert "features.voice" in text
    assert "NOT modified yet" in text


def test_the_store_never_holds_a_credential(project, global_settings):
    """The proposal file is plain, reviewable and committable: no secrets in it."""
    change = assistant.create_change(
        project, scope="global", changes=[{"path": "features.voice", "value": True}]
    )

    with open(assistant._store_path(project), encoding="utf-8") as handle:
        text = handle.read()

    assert change["id"] in text
    assert "sk-live-raw-key-1234567890" not in text
    assert "eyJhbGciOiJIUzI1NiJ9" not in text
    assert "$2b$12$hash" not in text
    assert "session-secret-value" not in text
    # A proposal is its patch, not a copy of the settings.
    assert "document" not in json.loads(text)[0]


def test_apply_replays_the_patch_and_keeps_the_live_credentials(
    project, global_settings
):
    change = assistant.create_change(
        project, scope="global", changes=[{"path": "features.voice", "value": True}]
    )

    assistant.apply_change(project, change["id"], user="admin")

    written = global_settings["writes"][0]
    assert written["features"]["voice"] is True
    assert written["ai_providers"][0]["api_key"] == "sk-live-raw-key-1234567890"
    assert written["user_logins"][0]["token"].startswith("eyJhbGciOiJIUzI1NiJ9")
    assert written["secret"] == "session-secret-value"


def test_a_credential_change_hides_the_previous_value(project, global_settings):
    change = assistant.create_change(
        project,
        scope="global",
        changes=[
            {"path": "ai_providers.0.api_key", "value": "{{secret:DeepseekKey}}"}
        ],
    )

    entry = change["entries"][0]
    assert entry["before"] == assistant.REDACTED
    # The value the human approves is the value that gets applied.
    assert entry["after"] == "{{secret:DeepseekKey}}"
    with open(assistant._store_path(project), encoding="utf-8") as handle:
        assert "sk-live-raw-key-1234567890" not in handle.read()


def test_a_stored_proposal_without_a_document_still_applies(project, global_settings):
    """Proposals written before the copy was dropped keep working (patch only)."""
    change = assistant.create_change(
        project, scope="global", changes=[{"path": "features.voice", "value": True}]
    )
    stored = assistant._load(project)
    stored[0].pop("document", None)
    assistant._save(project, stored)

    applied = assistant.apply_change(project, change["id"])

    assert applied["status"] == "applied"
    written = global_settings["writes"][0]
    assert written["features"]["voice"] is True
    assert written["secret"] == "session-secret-value"


def test_only_real_credential_keys_are_recognised():
    assert assistant.is_credential_key("api_key")
    assert assistant.is_credential_key("git_access_token")
    assert assistant.is_credential_key("client_secret")
    assert assistant.is_credential_key("password")
    # Compound settings that are not credentials must stay visible.
    assert not assistant.is_credential_key("token_limit_rules")
    assert not assistant.is_credential_key("max_tokens")
    assert not assistant.is_credential_key("")
