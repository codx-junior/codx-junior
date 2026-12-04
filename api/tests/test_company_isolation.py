"""The company surface answers only for the project that owns the document.

A company document used to be **global**: ``/api/companies`` listed every
document of the installation, ``GET /api/companies/{id}/snapshot`` answered for
any id, and the module said so in its own header ("the company is global, so
these endpoints do not require a project session"). Once the project became the
root and the document moved into ``<project>/.codx/company``, that rule turned
into the last hole in project isolation: a request running in
``codx-junior-it`` could read the containers of every other project simply by
naming their id.

Every assertion here fails against the company-era behaviour:

* the catalogue is filtered by ``get_isolation_scope`` and never provisions the
  installation-wide default document on a read,
* an id outside the scope is a ``403`` — and a document that belongs to no
  project at all is outside *every* scope,
* the gate is mounted at the router level, so a new company route inherits it,
* the dashboard payload travels with the project context, which is what lets the
  screens stop addressing the document by id.

Graph (same as ``test_project_isolation.py`` / ``test_project_context.py``):

    codx-junior-it ── child ──► it-docs
         └── linked (read) ───► it-api

    codx-junior  (unrelated: same prefix, no link in either direction)
    billing      (unrelated)
"""

import importlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from codx.junior.company.models import Company, CompanyProject
from codx.junior.project import project_discover
from codx.junior.settings import CODXJuniorSettings

context = importlib.import_module("codx.junior.project.context")
company_api = importlib.import_module("codx.junior.api.company")
company_tickets = importlib.import_module("codx.junior.api.company_tickets")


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

    monkeypatch.setattr(
        CODXJuniorSettings,
        "get_sub_projects",
        lambda self: [
            GRAPH[key] for key in edges.get(self.project_id, {}).get("children", [])
        ],
        raising=True,
    )
    monkeypatch.setattr(
        CODXJuniorSettings,
        "get_dependency_projects",
        lambda self: [
            GRAPH[key] for key in edges.get(self.project_id, {}).get("linked", [])
        ],
        raising=True,
    )
    monkeypatch.setattr(
        project_discover, "find_all_projects", lambda force=False: dict(GRAPH)
    )
    return projects


@pytest.fixture(autouse=True)
def no_members(monkeypatch):
    """Keep the roster out of the assertions (it is user data, not scope data)."""
    monkeypatch.setattr(context, "manager_for_project", lambda: None)


def owned(project_id, **kwargs):
    """A document the *project_id* owns (``<project>/.codx/company``)."""
    return Company(
        id=f"company-{project_id}",
        name=f"{project_id}-container",
        slug=f"{project_id}-container",
        project_id=project_id,
        project_path=f"/projects/{project_id}",
        **kwargs,
    )


def request_for(settings, path_params=None):
    """A request the app would hand to a company route."""
    session = SimpleNamespace(settings=settings) if settings is not None else None
    return SimpleNamespace(
        path_params=dict(path_params or {}),
        state=SimpleNamespace(codx_junior_session=session),
    )


# ---------------------------------------------------------------------------
# The document belongs to a project
# ---------------------------------------------------------------------------
def test_a_document_is_attributed_to_its_owner(graph):
    document = owned("p-it")

    assert context.company_project_ids(document) == {"p-it"}


def test_a_legacy_document_is_attributed_to_the_projects_it_links(graph):
    legacy = Company(
        id="company-default",
        name="codx-junior",
        slug="codx-junior",
        is_default=True,
        projects=[CompanyProject(project_id="p-it"), CompanyProject(project_id="p-api")],
    )

    assert context.company_project_ids(legacy) == {"p-it", "p-api"}


def test_a_summary_is_attributed_like_its_document(graph):
    """``/companies`` answers summaries: the scope check reads ``project_ids``.

    The regression: ``Company.summary()`` publishes the links as ``project_ids``
    (a list of ids) and the owner as ``project_id``, while the check read only
    ``projects``. A summary was therefore attributable to nothing, so the
    catalogue filtered EVERY company out and the Sandbox wizard found no company
    to hang its coworking space from.
    """
    document = owned("p-it")
    document.projects.append(CompanyProject(project_id="p-api"))

    summary = document.summary()

    assert context.company_project_ids(summary) == {"p-it", "p-api"}
    assert context.is_company_in_project_scope(summary, GRAPH["p-it"]) is True
    assert context.is_company_in_project_scope(summary, GRAPH["p-api"]) is True
    assert context.is_company_in_project_scope(summary, GRAPH["p-billing"]) is False


def test_a_summary_with_no_project_stays_out_of_every_scope(graph):
    """An installation-wide catalogue is still nobody's document."""
    summary = Company(
        id="company-default", name="codx-junior", slug="codx-junior", is_default=True
    ).summary()

    assert context.company_project_ids(summary) == set()
    assert context.is_company_in_project_scope(summary, GRAPH["p-it"]) is False


def test_the_owned_document_is_in_scope(graph):
    assert context.is_company_in_project_scope(owned("p-it"), GRAPH["p-it"]) is True


