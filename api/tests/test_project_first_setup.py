"""The first-run gate is a PROJECT gate, never a company gate.

``POST /api/companies/onboarding`` used to answer ``setup_required=True`` on
every fresh installation — no company at all, or the auto-provisioned
placeholder — and the shell refused to render until the owner named a company.
The PROJECT is the root of the product, so the only first-run requirement is
that a project exists: ``GET /api/setup/status`` answers
``needs_setup = projects == 0``.

These tests pin both halves of that contract: the surviving project gate, and
the fact that no company document can re-lock what the project gate opened.
"""

import pytest

import codx.junior.api.setup as setup_api
from codx.junior.company.manager import AUTO_DEFAULT_DESCRIPTION
from codx.junior.company.onboarding import build_status


@pytest.fixture(autouse=True)
def _isolated_root(tmp_path, monkeypatch):
    monkeypatch.setenv("CODX_JUNIOR_COMPANIES_PATH", str(tmp_path / "companies"))
    monkeypatch.delenv("CODX_JUNIOR_ACTIVE_FEATURES", raising=False)
    # The company shell is forced ON on purpose: the point is that even with the
    # shell visible, a company document never gates the product.
    monkeypatch.setattr(
        "codx.junior.company.onboarding.company_feature_enabled", lambda: True
    )
    monkeypatch.setattr(
        setup_api,
        "describe_features",
        lambda: {"profile": "core", "version": "0.0.1", "company": False},
    )


def _projects(monkeypatch, count):
    """Pretend the installation discovered `count` projects."""
    monkeypatch.setattr(
        setup_api,
        "find_all_projects",
        lambda: {f"project-{index}": object() for index in range(count)},
    )
    # The wizard payload must not depend on any AI provider settings.
    monkeypatch.setattr(setup_api, "_ai_state", lambda: {"configured": False})


def _placeholder_default():
    """The auto-provisioned default company, untouched by the owner."""
    return {
        "id": "cmp-test",
        "name": "codx-junior",
        "slug": "codx-junior",
        "description": AUTO_DEFAULT_DESCRIPTION,
        "is_default": True,
        "logo": "",
        "counts": {"teams": 0, "missions": 0},
        "project_ids": [],
    }


def test_a_project_less_installation_is_the_only_first_run_gate(monkeypatch):
    _projects(monkeypatch, 0)

    status = setup_api.setup_status()

    assert status["projects"] == 0
    assert status["needs_setup"] is True


def test_a_company_less_installation_with_a_project_is_usable(monkeypatch):
    """The reported symptom: a fresh space demanded a company before any use."""
    _projects(monkeypatch, 1)

    status = setup_api.setup_status()

    assert status["projects"] == 1
    assert status["needs_setup"] is False
    # And the company payload agrees with it instead of contradicting it.
    assert build_status([])["setup_required"] is False


def test_no_company_document_can_re_lock_a_project_rooted_install(monkeypatch):
    _projects(monkeypatch, 3)

    assert setup_api.setup_status()["needs_setup"] is False
    for companies in ([], [_placeholder_default()]):
        payload = build_status(companies)
        assert payload["setup_required"] is False
        assert payload["needs_setup"] is False
        assert payload["skippable"] is True
