"""CompanyView — the company shell.

The shell is the company-first home of codx-junior: it owns the sections a
company works in (its tasks under "work", projects, the workplaces) and
aggregates every project the company links. There is no active-project
selector; project-scoped panels widen to the company project set.

The sources are asserted instead of rendered: the shell is a Vue SFC and this
suite runs without a browser or a Node runtime.
"""

from pathlib import Path

import pytest

CLIENT = Path(__file__).resolve().parents[2] / "client"
SHELL = CLIENT / "src" / "views" / "CompanyView.vue"


def read(path):
    assert path.exists(), f"{path} is part of the company shell and must exist"
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "section",
    ["home", "work", "team", "projects", "business", "security", "coworking", "calendar"],
)
def test_the_shell_owns_the_company_sections(section):
    """Tasks ("work") and the workplaces used to be project-level screens; the
    company owns them now and each one is a section of the shell."""
    assert f"id: '{section}'" in read(SHELL)


def test_the_shell_scope_selector_lists_the_project_scope():
    """A project owns its workspace: the shell offers the projects of ITS scope
    (itself, its descendants and its linked projects) and never the company
    catalogue of the installation."""
    source = read(SHELL)
    assert "cp-project-select" not in source, (
        "the shell still does not scope every screen to one active project"
    )
    assert "$storex.workspace.projectsInScope" in source, (
        "the scope selector reads the project context"
    )
    assert "companyProjectOptions" not in source, (
        "the removed selector no longer leaks inherited child projects as options"
    )
    assert "const companies = computed(() => $storex.company.companies)" not in source, (
        "the shell never iterates a company catalogue"
    )


def test_company_panels_are_scope_wide():
    """Security and the calendar widget aggregate every project of the scope
    instead of following a single active project chosen in the shell."""
    security = read(CLIENT / "src" / "components" / "company" / "CompanySecurity.vue")
    calendar = read(CLIENT / "src" / "components" / "company" / "CompanyCalendar.vue")
    assert "props.projectId" not in security.replace("props.projectIds", "")
    assert "api.security(props.companyId)" not in security, (
        "the panel never addresses a company document by id"
    )
    assert "api.security()" in security, (
        "the bound workspace id is injected by API.workspace"
    )
    assert "projects: [projectId.value]" not in calendar
    assert "projects: projectIds.value" in calendar
