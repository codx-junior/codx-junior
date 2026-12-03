"""The project owns its content: no installation-wide company document.

The company used to be the root entity and ``ensure_default_company`` linked
**every** discovered project to one document. That document was a shadow
catalogue of the installation: any screen that read it could enumerate the
projects of somebody else.

Phase 4 removes the root: a project is the container of its own teams, missions
and spaces, stored inside ``<project>/.codx/company`` so the content travels
with the project. The default document is no longer provisioned at boot, no
longer mirrors the catalogue, and is **never** used as a fallback.

Every assertion below fails against the company-first behaviour.
"""

import json
import os

import pytest

from codx.junior.company.manager import CompanyManager
from codx.junior.company.models import (
    Company,
    CompanyProject,
    CompanySpace,
    CompanyTeam,
    Mission,
)
from codx.junior.company.store import CompanyStore
from codx.junior.model.user import CompanyMembership, ProjectMembership


def catalog(*projects):
    """Build the project catalog the manager reads."""
    return [
        {
            "project_id": project_id,
            "project_name": name,
            "project_path": f"/projects/{name}",
            "codx_path": f"/projects/{name}/.codx",
        }
        for project_id, name in projects
    ]


@pytest.fixture
def projects():
    return catalog(("p-it", "codx-junior-it"), ("p-billing", "billing"))


@pytest.fixture
def manager(tmp_path, projects, monkeypatch):
    """A manager over a throw-away companies root with a fixed catalog."""
    monkeypatch.setenv("CODX_JUNIOR_COMPANIES_PATH", str(tmp_path / "companies"))
    return CompanyManager(
        root_path=str(tmp_path / "companies"),
        projects_provider=lambda: projects,
        users_provider=lambda: [],
        profiles_provider=lambda project_ids=None: [],
    )


# ---------------------------------------------------------------------------
# The content lives inside the project
# ---------------------------------------------------------------------------
def test_the_document_is_stored_inside_the_project(manager, tmp_path):
    project_path = tmp_path / "codx-junior-it"
    project_path.mkdir()

    company = manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )

    document = os.path.join(
        str(project_path), ".codx", "company", company.id, "company.json"
    )
    assert os.path.isfile(document), "the project content lives in <project>/.codx"
    with open(document, encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["project_id"] == "p-it"
    assert payload["project_path"] == str(project_path)


def test_the_document_is_not_in_the_installation_root(manager, tmp_path):
    project_path = tmp_path / "codx-junior-it"
    project_path.mkdir()

    company = manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )

    global_document = os.path.join(str(tmp_path / "companies"), company.id)
    assert not os.path.isdir(global_document)


def test_asking_twice_returns_the_same_document(manager, tmp_path):
    project_path = tmp_path / "codx-junior-it"
    project_path.mkdir()

    first = manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )
    second = manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )

    assert first.id == second.id
    assert len(manager.list_companies(ensure_default=False)) == 1


def test_two_projects_get_two_documents(manager, tmp_path):
    it_path = tmp_path / "codx-junior-it"
    billing_path = tmp_path / "billing"
    it_path.mkdir()
    billing_path.mkdir()

    it = manager.ensure_project_company(
        "p-it", project_path=str(it_path), project_name="codx-junior-it"
    )
    billing = manager.ensure_project_company(
        "p-billing", project_path=str(billing_path), project_name="billing"
    )

    assert it.id != billing.id
    assert it.project_id == "p-it"
    assert billing.project_id == "p-billing"
    assert it.team("t-shared") is None


def test_a_project_cannot_resolve_a_neighbours_document(manager, tmp_path):
    it_path = tmp_path / "codx-junior-it"
    billing_path = tmp_path / "billing"
    it_path.mkdir()
    billing_path.mkdir()
    billing = manager.ensure_project_company(
        "p-billing", project_path=str(billing_path), project_name="billing"
    )

    assert manager.for_project("p-it") is None
    assert manager.for_project("p-billing").id == billing.id


# ---------------------------------------------------------------------------
# The default document is not a catalogue any more
# ---------------------------------------------------------------------------
def test_the_default_company_links_no_project(manager, projects):
    company = manager.ensure_default_company()

    assert company.is_default is True
    assert company.projects == [], "the default must not mirror the installation"
    assert company.all_projects is False
    assert manager.visible_project_ids(company) == []


def test_the_default_is_not_returned_for_a_project(manager):
    default = manager.ensure_default_company()
    default.projects = [CompanyProject(project_id="p-it")]
    manager.store.save(default)

    assert manager.for_project("p-it") is None


def test_boot_does_not_rebuild_the_catalogue(manager, monkeypatch, tmp_path):
    """Two bootstraps with a growing catalog never link a project."""
    manager.ensure_default_company()
    monkeypatch.setattr(
        manager,
        "_projects_provider",
        lambda: catalog(("p-it", "codx-junior-it"), ("p-new", "brand-new")),
    )

    company = manager.ensure_default_company()

    assert company.projects == []


# ---------------------------------------------------------------------------
# Adoption: the project's share of a legacy document is not lost
# ---------------------------------------------------------------------------
def legacy_company():
    """The installation-wide document an existing installation has today."""
    return Company(
        id="company-default",
        name="codx-junior",
        slug="codx-junior",
        is_default=True,
        all_projects=True,
        projects=[
            CompanyProject(project_id="p-it"),
            CompanyProject(project_id="p-billing"),
        ],
        teams=[
            CompanyTeam(id="t-it", name="IT", project_ids=["p-it"]),
            CompanyTeam(id="t-billing", name="Billing", project_ids=["p-billing"]),
        ],
        missions=[
            Mission(id="m-it", title="Ship the IT site", project_id="p-it"),
            Mission(id="m-billing", title="Bill", project_id="p-billing"),
        ],
        spaces=[
            CompanySpace(id="s-it", name="IT", project_ids=["p-it"]),
            CompanySpace(id="s-billing", name="Billing", project_ids=["p-billing"]),
        ],
    )


def test_the_project_adopts_only_its_share(manager, tmp_path):
    project_path = tmp_path / "codx-junior-it"
    project_path.mkdir()
    manager.store.save(legacy_company())

    company = manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )

    assert {team.id for team in company.teams} == {"t-it"}
    assert {mission.id for mission in company.missions} == {"m-it"}
    assert {space.id for space in company.spaces} == {"s-it"}


def test_the_adoption_never_copies_a_foreign_team(manager, tmp_path):
    project_path = tmp_path / "codx-junior-it"
    project_path.mkdir()
    manager.store.save(legacy_company())

    company = manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )

    assert company.team("t-billing") is None
    assert "adopted:company-default" in company.tags


def test_the_legacy_document_still_exists_after_the_adoption(manager, tmp_path):
    """The split is additive: nothing is deleted from the old document."""
    project_path = tmp_path / "codx-junior-it"
    project_path.mkdir()
    manager.store.save(legacy_company())

    manager.ensure_project_company(
        "p-it", project_path=str(project_path), project_name="codx-junior-it"
    )

    legacy = manager.store.load("company-default")
    assert {team.id for team in legacy.teams} == {"t-it", "t-billing"}


# ---------------------------------------------------------------------------
# Identity
# ---------------------------------------------------------------------------
def test_company_membership_is_project_membership():
    assert CompanyMembership is ProjectMembership
    membership = ProjectMembership(company_id="project-1", role="admin")
    assert membership.is_admin is True
    assert membership.company_id == "project-1"
