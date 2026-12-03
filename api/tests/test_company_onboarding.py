"""Default-company provisioning and the onboarding wizard state.

The company is optional content of a project. The wizard used to be the
first-run **gate** — on a fresh installation with no company the product stayed
locked until the owner finished it. That gate is gone: the PROJECT is the root,
an installation unlocks as soon as it has a project (``/api/setup/status``), and
every payload here answers ``setup_required=False`` whatever the document says.
Provisioning itself must stay idempotent even with several API workers.
"""

import threading

import pytest

from codx.junior.company.manager import (
    AUTO_DEFAULT_DESCRIPTION,
    DEFAULT_COMPANY_NAME,
    DEFAULT_COMPANY_SLUG,
    CompanyManager,
)
from codx.junior.company.onboarding import build_status, merge_state


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "CODX_JUNIOR_COMPANIES_PATH", str(tmp_path / "companies")
    )
    # These tests describe the company document, so the shell switch is forced
    # on where the payload reads it. `CODX_JUNIOR_ACTIVE_FEATURES` is a raw
    # feature list, not a profile name, so setting it to "all" yields no company
    # feature at all; the shell switch is patched where the payload reads it.
    # `company_enabled()` itself is covered by test_features.py.
    monkeypatch.delenv("CODX_JUNIOR_ACTIVE_FEATURES", raising=False)
    monkeypatch.setattr(
        "codx.junior.company.onboarding.company_feature_enabled", lambda: True
    )


def _manager():
    return CompanyManager(
        projects_provider=lambda: [],
        users_provider=lambda: [],
        profiles_provider=lambda project_ids=None: [],
        project_settings_provider=lambda project_id: None,
    )


def _company_summary(**overrides):
    summary = {
        "id": "cmp-test",
        "name": "codx-junior",
        "slug": "codx-junior",
        "description": AUTO_DEFAULT_DESCRIPTION,
        "is_default": True,
        "auto_sync_projects": True,
        "all_projects": True,
        "logo": "",
        "counts": {"teams": 0, "missions": 0},
        "project_ids": [],
    }
    summary.update(overrides)
    return summary


# ---------------------------------------------------------------------------
# Provisioning
# ---------------------------------------------------------------------------


def test_a_fresh_install_creates_the_codx_junior_default():
    manager = _manager()

    company = manager.ensure_default_company(actor="system")

    assert company.name == DEFAULT_COMPANY_NAME == "codx-junior"
    assert company.slug == DEFAULT_COMPANY_SLUG == "codx-junior"
    assert company.is_default is True
    # The project is the root of the product: the auto-provisioned document links
    # NO project. It is not a mirror of the installation any more.
    assert company.all_projects is False
    # Idempotent: the second call never creates another company.
    again = manager.ensure_default_company(actor="system")
    assert again.id == company.id
    assert len(manager.list_companies(include_archived=True)) == 1