def test_a_linked_project_reaches_its_own_document(graph):
    """Linked projects stay reachable: the scope is not "only myself"."""
    assert context.is_company_in_project_scope(owned("p-api"), GRAPH["p-it"]) is True


def test_a_distinct_project_document_is_out_of_scope(graph):
    """The reported symptom: a neighbour's container is never readable."""
    assert context.is_company_in_project_scope(owned("p-billing"), GRAPH["p-it"]) is False
    assert context.is_company_in_project_scope(owned("p-root"), GRAPH["p-it"]) is False


def test_a_document_with_no_project_is_out_of_every_scope(graph):
    """An installation-wide catalogue cannot be claimed by any project."""
    legacy = Company(id="company-default", name="codx-junior", slug="codx-junior")

    assert context.is_company_in_project_scope(legacy, GRAPH["p-it"]) is False


def test_without_a_project_context_nothing_is_narrowed(graph):
    """Login / bootstrap has no project to isolate against."""
    assert context.is_company_in_project_scope(owned("p-billing"), None) is True


# ---------------------------------------------------------------------------
# Resolving a document by id refuses a neighbour
# ---------------------------------------------------------------------------
@pytest.fixture
def store(graph, monkeypatch):
    """A manager whose store holds one document per project."""
    documents = {f"company-{pid}": owned(pid) for pid in GRAPH}
    documents["company-default"] = Company(
        id="company-default", name="codx-junior", slug="codx-junior", is_default=True
    )

    class FakeManager:
        def get_company(self, company_id):
            document = documents.get(company_id)
            if document is None:
                raise KeyError(company_id)
            return document

        def snapshot(self, company_id, journal_limit=30):
            return {"company": {"id": company_id}, "teams": [], "missions": []}

    monkeypatch.setattr(context, "manager_for_project", lambda: FakeManager())
    return documents


def test_resolving_a_neighbour_raises(graph, store):
    with pytest.raises(PermissionError):
        context.assert_company_in_project_scope("company-p-billing", GRAPH["p-it"])


def test_resolving_an_unattributable_document_raises(graph, store):
    with pytest.raises(PermissionError):
        context.assert_company_in_project_scope("company-default", GRAPH["p-it"])


def test_resolving_the_owned_document_succeeds(graph, store):
    document = context.assert_company_in_project_scope("company-p-it", GRAPH["p-it"])

    assert document.id == "company-p-it"


def test_resolving_an_unknown_id_is_not_a_permission_error(graph, store):
    """An unknown document is the route's 404, not a 403."""
    assert context.assert_company_in_project_scope("nope", GRAPH["p-it"]) is None


# ---------------------------------------------------------------------------
# The gate is mounted on the routers
# ---------------------------------------------------------------------------
def test_the_company_router_mounts_the_isolation_gate():
    names = [
        getattr(dependency.dependency, "__name__", "")
        for dependency in company_api.router.dependencies
    ]

    assert "enforce_project_isolation" in names


def test_the_ticket_router_mounts_the_isolation_gate():
    names = [
        getattr(dependency.dependency, "__name__", "")
        for dependency in company_tickets.router.dependencies
    ]

    assert "enforce_project_isolation" in names


def test_every_id_scoped_route_inherits_the_gate():
    """A new company route is isolated by construction, not by remembering."""
    scoped = [
        route
        for route in company_api.router.routes
        if "{company_id}" in getattr(route, "path", "")
    ]

    assert scoped, "the company router should have id-scoped routes"
    for route in scoped:
        calls = [
            getattr(dependency, "call", None)
            for dependency in route.dependant.dependencies
        ]
        assert company_api.enforce_project_isolation in calls, route.path


def test_the_gate_refuses_a_foreign_company(graph, store):
    request = request_for(GRAPH["p-it"], {"company_id": "company-p-billing"})

    with pytest.raises(HTTPException) as failure:
        company_api.enforce_project_isolation(request)

    assert failure.value.status_code == 403


def test_the_gate_lets_the_owned_company_through(graph, store):
    request = request_for(GRAPH["p-it"], {"company_id": "company-p-it"})

    assert company_api.enforce_project_isolation(request) is None


def test_the_gate_is_a_no_op_without_a_project_context(graph, store):
    request = request_for(None, {"company_id": "company-p-billing"})

    assert company_api.enforce_project_isolation(request) is None


def test_the_gate_ignores_routes_without_a_company_id(graph, store):
    """``/companies`` and ``/companies/onboarding`` are catalogues, not ids."""
    request = request_for(GRAPH["p-it"], {})

    assert company_api.enforce_project_isolation(request) is None


