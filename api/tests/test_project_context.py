"""The project is the root: its context never contains a foreign project.

The company cleanup replaces the company-first product with a project-rooted
one. A project that owns linked projects behaves like a company used to, so
``build_project_context`` publishes the project, the projects it owns and their
content — and nothing else.

The critical property is the filtering, not the payload shape. A default
company document links **every** discovered project (that is what
``ensure_default_company`` does), so a context built by copying the company
would put the whole installation inside ``codx-junior-it``: the exact bug that
was reported. Every assertion below fails against a naive copy.

Graph (same as ``test_project_isolation.py``):

    codx-junior-it ── child ──► it-docs
         └── linked (read) ───► it-api

    codx-junior  (unrelated: same prefix, no link in either direction)
    billing      (unrelated)
"""

import importlib
from types import SimpleNamespace

import pytest

from codx.junior.company.manager import CompanyManager
from codx.junior.company.models import (
    Company,
    CompanyProject,
    CompanySpace,
    CompanyTeam,
    Mission,
)
from codx.junior.project import project_discover
from codx.junior.settings import CODXJuniorSettings

context = importlib.import_module("codx.junior.project.context")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
def build_project(project_id, project_name, path=None):
    return CODXJuniorSettings.model_construct(
        project_id=project_id,
        project_name=project_name,
        abs_project_path=path or f"/projects/{project_name}",
        project_path=path or f"/projects/{project_name}",
        codx_path=f"{path or f'/projects/{project_name}'}/.codx",
    )


GRAPH = {}


@pytest.fixture
def graph(monkeypatch):
    """A small project graph: one root with a child and a linked project."""
    projects = {
        "p-it": build_project("p-it", "codx-junior-it", "/projects/codx-junior-it"),
        "p-docs": build_project("p-docs", "it-docs", "/projects/codx-junior-it/docs"),
        "p-api": build_project("p-api", "it-api", "/projects/it-api"),
        "p-root": build_project("p-root", "codx-junior", "/projects/codx-junior"),
        "p-billing": build_project("p-billing", "billing", "/projects/billing"),
    }
    GRAPH.clear()
    GRAPH.update(projects)

    edges = {"p-it": {"children": ["p-docs"], "linked": ["p-api"]}}

    def fake_sub_projects(self):
        return [GRAPH[key] for key in edges.get(self.project_id, {}).get("children", [])]

    def fake_dependency_projects(self):
        return [GRAPH[key] for key in edges.get(self.project_id, {}).get("linked", [])]

    monkeypatch.setattr(
        CODXJuniorSettings, "get_sub_projects", fake_sub_projects, raising=True
    )
    monkeypatch.setattr(
        CODXJuniorSettings,
        "get_dependency_projects",
        fake_dependency_projects,
        raising=True,
    )
    # The endpoint resolves the requested project in the discovery catalogue.
    monkeypatch.setattr(
        project_discover, "find_all_projects", lambda force=False: dict(GRAPH)
    )
    return projects


@pytest.fixture
def company(graph):
    """The installation-wide company: it links EVERY discovered project."""
    return Company(
        id="company-default",
        name="codx-junior",
        slug="codx-junior",
        is_default=True,
        projects=[
            CompanyProject(project_id=project.project_id, name=project.project_name)
            for project in GRAPH.values()
        ],
        teams=[
            CompanyTeam(id="t-it", name="IT", project_ids=["p-it"]),
            CompanyTeam(id="t-api", name="API", project_ids=["p-api"]),
            CompanyTeam(id="t-billing", name="Billing", project_ids=["p-billing"]),
            CompanyTeam(id="t-any", name="Everyone"),
        ],
        missions=[
            Mission(id="m-it", title="Ship the IT site", project_id="p-it"),
            Mission(id="m-api", title="Ship the API", project_id="p-api"),
            Mission(id="m-billing", title="Bill the invoices", project_id="p-billing"),
            Mission(id="m-any", title="Company retro", project_id=""),
        ],
        spaces=[
            CompanySpace(id="s-it", name="IT space", project_ids=["p-it"]),
            CompanySpace(id="s-billing", name="Billing space", project_ids=["p-billing"]),
        ],
    )


