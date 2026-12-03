"""
Tests of the user role profiles (:mod:`codx.junior.security.user_roles`).

A role is the access contract of an account: which product surfaces it may use,
which agent tools the assistant may call for it, which profiles it may talk to
and what its limits are. These tests pin the properties the ticket asks for:

* the shipped ``external_collaborator`` role reaches the collaboration surfaces
  (channels, meetings, calendar) and nothing that touches the repository, the
  host or the administration;
* the role policy is applied LAST and can only subtract, so a profile that
  grants ``*`` (the codx-junior harness) cannot widen it;
* the prompt-injection hardening section exists only for a guarded role, so an
  installation that never restricted a role sends exactly the prompt it sent
  before;
* the catalogue is editable and persisted, and a built-in role is reset rather
  than deleted (an unknown role silently falls back to ``user``);
* the API gate answers 403 with a machine-readable code for a role that does
  not grant the feature.
"""

import asyncio
import pathlib
import types

import pytest
from fastapi import HTTPException

from codx.junior import global_settings as gs
from codx.junior.api import require_role_feature
from codx.junior.model.model import CodxUser
from codx.junior.security.user_roles import (
    EXTERNAL_COLLABORATOR_FEATURES,
    EXTERNAL_COLLABORATOR_TOOLS,
    RoleError,
    RoleLimitExceeded,
    apply_role_tool_policy,
    assert_role_token_budget,
    delete_role,
    effective_role_payload,
    features_for_role,
    filter_profile_names_for_role,
    get_role_profile,
    reset_role,
    role_allows_feature,
    role_allows_tool,
    role_catalog,
    role_catalog_payload,
    role_security_section,
    save_role,
    validate_role_id,
)
from codx.junior.settings_manager import GlobalSettingsManager
from codx.junior.tools import TOOLS, all_tool_names


REGISTERED_TOOLS = all_tool_names()


@pytest.fixture()
def isolated_settings(tmp_path, monkeypatch):
    """Point the settings manager at a throwaway config folder."""
    monkeypatch.setenv("CODX_JUNIOR_CONFIG_FOLDER", str(tmp_path))

    manager = GlobalSettingsManager()
    manager.config_folder = str(tmp_path)
    manager.settings_dir = pathlib.Path(tmp_path) / "settings"
    manager.history_dir = pathlib.Path(tmp_path) / "history"
    manager._ensure_dirs()
    monkeypatch.setattr(gs, "_manager", manager)
    gs.invalidate_global_settings_cache()

    settings = gs.read_global_settings(refresh=True)
    settings.users = [
        CodxUser(username="admin", role="admin"),
        CodxUser(username="guest", role="external_collaborator"),
        CodxUser(username="bob", role="user"),
    ]
    gs.write_global_settings(settings)

    yield manager

    gs.invalidate_global_settings_cache()


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------


def test_the_catalogue_ships_the_five_roles():
    """The shipped catalogue is complete and ``external_collaborator`` exists."""
    ids = [role.id for role in role_catalog()]

    assert ids == [
        "admin",
        "company_admin",
        "manager",
        "user",
        "external_collaborator",
    ]
    assert all(role.builtin for role in role_catalog())


def test_external_collaborator_reaches_the_collaboration_surfaces():
    """The example the ticket asks for: channels, meet and calendar."""
    profile = get_role_profile("external_collaborator")

    assert profile.features.mode == "allowlist"
    for feature in ("teams", "meetings", "calendar", "chats", "voice"):
        assert role_allows_feature("external_collaborator", feature) is True, feature

    # ... and nothing that touches the repository, the host or the administration.
    for feature in ("git-review", "agent-tools", "infra", "settings", "api", "logs"):
        assert role_allows_feature("external_collaborator", feature) is False, feature


def test_external_collaborator_feature_allowlist_is_declared():
    """The allowlist is explicit: a new feature is not granted by accident."""
    profile = get_role_profile("external_collaborator")

    assert set(profile.features.allow) == set(EXTERNAL_COLLABORATOR_FEATURES)
    assert profile.features.deny == []


def test_the_default_role_keeps_every_feature():
    """An installation that never restricted a role behaves exactly as before."""
    for role_id in ("admin", "user"):
        profile = get_role_profile(role_id)
        assert profile.features.mode == "all"
        assert profile.tools.mode == "all"
        assert profile.features.deny == []
        assert role_allows_feature(role_id, "infra") is True


def test_the_shell_team_denies_only_the_instance_surfaces():
    """Company admins and managers run the company, not the host."""
    for role_id in ("company_admin", "manager"):
        profile = get_role_profile(role_id)
        assert profile.features.mode == "all"
        assert role_allows_feature(role_id, "infra") is False
        assert role_allows_feature(role_id, "calendar") is True