# ---------------------------------------------------------------------------
# The catalogue is scoped, and reading it provisionates nothing
# ---------------------------------------------------------------------------
@pytest.fixture
def catalogue(graph, monkeypatch):
    """A manager whose catalogue holds one document per project.

    The payload is the real one: every document is serialised with
    ``Company.summary()``, which is what ``GET /api/companies`` answers and what
    the scope check runs over. Hand-written dicts let the shape drift away from
    the check once — summaries publish the links as ``project_ids``, the check
    read only ``projects`` — and the catalogue then listed no company at all.
    """
    documents = [owned(project_id).summary() for project_id in GRAPH] + [
        Company(
            id="company-default",
            name="codx-junior",
            slug="codx-junior",
            is_default=True,
        ).summary()
    ]

    class FakeManager:
        def list_companies(self, include_archived=True, ensure_default=False):
            return [dict(item) for item in documents]

        def ensure_default_company(self, actor="system"):
            raise AssertionError(
                "reading the catalogue must never provision the installation "
                "company: that is what mirrored every project of the installation"
            )

        def references(self, project_id=None):
            return {
                "projects": [{"project_id": pid} for pid in GRAPH],
                "users": [],
                "profiles": [],
            }

    monkeypatch.setattr(company_api, "_manager", lambda: FakeManager())
    return documents


def test_the_catalogue_only_lists_the_project_scope(graph, catalogue):
    listed = company_api.api_list_companies(
        request_for(GRAPH["p-it"]), include_archived=True, user=None
    )

    # The scope is the project, its descendants and the projects it links.
    assert {item["id"] for item in listed} == {
        "company-p-it",
        "company-p-api",
        "company-p-docs",
    }


def test_the_catalogue_never_lists_a_neighbour(graph, catalogue):
    listed = company_api.api_list_companies(
        request_for(GRAPH["p-it"]), include_archived=True, user=None
    )
    ids = {item["id"] for item in listed}

    assert "company-p-billing" not in ids
    assert "company-p-root" not in ids
    assert "company-default" not in ids


def test_the_catalogue_does_not_provision_on_a_read(graph, catalogue):
    """``ensure_default_company`` raises if it is called at all."""
    listed = company_api.api_list_companies(
        request_for(GRAPH["p-it"]), include_archived=True, user=None
    )

    assert listed


def test_the_references_picker_is_scoped(graph, catalogue):
    payload = company_api.api_company_references(
        request_for(GRAPH["p-it"]), project_id=None, user=None
    )
    ids = {item["project_id"] for item in payload["projects"]}

    assert ids == {"p-it", "p-api", "p-docs"}


# ---------------------------------------------------------------------------
# The dashboard payload travels with the context
# ---------------------------------------------------------------------------
def test_the_context_carries_the_snapshot(graph, store):
    snapshot = context.build_project_context(GRAPH["p-it"], company=owned("p-it"))["snapshot"]

    assert snapshot["company"]["id"] == "company-p-it"


def test_the_context_snapshot_is_the_projects_own_document(graph, store):
    """The payload is built from the document the scope resolved, not a catalogue."""
    payload = context.build_project_context(GRAPH["p-it"], company=owned("p-it"))

    assert payload["company_id"] == "company-p-it"
    assert payload["snapshot"]["company"]["id"] == payload["company_id"]


def test_a_broken_snapshot_does_not_break_the_context(graph, monkeypatch):
    class Exploding:
        def snapshot(self, company_id, journal_limit=30):
            raise RuntimeError("boom")

    monkeypatch.setattr(context, "manager_for_project", lambda: Exploding())

    payload = context.build_project_context(GRAPH["p-it"], company=owned("p-it"))

    assert payload["snapshot"] is None
    assert payload["context_project_id"] == "p-it"


def test_the_context_without_content_still_has_no_snapshot(graph, store):
    payload = context.build_project_context(
        GRAPH["p-it"], include_content=False
    )

    assert "snapshot" not in payload


# ---------------------------------------------------------------------------
# The gate works over real HTTP, not only when called directly
# ---------------------------------------------------------------------------
def test_a_foreign_company_is_a_403_over_http(graph, store):
    """
    Proves the two things a unit call cannot: that a router-level dependency
    really runs, and that ``request.path_params`` reaches it from the route the
    request matched (the reason one gate can cover all 73 company routes).
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    api = FastAPI()

    @api.middleware("http")
    async def attach_project(request, call_next):
        request.state.codx_junior_session = SimpleNamespace(settings=GRAPH["p-it"])
        return await call_next(request)

    api.include_router(company_api.router, prefix="/api")
    client = TestClient(api)

    response = client.get("/api/companies/company-p-billing/logo")

    assert response.status_code == 403, response.text
    assert "another project" in response.text


def test_the_owned_company_is_not_refused_over_http(graph, store):
    """The gate must not block the project's own document (it answers 404
    here because the fake store has no logo; the point is: never 403)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    api = FastAPI()

    @api.middleware("http")
    async def attach_project(request, call_next):
        request.state.codx_junior_session = SimpleNamespace(settings=GRAPH["p-it"])
        return await call_next(request)

    api.include_router(company_api.router, prefix="/api")
    client = TestClient(api)

    response = client.get("/api/companies/company-p-it/logo")

    assert response.status_code != 403, response.text


def test_a_request_without_a_project_is_not_refused_over_http(graph, store):
    """Login and bootstrap have no project to isolate against."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    api = FastAPI()
    api.include_router(company_api.router, prefix="/api")
    client = TestClient(api)

    response = client.get("/api/companies/company-p-billing/logo")

    assert response.status_code != 403, response.text