@pytest.fixture(autouse=True)
def no_members(monkeypatch):
    """Keep the roster out of the assertions (it is user data, not scope data)."""
    monkeypatch.setattr(context, "manager_for_project", lambda: None)
    return []


# ---------------------------------------------------------------------------
# The project is the root
# ---------------------------------------------------------------------------
def test_the_project_is_the_root_of_its_context(graph, company):
    payload = context.build_project_context(graph["p-it"], company=company)

    assert payload["context_project_id"] == "p-it"
    assert payload["project"]["project_name"] == "codx-junior-it"
    # A project owns its scope, so its roots are itself.
    assert payload["root_project_ids"] == ["p-it"]


def test_the_scope_is_self_descendants_and_linked(graph, company):
    payload = context.build_project_context(graph["p-it"], company=company)

    assert payload["scope_project_ids"] == ["p-it", "p-docs", "p-api"]
    assert [project["project_name"] for project in payload["projects"]] == [
        "codx-junior-it",
        "it-docs",
        "it-api",
    ]
    assert payload["child_project_ids"] == ["p-docs"]
    assert payload["linked_project_ids"] == ["p-api"]


def test_the_context_never_lists_an_unrelated_project(graph, company):
    """THE regression: the default company links every project."""
    payload = context.build_project_context(graph["p-it"], company=company)

    listed = {project["project_id"] for project in payload["projects"]}
    assert "p-root" not in listed, "codx-junior is not part of codx-junior-it"
    assert "p-billing" not in listed
    assert set(payload["visible_project_ids"]) == {"p-it", "p-docs", "p-api"}


def test_the_context_never_publishes_foreign_content(graph, company):
    payload = context.build_project_context(graph["p-it"], company=company)

    assert {team["id"] for team in payload["teams"]} == {"t-it", "t-api", "t-any"}
    assert {mission["id"] for mission in payload["missions"]} == {
        "m-it",
        "m-api",
        "m-any",
    }
    assert {space["id"] for space in payload["spaces"]} == {"s-it"}


def test_shared_content_stays_in_the_context(graph, company):
    """A team/space that names no project, and a project-less mission, are the
    context's own — they are not another project's data."""
    payload = context.build_project_context(graph["p-it"], company=company)

    assert "t-any" in {team["id"] for team in payload["teams"]}
    assert "m-any" in {mission["id"] for mission in payload["missions"]}


def test_the_legacy_company_pointer_is_kept_for_the_migration(graph, company):
    payload = context.build_project_context(graph["p-it"], company=company)

    assert payload["company_id"] == "company-default"
    assert payload["company"]["is_default"] is True


def test_a_slim_context_has_no_company_content(graph):
    payload = context.build_project_context(
        graph["p-it"], include_content=False
    )

    assert payload["scope_project_ids"] == ["p-it", "p-docs", "p-api"]
    assert "teams" not in payload
    assert "missions" not in payload


# ---------------------------------------------------------------------------
# CompanyManager.for_project: the project resolves its own document
# ---------------------------------------------------------------------------
class FakeStore:
    """Minimal company store: the manager only lists, loads and resolves owners."""

    def __init__(self, companies):
        self._companies = {company.id: company for company in companies}

    def list_ids(self):
        return list(self._companies)

    def load(self, company_id):
        return self._companies[company_id]

    def owned_ids(self):
        return [
            company_id
            for company_id, company in self._companies.items()
            if company.project_id
        ]

    def owner_of_project(self, project_id):
        for company in self._companies.values():
            if company.project_id == project_id and company.status != "archived":
                return company
        return None

    def save(self, company):
        self._companies[company.id] = company
        return company

    def installation_lock(self, name="bootstrap"):
        from contextlib import nullcontext

        return nullcontext()


