"""Project isolation: a project never sees a project it is not related to.

The reported bug: working inside ``codx-junior-it`` and asking for the project
status returned information about *unrelated* projects of the same instance.
The rule pinned here is the one the product promises:

    a project sees itself, its descendants and the projects linked to it,
    and nothing else

Every assertion below fails against the previous code, where the project
catalogue was "every project the user can open".
"""

import importlib
import json
from types import SimpleNamespace

import pytest

from codx.junior.settings import CODXJuniorSettings
from codx.junior.project import project_discover

workspace = importlib.import_module("codx.junior.tools.assistant_workspace")


# ---------------------------------------------------------------------------
# Fixtures: a small project graph
#
#   codx-junior-it  ── child ──► it-docs
#        │
#        └── linked (read) ───► it-api
#
#   codx-junior     (unrelated: same prefix, no link in either direction)
#   billing         (unrelated)
# ---------------------------------------------------------------------------
GRAPH = {}


def build_project(project_id, project_name, path=None):
    return CODXJuniorSettings.model_construct(
        project_id=project_id,
        project_name=project_name,
        abs_project_path=path or f"/projects/{project_name}",
        codx_path=f"{path or f'/projects/{project_name}'}/.codx",
    )


@pytest.fixture
def graph(monkeypatch):
    """Install the project graph on the real settings class."""
    projects = {
        "p-it": build_project("p-it", "codx-junior-it", "/projects/codx-junior-it"),
        "p-docs": build_project("p-docs", "it-docs", "/projects/codx-junior-it/docs"),
        "p-api": build_project("p-api", "it-api", "/projects/it-api"),
        "p-root": build_project("p-root", "codx-junior", "/projects/codx-junior"),
        "p-billing": build_project("p-billing", "billing", "/projects/billing"),
    }
    GRAPH.clear()
    GRAPH.update(projects)

    edges = {
        "p-it": {"children": ["p-docs"], "linked": ["p-api"]},
    }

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
    return projects


# ---------------------------------------------------------------------------
# The boundary itself
# ---------------------------------------------------------------------------
def test_isolation_scope_is_self_descendants_and_linked(graph):
    """The scope is exactly the project + its descendants + its linked projects."""
    active = graph["p-it"]

    scope = active.get_isolation_scope()

    assert [project.project_name for project in scope] == [
        "codx-junior-it",
        "it-docs",
        "it-api",
    ]
    assert active.get_isolation_project_ids() == ["p-it", "p-docs", "p-api"]


def test_isolation_scope_never_matches_on_a_name_prefix(graph):
    """``codx-junior`` is NOT related to ``codx-junior-it`` (the reported bug)."""
    active = graph["p-it"]

    assert active.is_in_isolation_scope("codx-junior-it") is True
    assert active.is_in_isolation_scope("it-docs") is True
    assert active.is_in_isolation_scope("it-api") is True
    assert active.is_in_isolation_scope("codx-junior") is False
    assert active.is_in_isolation_scope("billing") is False
    assert active.is_in_isolation_scope("") is False


def test_scope_filter_drops_unrelated_projects(graph):
    """The shared filter every surface uses keeps only the related projects."""
    active = graph["p-it"]

    scoped = project_discover.scope_to_isolation_scope(active, list(graph.values()))

    assert {project.project_name for project in scoped} == {
        "codx-junior-it",
        "it-docs",
        "it-api",
    }
    # No project context == no filtering (bootstrap / project picker).
    assert len(project_discover.scope_to_isolation_scope(None, list(graph.values()))) == 5


# ---------------------------------------------------------------------------
# Tools: the exact reported symptom ("asked for project status")
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_project_status_refuses_an_unrelated_project(monkeypatch, graph):
    """Asking for another project's status answers "not found", never its data."""
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: False)

    result = await workspace.assistant_workspace(
        "project_status", project="codx-junior", settings=graph["p-it"]
    )

    body = json.loads(result.llm_response)
    assert body["ok"] is False
    assert body["reason"] == "project_not_found"


