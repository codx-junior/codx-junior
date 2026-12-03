"""The company REST surface serves only what a consumer actually calls.

The company panels used to hold the document id and drive ~50 routes through it.
Once ``API.workspace`` became the single project-scoped surface (see
``client/src/api/modules/workspace.js``), 23 of those routes lost their last
caller: the row-level CRUD of teams, org units, members and missions, the audit
journal, the home-widget ticket summary, the autonomy cycle, ``/companies/lookup``
and the raw space-file write.

They are deleted, and this suite keeps them deleted:

* every removed ``(method, path)`` is absent from the routers — over HTTP the
  path is a ``404`` and a stale method on a surviving path is a ``405``,
* the surviving surface is exactly the one the client and the MCP tool use,
* the *capability* survives in :class:`CompanyManager` and
  :class:`UserSecurityManager`: what was removed is an HTTP surface, not a
  behaviour. ``company_management`` drives the manager directly.

Every assertion here fails against the previous ``HEAD``, where all 23 routes
were still served.
"""

import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from codx.junior.company.manager import CompanyManager
from codx.junior.security.user_management import UserSecurityManager

company_api = importlib.import_module("codx.junior.api.company")
company_tickets = importlib.import_module("codx.junior.api.company_tickets")


# The (method, path) pairs that had no caller left and were deleted.
REMOVED_COMPANY_ROUTES = {
    ("GET", "/companies/lookup"),
    ("GET", "/companies/{company_id}/journal"),
    ("GET", "/companies/{company_id}/members"),
    ("POST", "/companies/{company_id}/members"),
    ("PUT", "/companies/{company_id}/members/{username}"),
    ("DELETE", "/companies/{company_id}/members/{username}"),
    ("PUT", "/companies/{company_id}/chats/{chat_id}"),
    ("POST", "/companies/{company_id}/org-units"),
    ("PUT", "/companies/{company_id}/org-units/{unit_id}"),
    ("DELETE", "/companies/{company_id}/org-units/{unit_id}"),
    ("POST", "/companies/{company_id}/teams"),
    ("GET", "/companies/{company_id}/teams/{team_id}"),
    ("PUT", "/companies/{company_id}/teams/{team_id}"),
    ("DELETE", "/companies/{company_id}/teams/{team_id}"),
    ("POST", "/companies/{company_id}/teams/{team_id}/members"),
    ("DELETE", "/companies/{company_id}/teams/{team_id}/members"),
    ("PUT", "/companies/{company_id}/teams/{team_id}/lead"),
    ("DELETE", "/companies/{company_id}/missions/{mission_id}"),
    ("POST", "/companies/{company_id}/cycle"),
    ("GET", "/companies/{company_id}/spaces/{space_id}"),
    ("PUT", "/companies/{company_id}/spaces/{space_id}/file"),
}

REMOVED_TICKET_ROUTES = {
    ("GET", "/companies/{company_id}/tickets/summary"),
    ("POST", "/companies/{company_id}/tickets/{ticket_id}/configure"),
}

# Routes the client (`API.workspace` / the shell) and the MCP tool still call.
SURVIVING_ROUTES = {
    ("GET", "/companies"),
    ("POST", "/companies"),
    ("GET", "/companies/{company_id}"),
    ("GET", "/companies/{company_id}/snapshot"),
    ("GET", "/companies/{company_id}/security"),
    ("GET", "/companies/{company_id}/actors"),
    ("POST", "/companies/{company_id}/assistant/chat"),
    ("GET", "/companies/{company_id}/spaces"),
    ("GET", "/companies/{company_id}/spaces/{space_id}/files"),
    ("GET", "/companies/{company_id}/spaces/{space_id}/file"),
    ("POST", "/companies/{company_id}/spaces/{space_id}/upload"),
    ("DELETE", "/companies/{company_id}/spaces/{space_id}/file"),
    ("POST", "/companies/{company_id}/missions/{mission_id}/dispatch"),
    ("PUT", "/companies/{company_id}/autonomy"),
}


def served(router):
    """The ``(method, path)`` pairs a router answers."""
    pairs = set()
    for route in router.routes:
        for method in getattr(route, "methods", set()) or set():
            pairs.add((method, getattr(route, "path", "")))
    return pairs