def test_for_project_prefers_the_projects_own_document(graph):
    default = Company(
        id="company-default",
        name="codx-junior",
        is_default=True,
        projects=[CompanyProject(project_id="p-it")],
    )
    own = Company(
        id="company-it",
        name="codx-junior-it",
        projects=[
            CompanyProject(project_id="p-it"),
            CompanyProject(project_id="p-api"),
        ],
    )
    manager = CompanyManager(store=FakeStore([default, own]))

    assert manager.for_project("p-it").id == "company-it"


def test_for_project_never_falls_back_to_the_default_company(graph):
    """The installation default is not a fallback: it mirrored every project."""
    default = Company(
        id="company-default",
        name="codx-junior",
        is_default=True,
        all_projects=True,
        projects=[CompanyProject(project_id="p-it")],
    )
    manager = CompanyManager(store=FakeStore([default]))

    assert manager.for_project("p-it") is None


def test_for_project_ignores_archived_companies(graph):
    archived = Company(
        id="company-old", name="old", status="archived",
        projects=[CompanyProject(project_id="p-it")],
    )
    manager = CompanyManager(store=FakeStore([archived]))

    assert manager.for_project("p-it") is None


# ---------------------------------------------------------------------------
# Resolution enforces the boundary
# ---------------------------------------------------------------------------
def test_resolving_a_neighbour_raises(graph):
    """Working in codx-junior-it, codx-junior is NOT reachable."""
    with pytest.raises(PermissionError):
        context.resolve_context_project(
            "p-root", active=graph["p-it"], projects=list(GRAPH.values())
        )


def test_resolving_a_name_prefix_is_not_a_match(graph):
    """`codx-junior` is not `codx-junior-it`: names match exactly."""
    settings = context.resolve_context_project(
        "codx-junior-it", active=graph["p-it"], projects=list(GRAPH.values())
    )
    assert settings is graph["p-it"]


def test_resolving_a_linked_project_is_allowed(graph):
    settings = context.resolve_context_project(
        "it-api", active=graph["p-it"], projects=list(GRAPH.values())
    )
    assert settings is graph["p-api"]


def test_resolving_an_unknown_project_returns_none(graph):
    assert (
        context.resolve_context_project(
            "nope", active=graph["p-it"], projects=list(GRAPH.values())
        )
        is None
    )


def test_without_a_context_any_catalogued_project_resolves(graph):
    settings = context.resolve_context_project("billing", projects=list(GRAPH.values()))
    assert settings is graph["p-billing"]


# ---------------------------------------------------------------------------
# The HTTP surface
# ---------------------------------------------------------------------------
class FakeRequest:
    def __init__(self, settings=None):
        self.state = SimpleNamespace(
            codx_junior_session=(
                SimpleNamespace(settings=settings) if settings is not None else None
            )
        )


def test_the_endpoint_publishes_the_project_context(graph, company, monkeypatch):
    api_projects = importlib.import_module("codx.junior.api.projects")
    monkeypatch.setattr(
        api_projects, "resolve_context_project",
        lambda reference, active=None, user=None: graph["p-it"],
    )
    payload = api_projects.get_project_context(
        "p-it", FakeRequest(settings=graph["p-it"]), include_content=False, user=None
    )

    assert payload["context_project_id"] == "p-it"
    assert payload["scope_project_ids"] == ["p-it", "p-docs", "p-api"]


def test_the_endpoint_refuses_a_project_outside_the_scope(graph):
    from fastapi import HTTPException

    api_projects = importlib.import_module("codx.junior.api.projects")
    with pytest.raises(HTTPException) as error:
        api_projects.get_project_context(
            "p-root", FakeRequest(settings=graph["p-it"]), user=None
        )

    assert error.value.status_code == 403


def test_the_endpoint_answers_404_for_an_unknown_project(graph):
    from fastapi import HTTPException

    api_projects = importlib.import_module("codx.junior.api.projects")
    with pytest.raises(HTTPException) as error:
        api_projects.get_project_context(
            "nope", FakeRequest(settings=graph["p-it"]), user=None
        )

    assert error.value.status_code == 404