def test_concurrent_bootstraps_create_exactly_one_default():
    """Two API workers seeing an empty store must not each create a company."""
    barrier = threading.Barrier(8)
    results = []
    errors = []

    def bootstrap():
        try:
            manager = _manager()
            barrier.wait(timeout=10)
            results.append(manager.ensure_default_company(actor="system").id)
        except Exception as ex:  # pragma: no cover - surfaced below
            errors.append(ex)

    threads = [threading.Thread(target=bootstrap) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert not errors
    assert len(set(results)) == 1
    manager = _manager()
    companies = manager.list_companies(include_archived=True)
    assert len(companies) == 1
    assert companies[0]["is_default"] is True


def test_a_legacy_acme_default_is_renamed_to_codx_junior():
    manager = _manager()
    legacy = manager.create_company(
        {
            "name": "ACME",
            "slug": "acme",
            "description": AUTO_DEFAULT_DESCRIPTION,
            "is_default": True,
            "auto_sync_projects": True,
            "all_projects": False,
            "tags": ["default"],
        },
        actor="system",
    )

    migrated = manager.ensure_default_company(actor="system")

    assert migrated.id == legacy.id
    assert migrated.name == "codx-junior"
    assert migrated.slug == "codx-junior"
    # Renamed, but still a placeholder: it links no project.
    assert migrated.all_projects is False


def test_an_owner_configured_default_keeps_its_name():
    manager = _manager()
    custom = manager.create_company(
        {
            "name": "Acme Studio",
            "description": "The studio that builds the product",
            "is_default": True,
            "auto_sync_projects": False,
            "all_projects": False,
            "tags": ["default"],
        },
        actor="owner",
    )

    unchanged = manager.ensure_default_company(actor="owner")

    assert unchanged.id == custom.id
    assert unchanged.name == "Acme Studio"
    assert unchanged.slug == "acme-studio"


def test_duplicate_defaults_are_reconciled_to_one():
    manager = _manager()
    first = manager.create_company(
        {
            "name": "codx-junior",
            "slug": "codx-junior",
            "description": AUTO_DEFAULT_DESCRIPTION,
            "is_default": True,
            "all_projects": True,
            "tags": ["default"],
        },
        actor="system",
    )
    second = manager.create_company(
        {
            "name": "ACME",
            "slug": "acme",
            "description": AUTO_DEFAULT_DESCRIPTION,
            "is_default": True,
            "all_projects": True,
            "tags": ["default"],
        },
        actor="system",
    )

    canonical = manager.ensure_default_company(actor="system")

    assert canonical.id == first.id
    reloaded = manager.get_company(second.id)
    assert reloaded.is_default is False
    assert reloaded.status == "archived"
    visible = manager.list_companies(include_archived=False)
    assert [item["id"] for item in visible] == [first.id]


def test_an_existing_non_default_company_is_adopted_as_the_default():
    manager = _manager()
    existing = manager.create_company(
        {"name": "Legacy Company", "description": "Kept as is"}, actor="owner"
    )

    adopted = manager.ensure_default_company(actor="owner")

    assert adopted.id == existing.id
    assert adopted.is_default is True
    assert adopted.name == "Legacy Company"
    assert adopted.auto_sync_projects is False


# ---------------------------------------------------------------------------
# Company state is never a gate
# ---------------------------------------------------------------------------


def test_a_company_less_installation_is_never_locked():
    """The PROJECT is the root: having no company must not close the product."""
    merge_state({"status": "pending"}, actor="tester")
    status = build_status([])
    assert status["setup_required"] is False
    assert status["needs_setup"] is False
    assert status["skippable"] is True
    assert status["has_companies"] is False


def test_a_placeholder_default_does_not_block_the_workspace():
    merge_state({"status": "pending"}, actor="tester")
    status = build_status([_company_summary()])
    assert status["needs_setup"] is False
    assert status["setup_required"] is False
    assert status["default_configured"] is False


def test_a_configured_default_is_reported_as_configured():
    merge_state({"status": "pending"}, actor="tester")
    configured = _company_summary(
        name="Acme Studio",
        description="The studio that builds the product",
        auto_sync_projects=False,
        all_projects=False,
    )
    status = build_status([configured])
    assert status["needs_setup"] is False
    assert status["default_configured"] is True


def test_a_legacy_skip_does_not_reopen_anything():
    """A skipped document is neither a finish nor a gate."""
    merge_state({"status": "skipped"}, actor="tester")
    status = build_status([_company_summary()])
    assert status["setup_required"] is False
    assert status["needs_setup"] is False
    assert status["completed"] is False


def test_the_workspace_profile_reports_no_company_mode(monkeypatch):
    """0.0.1 defaults to `core`: no company shell, and never a gate."""
    monkeypatch.setattr(
        "codx.junior.company.onboarding.company_feature_enabled", lambda: False
    )

    status = build_status([_company_summary()])

    assert status["company_mode"] is False
    assert status["setup_required"] is False
    assert status["needs_setup"] is False
    assert status["skippable"] is True


def test_finishing_the_wizard_is_reported_as_completed():
    merge_state({"status": "completed"}, actor="tester")
    status = build_status([_company_summary()])
    assert status["setup_required"] is False
    assert status["needs_setup"] is False
    assert status["completed"] is True
    assert status["skippable"] is True


def test_finishing_records_the_configured_company():
    merge_state(
        {"status": "completed", "company_id": "cmp-test"},
        actor="tester",
    )
    status = build_status([_company_summary()])
    assert status["completed"] is True
    assert status["setup_required"] is False


def test_finishing_records_when_the_wizard_was_completed():
    state = merge_state({"status": "completed"}, actor="tester")
    assert state["completed_at"], "completion must be auditable"
    assert merge_state({"reset": True}, actor="tester")["completed_at"] == ""


def test_a_completed_installation_is_not_relocked_by_a_re_run():
    """Skip/pending patches cannot downgrade a finished wizard; reset can."""
    merge_state({"status": "completed"}, actor="tester")
    skipped = merge_state({"status": "skipped"}, actor="tester")
    assert skipped["status"] == "completed"
    assert skipped["completed_at"]
    assert build_status([_company_summary()])["setup_required"] is False
    pending = merge_state({"status": "pending"}, actor="tester")
    assert pending["status"] == "completed"
    # Restarting the wizard is an explicit product action, never a side effect.
    reset = merge_state({"reset": True}, actor="tester")
    assert reset["status"] == "pending"
    assert reset["completed_at"] == ""


def test_an_upgrade_with_a_configured_company_is_never_locked_out():
    """Installs that predate the wizard keep working: no company basics to ask."""
    merge_state({"status": "pending"}, actor="tester")
    configured = _company_summary(
        name="Acme Studio",
        description="The studio that builds the product",
        auto_sync_projects=False,
        all_projects=False,
    )
    status = build_status([configured])
    assert status["setup_required"] is False
    assert status["needs_setup"] is False


def test_deleting_the_completed_company_invalidates_the_completion_only():
    """The completion stops counting; the workspace was never gated on it."""
    merge_state(
        {"status": "completed", "company_id": "cmp-deleted"},
        actor="tester",
    )
    status = build_status([_company_summary()])
    assert status["completed"] is False
    assert status["setup_required"] is False


def test_an_empty_catalogue_after_a_completed_wizard_is_still_usable():
    merge_state({"status": "completed"}, actor="tester")
    status = build_status([])
    assert status["needs_setup"] is False
    assert status["setup_required"] is False
    assert status["completed"] is False


def test_a_deployment_named_default_is_still_a_placeholder(monkeypatch):
    """The configured default name is not an owner edit — and gates nothing."""
    monkeypatch.setenv("CODX_JUNIOR_DEFAULT_COMPANY_NAME", "MyOrg")
    merge_state({"status": "pending"}, actor="tester")
    status = build_status([_company_summary(name="MyOrg")])
    assert status["default_configured"] is False
    assert status["setup_required"] is False


def test_the_project_policy_is_not_a_configuration_signal():
    """A document that links nothing is the DEFAULT now, not a setup decision.

    The PROJECT is the root of the product, so a workspace document links its own
    projects instead of mirroring the installation: ``all_projects`` and
    ``auto_sync_projects`` are both False on a fresh install. Reading them as
    "the owner configured this" closed the wizard gate on every new
    installation; only a human edit (description, brand, name, content) counts.
    """
    merge_state({"status": "pending"}, actor="tester")
    fresh = _company_summary(auto_sync_projects=False, all_projects=False)
    status = build_status([fresh])
    assert status["default_configured"] is False
    assert status["needs_setup"] is False


def test_only_the_default_company_is_reported_as_default():
    merge_state({"status": "pending"}, actor="tester")
    placeholder_other = _company_summary(
        id="cmp-other", name="codx-junior", is_default=False
    )
    configured_default = _company_summary(
        id="cmp-default",
        name="Codx Junior Cloud",
        description="The company that runs the platform",
        auto_sync_projects=False,
        all_projects=False,
    )
    status = build_status([placeholder_other, configured_default])
    assert status["default_company"]["id"] == "cmp-default"
    assert status["default_configured"] is True
    assert status["needs_setup"] is False


def test_a_missing_default_is_reported_as_unconfigured():
    merge_state({"status": "pending"}, actor="tester")
    only_other = _company_summary(
        id="cmp-other",
        name="Another company",
        description="Something",
        is_default=False,
    )
    status = build_status([only_other])
    assert status["default_company"] is None
    assert status["default_configured"] is False
    assert status["needs_setup"] is False