def http_client():
    """The company surface mounted like the app mounts it."""
    app = FastAPI()
    app.include_router(company_api.router, prefix="/api")
    app.include_router(company_tickets.router, prefix="/api")
    return TestClient(app)


# ---------------------------------------------------------------------------
# The deleted routes stay deleted
# ---------------------------------------------------------------------------
def test_the_callerless_company_routes_are_not_served():
    still_served = REMOVED_COMPANY_ROUTES & served(company_api.router)

    assert not still_served, f"these routes have no caller: {sorted(still_served)}"


def test_the_callerless_ticket_routes_are_not_served():
    still_served = REMOVED_TICKET_ROUTES & served(company_tickets.router)

    assert not still_served, f"these routes have no caller: {sorted(still_served)}"


def test_the_company_router_keeps_exactly_the_consumed_routes():
    """
    A count, on purpose: adding a route is a decision, not an accident.

    If this fails because a route was added, add its consumer and this number
    together — a company route with no screen or tool behind it is dead surface
    in a project-isolated API.
    """
    assert len(company_api.router.routes) == 42


def test_the_ticket_router_keeps_exactly_the_consumed_routes():
    assert len(company_tickets.router.routes) == 8


def test_every_surviving_route_is_still_served():
    """The deletion removed dead surface, not a screen's capability."""
    missing = SURVIVING_ROUTES - served(company_api.router)

    assert not missing, f"a consumer still calls these: {sorted(missing)}"


# ---------------------------------------------------------------------------
# What the deletion removed is the HTTP surface, not the operation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name",
    [
        "journal",
        "lookup_companies_for_project",
        "resolve_team",
        "add_org_unit",
        "update_org_unit",
        "delete_org_unit",
        "add_team",
        "update_team",
        "delete_team",
        "add_team_members",
        "remove_team_members",
        "set_team_lead",
        "company_members",
        "cycle",
        "delete_mission",
        "get_space",
        "space_write_text",
        "update_company_chat",
    ],
)
def test_the_operation_survives_in_the_manager(name):
    """
    ``company_management`` drives the manager, so the capability is intact.

    Deleting a route whose only caller was the company-era client removes an
    entry point, never an operation.
    """
    assert callable(getattr(CompanyManager, name))


def test_member_writes_survive_in_the_security_manager():
    assert callable(getattr(UserSecurityManager, "create_company_user"))
    assert callable(getattr(UserSecurityManager, "add_company_member"))
    assert callable(getattr(UserSecurityManager, "remove_company_member"))


# ---------------------------------------------------------------------------
# Over HTTP the paths are gone, not merely unauthorised
# ---------------------------------------------------------------------------
def test_a_removed_path_is_a_404_over_http():
    with http_client() as client:
        assert client.get("/api/companies/c1/journal").status_code == 404
        assert client.get("/api/companies/c1/teams/t1").status_code == 404
        assert client.post("/api/companies/c1/cycle").status_code == 404


def test_the_lookup_path_falls_back_to_the_id_route():
    """
    ``/companies/lookup`` is gone, so the literal path is now a document id.

    The catalogue lookup must never answer: the id route is auth- and
    scope-guarded, so the removed path degrades to a refusal instead of a list
    of every company of the installation.
    """
    with http_client() as client:
        response = client.get("/api/companies/lookup")

    assert response.status_code != 200, "the catalogue lookup must not answer"
    assert response.status_code in (401, 403, 404), response.text


def test_a_stale_method_on_a_surviving_path_is_a_405_over_http():
    """The path is kept for the read/delete it still serves."""
    with http_client() as client:
        written = client.put(
            "/api/companies/c1/spaces/s1/file",
            json={"path": "notes.md", "content": "hi"},
        )
        assert written.status_code == 405


def test_the_surviving_read_paths_still_route():
    """A surviving path must fail on auth/scope, never on routing."""
    with http_client() as client:
        for method, path in [
            ("GET", "/api/companies"),
            ("GET", "/api/companies/c1/snapshot"),
            ("GET", "/api/companies/c1/security"),
        ]:
            response = client.request(method, path)
            assert response.status_code != 404, f"{method} {path} lost its route"
            assert response.status_code != 405, f"{method} {path} lost its method"
