"""PROJECT-FIRST WEB CONTRACT (routing and URL model).

This file replaces ``test_company_first_web.py``. codx-junior used to be a
company-first product: the company owned the projects, so the company shell was
the web entry point and every project screen was mounted below it. The project
is the root now — a project owns the projects it links, its own teams, missions
and spaces — so the URL starts with the project:

    /<projectName>/workspace/<screen>

``/<companySlug>/workspace/<projectName>/<screen>`` survives as a vue-router
alias for links and bookmarks created before the change, and the company routes
themselves are re-homed inside the project shell
(``/<projectName>/workspace/company/<section>``).

These assertions read the client sources, so the contract is verified in the
regular API suite without a browser or a Node runtime.
"""

import re
from pathlib import Path

CLIENT = Path(__file__).resolve().parents[2] / "client"
ROUTER = CLIENT / "src" / "router" / "index.ts"
APP = CLIENT / "src" / "App.vue"


def read(path):
    assert path.exists(), f"{path} is part of the web shell and must exist"
    return path.read_text(encoding="utf-8")


def test_application_root_renders_the_project_workspace():
    """/ is projected-first: it lands on the workspace of a project, never on a
    company shell (the company screens live inside a project now)."""
    match = re.search(
        r"path: '/',\s*\n\s*name: 'root',\s*\n\s*component: (\w+),",
        read(ROUTER),
    )
    assert match, "the `/` route must declare path '/', name 'root' and a component"
    assert match.group(1) != "CompanyView", (
        "`/` must never render the company shell: the company is project content"
    )
    assert match.group(1) == "AppRouteView", (
        "`/` renders the app route view so the guard can resolve the project"
    )


def test_workspace_urls_start_with_the_project():
    """The first path segment identifies the project being worked on."""
    source = read(ROUTER)

    assert "path: `/:projectName/workspace${route.path}`" in source, (
        "project screens must be mounted project-first"
    )


def test_the_company_prefixed_url_survives_as_an_alias():
    """Old bookmarks keep working, they are not the canonical form."""
    source = read(ROUTER)

    assert "alias: `/:companySlug/workspace/:projectName${route.path}`" in source, (
        "the company-prefixed workspace URL must stay an alias"
    )


def test_the_company_screens_are_rehomed_in_the_project_shell():
    """Teams, missions, portfolio and spaces are the project's own content."""
    source = read(ROUTER)
    match = re.search(
        r"path: '/company/:section\?',\s*\n\s*name: 'project-company',\s*\n\s*component: (\w+),",
        source,
    )

    assert match, "the company screens must be declared inside PROJECT_ROUTES"
    assert match.group(1) == "CompanyView", (
        "the re-homed screens keep their implementation, rendered per project"
    )


def test_root_is_not_a_full_screen_company_route():
    """`/` belongs to the project workspace, not to the company shell."""
    app = read(APP)

    assert "route.name === 'company-home' || route.name === 'root'" not in app, (
        "the shell must not treat `/` as a company route"
    )