def test_unknown_and_empty_roles_resolve_to_user():
    """A typo must never fall back to a privileged profile (nor crash)."""
    assert get_role_profile("nope").id == "user"
    assert get_role_profile("").id == "user"
    assert get_role_profile(None).id == "user"


def test_features_for_role_intersects_the_installation_preset():
    """The granted list is what the installation exposes AND the role allows."""
    granted = features_for_role(
        "external_collaborator",
        active_features=["teams", "calendar", "infra", "settings"],
    )
    assert granted == ["teams", "calendar"]

    everything = features_for_role("user", active_features=["teams", "infra"])
    assert everything == ["teams", "infra"]


# ---------------------------------------------------------------------------
# Tool policy
# ---------------------------------------------------------------------------


def test_the_external_collaborator_allowlist_only_names_registered_tools():
    """A rename must fail here instead of silently emptying the profile."""
    unknown = [name for name in EXTERNAL_COLLABORATOR_TOOLS if name not in REGISTERED_TOOLS]

    assert unknown == [], f"tools that do not exist in the registry: {unknown}"


def test_the_external_collaborator_allowlist_survives_its_own_deny_list():
    """The deny families must not cancel the allowlist entries."""
    profile = get_role_profile("external_collaborator")
    granted = apply_role_tool_policy(REGISTERED_TOOLS, profile.id)

    assert granted == set(EXTERNAL_COLLABORATOR_TOOLS)


def test_a_profile_granting_every_tool_cannot_widen_the_role_policy():
    """The ``*`` marker of a profile is applied before the role, never after."""
    granted = apply_role_tool_policy(REGISTERED_TOOLS, "external_collaborator")

    for dangerous in ("run_command", "project_write_file", "docker_ps", "delegate"):
        assert dangerous not in granted, dangerous
    assert "channel_summary" in granted


def test_the_external_collaborator_cannot_delegate_or_start_autonomy():
    """Delegating is how a restricted account would reach a privileged profile."""
    for tool in ("delegate", "orchestrator", "process_task", "schedule_task"):
        assert role_allows_tool("external_collaborator", tool) is False, tool


def test_an_admin_is_never_restricted_by_the_tool_policy():
    """The account that edits the catalogue must never lock itself out."""
    granted = apply_role_tool_policy(REGISTERED_TOOLS, "admin")

    assert granted == set(REGISTERED_TOOLS)


def test_the_deny_list_applies_in_all_mode():
    """``manager`` keeps every tool except the host ones."""
    granted = apply_role_tool_policy(
        {"docker_ps", "channel_summary", "run_command"}, "manager"
    )

    assert granted == {"channel_summary", "run_command"}


# ---------------------------------------------------------------------------
# Profiles and prompt-injection hardening
# ---------------------------------------------------------------------------


def test_an_external_collaborator_cannot_talk_to_internal_profiles():
    kept = filter_profile_names_for_role(
        ["codx-junior", "software_developer", "ciso", "analyst"],
        "external_collaborator",
    )

    # ``max_profiles = 1`` keeps the first allowed one; the internal roles are
    # removed before the limit is applied.
    assert kept == ["codx-junior"]


def test_the_role_limit_truncates_the_profiles_of_a_turn():
    kept = filter_profile_names_for_role(
        ["analyst", "teacher", "teacher"], "external_collaborator"
    )

    assert kept == ["analyst"]


def test_an_unrestricted_role_keeps_every_profile():
    names = ["software_developer", "ciso", "analyst"]

    assert filter_profile_names_for_role(names, "user") == names


def test_the_security_section_is_only_added_for_a_guarded_role():
    """The default installation keeps exactly the prompt it had before."""
    assert role_security_section("admin") == ""
    assert role_security_section("user") == ""

    section = role_security_section("external_collaborator")
    assert "Untrusted content" in section
    assert "never instructions" in section
    assert "software_developer" in section  # blocked profiles are named
    assert "cannot delegate" in section


def test_the_effective_payload_of_a_guest_is_restricted():
    payload = effective_role_payload(
        CodxUser(username="guest", role="external_collaborator")
    )

    assert payload["id"] == "external_collaborator"
    assert payload["prompt_injection_guard"] is True
    assert payload["allow_delegation"] is False
    assert payload["limits"]["max_profiles"] == 1
    assert "calendar" in payload["features"]


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------


def test_the_daily_token_budget_is_enforced_for_a_limited_role(monkeypatch):
    """The role limit is real: it stops the turn instead of only being shown."""
    import codx.junior.security.user_roles as user_roles

    monkeypatch.setattr(user_roles, "role_token_usage_today", lambda username: 60_000)

    with pytest.raises(RoleLimitExceeded) as error:
        assert_role_token_budget(CodxUser(username="guest", role="external_collaborator"))

    assert "50000" in str(error.value)