@pytest.mark.asyncio
async def test_project_status_still_works_for_a_linked_project(monkeypatch, graph):
    """A linked project stays reachable: isolation is not a wall, it is a scope."""
    seen = []

    def fake_tasks(settings):
        seen.append(settings.project_name)
        return [
            SimpleNamespace(
                id="t1",
                name="Ship it",
                column="doing",
                board="kanban",
                status="doing",
                updated_at="2026-12-01T08:00:00",
                priority="high",
                is_template=False,
                pending_count=0,
                task_process_state="",
                task_process_error=None,
            )
        ]

    monkeypatch.setattr(workspace, "_tasks", fake_tasks)
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: False)
    monkeypatch.setattr(
        workspace, "find_all_projects", lambda *_a, **_k: dict(graph)
    )

    result = await workspace.assistant_workspace(
        "project_status", project="it-api", settings=graph["p-it"]
    )

    body = json.loads(result.llm_response)
    assert body["ok"] is True
    assert body["project"]["name"] == "it-api"
    assert body["tasks"]["total"] == 1
    assert seen == ["it-api"]


@pytest.mark.asyncio
async def test_overview_and_list_projects_only_see_the_scope(monkeypatch, graph):
    """The workspace overview must not enumerate unrelated projects."""
    monkeypatch.setattr(workspace, "_tasks", lambda _settings: [])
    monkeypatch.setattr(workspace, "_voice_call_active", lambda _settings: False)
    monkeypatch.setattr(
        workspace, "find_all_projects", lambda *_a, **_k: dict(graph)
    )

    overview = await workspace.assistant_workspace("overview", settings=graph["p-it"])
    body = json.loads(overview.llm_response)
    names = {project["name"] for project in body["projects"]}

    assert names == {"codx-junior-it", "it-docs", "it-api"}
    assert body["project_count"] == 3
    assert body["active_project"]["name"] == "codx-junior-it"
    assert body["scope_project_ids"] == ["p-it", "p-docs", "p-api"]

    listing = await workspace.assistant_workspace(
        "list_projects", settings=graph["p-it"]
    )
    listed = json.loads(listing.llm_response)
    assert {project["name"] for project in listed["projects"]} == names


@pytest.mark.asyncio
async def test_report_is_scoped_to_the_project(monkeypatch, graph):
    """A report without an explicit project reads only the isolation scope."""
    requested = []

    class FakeBoard:
        def load_tasks(self, project_ids=None):
            requested.append(list(project_ids or []))
            return []

    monkeypatch.setattr(
        workspace, "_task_board_service", lambda *_a, **_k: FakeBoard()
    )

    await workspace.assistant_workspace(
        "report", period="2026-12-01..2026-12-02", settings=graph["p-it"]
    )

    assert requested == [["p-it", "p-docs", "p-api"]]


# ---------------------------------------------------------------------------
# Project discovery: a folder named codx-junior must not hide a neighbour
# ---------------------------------------------------------------------------
def test_hidden_install_does_not_hide_an_unrelated_neighbour(monkeypatch):
    """``/projects/codx-junior/codx-junior-it`` is NOT the product checkout.

    The old rule matched the ``/codx-junior/`` substring of any ancestor, so a
    project living in a folder called ``codx-junior`` disappeared from the
    catalogue (and the UI asked to pick a project again).
    """
    monkeypatch.setattr(project_discover, "CODX_JUNIOR_HIDDEN", True)
    monkeypatch.setattr(
        project_discover, "codx_junior_checkout_path", lambda: "/srv/codx-junior"
    )

    neighbour = build_project(
        "p-it", "codx-junior-it", "/home/projects/codx-junior/codx-junior-it"
    )
    checkout = build_project("p-root", "codx-junior", "/srv/codx-junior")
    checkout_child = build_project("p-api", "api", "/srv/codx-junior/api")

    assert project_discover.is_project_visible(neighbour) is True
    assert project_discover.is_project_visible(checkout) is False
    assert project_discover.is_project_visible(checkout_child) is False