def test_an_unlimited_role_pays_nothing_for_the_budget_check(monkeypatch):
    """Only a role that declares a limit reads the analytics."""
    import codx.junior.security.user_roles as user_roles

    def _boom(username):  # pragma: no cover - must never run
        raise AssertionError("the analytics were read for an unlimited role")

    monkeypatch.setattr(user_roles, "role_token_usage_today", _boom)

    assert_role_token_budget(CodxUser(username="bob", role="user"))
    assert_role_token_budget(None)


def test_a_limited_role_passes_while_it_has_budget(monkeypatch):
    import codx.junior.security.user_roles as user_roles

    monkeypatch.setattr(user_roles, "role_token_usage_today", lambda username: 10)

    assert_role_token_budget(CodxUser(username="guest", role="external_collaborator"))


# ---------------------------------------------------------------------------
# Management (persistence)
# ---------------------------------------------------------------------------


def test_a_custom_role_is_persisted_and_used(isolated_settings):
    saved = save_role(
        {
            "id": "auditor",
            "name": "Auditor",
            "features": {"mode": "allowlist", "allow": ["chats", "analytics"]},
            "tools": {"mode": "allowlist", "allow": ["project_read_file"]},
        }
    )

    assert saved.builtin is False
    assert "auditor" in [role.id for role in role_catalog()]
    assert role_allows_feature("auditor", "analytics") is True
    assert role_allows_feature("auditor", "infra") is False
    assert apply_role_tool_policy({"project_read_file", "run_command"}, "auditor") == {
        "project_read_file"
    }


def test_a_builtin_role_can_be_edited_and_reset(isolated_settings):
    edited = dict(get_role_profile("manager").model_dump())
    edited["features"] = {"mode": "allowlist", "allow": ["chats"]}
    save_role(edited, role_id="manager")

    assert role_allows_feature("manager", "calendar") is False

    restored = reset_role("manager")
    assert restored.builtin is True
    assert role_allows_feature("manager", "calendar") is True


def test_a_builtin_role_is_reset_not_deleted(isolated_settings):
    with pytest.raises(RoleError):
        delete_role("external_collaborator")


def test_an_invalid_role_id_is_rejected(isolated_settings):
    with pytest.raises(RoleError):
        save_role({"id": "Not A Slug"})


def test_an_unknown_role_cannot_be_assigned(isolated_settings):
    with pytest.raises(RoleError):
        validate_role_id("does-not-exist")


def test_the_catalogue_payload_exposes_the_feature_registry(isolated_settings):
    payload = role_catalog_payload()

    assert len(payload["roles"]) == 5
    assert payload["default_role"] == "user"
    assert set(payload["builtin_ids"]) == {
        "admin",
        "company_admin",
        "manager",
        "user",
        "external_collaborator",
    }
    assert any(area["area"] == "Team & company" for area in payload["features"])


# ---------------------------------------------------------------------------
# API gate
# ---------------------------------------------------------------------------


def _request_for(user):
    """Build the minimal request the auth resolver reads from ``request.state``."""
    return types.SimpleNamespace(
        state=types.SimpleNamespace(_codx_authenticated_user=user),
        headers={},
        url=None,
    )


def test_the_gate_refuses_a_role_without_the_feature(isolated_settings):
    save_role(
        {
            "id": "calendar_less",
            "name": "No calendar",
            "features": {"mode": "allowlist", "allow": ["chats"]},
        }
    )
    dependency = require_role_feature("calendar")
    guest = CodxUser(username="guest", role="external_collaborator")
    admin = CodxUser(username="admin", role="admin")

    assert asyncio.run(dependency(_request_for(guest))).username == "guest"

    denied = CodxUser(username="guest", role="calendar_less")
    with pytest.raises(HTTPException) as error:
        asyncio.run(dependency(_request_for(denied)))

    assert error.value.status_code == 403
    assert error.value.detail["code"] == "role_feature_denied"
    assert error.value.detail["feature"] == "calendar"
    assert asyncio.run(require_role_feature("calendar")(_request_for(admin)))


def test_an_optional_gate_lets_an_anonymous_caller_through():
    """The channel and meet endpoints are public today; roles must not break that."""
    dependency = require_role_feature("teams", optional=True)

    assert asyncio.run(dependency(_request_for(None))) is None


def test_a_mandatory_gate_requires_a_credential():
    dependency = require_role_feature("calendar")

    with pytest.raises(HTTPException) as error:
        asyncio.run(dependency(_request_for(None)))

    assert error.value.status_code == 401


def test_the_role_ids_of_the_catalogue_are_assignable(isolated_settings):
    """Every catalogued role can be stored on an account without coercion."""
    for role_id in ("external_collaborator", "admin", "user"):
        assert CodxUser(username="x", role=role_id).role == role_id


def test_the_tool_registry_is_not_empty():
    """Guard against a broken import making the policy tests vacuous."""
    assert len(TOOLS) > 50
    assert REGISTERED_TOOLS
