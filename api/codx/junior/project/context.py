"""
The project context: the PROJECT is the root of the product.

codx-junior used to be company-first: a ``Company`` document owned the projects
and every screen resolved the active project *through* it. The company is not a
separate thing — a project that owns linked projects already behaves like one —
so the context is now resolved from the project itself:

* the project is the root element (``context_project_id``),
* the projects it owns are its isolation scope: itself, its descendants and the
  projects linked to it (:meth:`CODXJuniorSettings.get_isolation_scope`),
* the rich content a company document still stores (teams, missions, spaces) is
  published here **filtered by that scope**.

The filtering is the important part. ``ensure_default_company()`` links every
discovered project to the installation-wide default company, so a company
document is a shadow catalogue of the whole installation. Copying it verbatim
into a project context would leak the other projects — exactly the bug that was
reported from ``codx-junior-it``. Every list this module returns is narrowed to
:meth:`CODXJuniorSettings.get_isolation_project_ids`.

Made with ❤️ by codx-junior
"""

from __future__ import annotations

import logging

from typing import Any, Dict, Iterable, List, Optional, Set

logger = logging.getLogger(__name__)

# Bumped when the payload changes shape; the client uses it to decide whether a
# cached context is still usable after a rollout.
# 2: the payload carries `snapshot`, so the project screens no longer address the
#    company dashboard payload by company id.
CONTEXT_VERSION = 2


def _text(value: Any) -> str:
    """Return *value* as a stripped string (``None`` becomes ``""``)."""
    if value is None:
        return ""
    return str(value).strip()


def _attr(item: Any, name: str) -> Any:
    """Read *name* from a model or from its dict form (the ``/companies``
    catalogue serialises documents to dicts, so one scope check has to serve
    both)."""
    if item is None:
        return None
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)


def _ids(values: Any) -> List[str]:
    """Normalise a list of project ids: strings, no duplicates, order kept."""
    ids: List[str] = []
    for value in values or []:
        project_id = _text(value)
        if project_id and project_id not in ids:
            ids.append(project_id)
    return ids


def project_descriptor(settings: Any, link: Any = None) -> Dict[str, Any]:
    """
    Describe one project of a context.

    Args:
        settings: ``CODXJuniorSettings`` of the project.
        link: Optional ``CompanyProject`` describing the project inside a
            company document (role, description, team). Used while the content
            still lives there, so the payload does not lose it.

    Returns:
        Dict[str, Any]: A compact descriptor (no full settings dump).
    """
    return {
        "project_id": _text(getattr(settings, "project_id", "")),
        "project_name": _text(getattr(settings, "project_name", "")),
        "project_path": _text(getattr(settings, "project_path", "")),
        "abs_project_path": _text(getattr(settings, "abs_project_path", "")),
        "codx_path": _text(getattr(settings, "codx_path", "")),
        "role": _text(getattr(link, "role", "")),
        "description": _text(getattr(link, "description", "")),
        "team_id": _text(getattr(link, "team_id", "")),
        "priority": _text(getattr(link, "priority", "")),
        "status": _text(getattr(link, "status", "")),
        "include_children": bool(getattr(link, "include_children", True)),
    }


def manager_for_project() -> Any:
    """
    Return a ``CompanyManager`` or ``None``.

    Imported lazily: the company manager is optional infrastructure and the
    context must keep working while it is being dismantled.
    """
    try:
        from codx.junior.company.manager import CompanyManager

        return CompanyManager()
    except Exception as ex:  # noqa: BLE001 - the context is project-owned
        logger.warning("Company manager unavailable: %s", ex)
        return None


def company_for_project(
    project_id: str, settings: Any = None, create: bool = False
) -> Any:
    """
    Return the document that holds *project_id*'s content.

    With ``create=True`` the project **takes ownership**: its document is
    created inside ``<project>/.codx/company`` when it does not exist yet, and a
    legacy document is only used to seed it. Without it the call is read-only
    and returns only a document that already belongs to the project.

    Args:
        project_id: codx-junior project id.
        settings: Project settings, used for the path and the scope.
        create: Create/own the project's document instead of only reading it.

    Returns:
        The project's document, or ``None`` when it has none and ``create`` is
        false.
    """
    project_id = _text(project_id)
    if not project_id:
        return None
    manager = manager_for_project()
    if manager is None:
        return None
    try:
        if not create:
            return manager.for_project(project_id)
        scope_ids: List[str] = []
        if settings is not None:
            try:
                scope_ids = [
                    _text(getattr(candidate, "project_id", ""))
                    for candidate in (settings.get_isolation_scope() or [])
                    if _text(getattr(candidate, "project_id", ""))
                ]
            except Exception:  # noqa: BLE001 - a broken scope must not block
                scope_ids = []
        return manager.ensure_project_company(
            project_id,
            project_path=_text(getattr(settings, "project_path", "")),
            project_name=_text(getattr(settings, "project_name", "")),
            scope_project_ids=scope_ids or [project_id],
        )
    except Exception as ex:  # noqa: BLE001 - the context is project-owned
        logger.warning("Could not resolve the company of '%s': %s", project_id, ex)
        return None


def company_project_ids(company: Any) -> Set[str]:
    """
    The projects a company document can be attributed to.

    A document is attributed to its **owner** (``project_id``, written when the
    project took ownership of ``<project>/.codx/company``) and to every project
    it links directly (``CompanyProject``). The links are what a legacy,
    installation-wide document used, so an old document still answers for the
    projects it names — and only for those.

    Both forms are read, because the same check runs over the document and over
    its summary: ``Company.summary()`` publishes the links as ``project_ids``
    (a list of ids), while the document carries them as ``projects``
    (``CompanyProject`` documents). Reading only ``projects`` made every summary
    attributable to no project — and therefore out of every project's scope.

    Args:
        company: A company document or its summary dict.
    """
    ids: Set[str] = set()
    owner = _text(_attr(company, "project_id"))
    if owner:
        ids.add(owner)
    links = list(_attr(company, "projects") or []) + list(
        _attr(company, "project_ids") or []
    )
    for link in links:
        linked = _text(link) if isinstance(link, str) else _text(_attr(link, "project_id"))
        if linked:
            ids.add(linked)
    return ids


def is_company_in_project_scope(company: Any, settings: Any) -> bool:
    """
    True when *company* belongs to *settings*' isolation scope.

    A project-scoped request may only touch documents its own scope owns: the
    project's document, the documents of its descendants and the documents of
    the projects linked to it. A document that cannot be attributed to any
    project (an installation-wide catalogue left by the company era) is **out**
    of every project's scope — that is what turns the document into a boundary
    instead of a shared bucket.

    Args:
        company: The document to test (``None`` means "nothing to read").
        settings: The project the request runs in. ``None`` means there is no
            project context (login, bootstrap) and nothing is narrowed.
    """
    if company is None:
        return True  # unknown document: the route answers 404, not 403
    if settings is None:
        return True  # no project context to isolate against
    scope = {
        _text(getattr(project, "project_id", ""))
        for project in (settings.get_isolation_scope() or [])
        if _text(getattr(project, "project_id", ""))
    }
    owner = _text(getattr(settings, "project_id", ""))
    if owner:
        scope.add(owner)
    return bool(company_project_ids(company) & scope)


def assert_company_in_project_scope(company_id: str, settings: Any) -> Any:
    """
    Resolve *company_id* and refuse it when it is outside *settings*' scope.

    Args:
        company_id: The document the request names.
        settings: The project the request runs in (``request.state`` session
            settings). ``None`` means no project context: nothing is narrowed.

    Returns:
        The document, or ``None`` when it does not exist (the route answers 404).

    Raises:
        PermissionError: The document belongs to another project.
    """
    if settings is None or not _text(company_id):
        return None
    manager = manager_for_project()
    if manager is None:
        return None
    try:
        company = manager.get_company(_text(company_id))
    except Exception:  # noqa: BLE001 - an unknown document is the route's 404
        return None
    if not is_company_in_project_scope(company, settings):
        raise PermissionError(
            f"Company '{_text(getattr(company, 'id', ''))}' belongs to another "
            f"project, not to '{_text(getattr(settings, 'project_name', ''))}'"
        )
    return company


def _team_in_scope(team: Any, scope_ids: Set[str]) -> bool:
    """A team belongs to the scope when it names no project or one of them."""
    project_ids = set(_ids(getattr(team, "project_ids", None)))
    return not project_ids or bool(project_ids & scope_ids)


def _space_in_scope(space: Any, scope_ids: Set[str]) -> bool:
    """A space belongs to the scope when it exposes no project or one of them."""
    project_ids = set(_ids(getattr(space, "project_ids", None)))
    return not project_ids or bool(project_ids & scope_ids)


def _mission_in_scope(mission: Any, scope_ids: Set[str]) -> bool:
    """A mission belongs to the scope when it runs here (or nowhere yet)."""
    project_id = _text(getattr(mission, "project_id", ""))
    return not project_id or project_id in scope_ids


def _dump(item: Any) -> Dict[str, Any]:
    """Dump a pydantic model (or a plain mapping) to a dict."""
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if isinstance(item, dict):
        return dict(item)
    return dict(getattr(item, "__dict__", {}) or {})


def build_project_context(
    settings: Any,
    *,
    company: Any = None,
    include_content: bool = True,
) -> Dict[str, Any]:
    """
    Build the project-rooted context payload.

    Args:
        settings: The project the caller is working in. It is the root of the
            returned context.
        company: Optional company document holding the content. Resolved from
            the project when omitted.
        include_content: Set to False for a slim payload (project list only) —
            used by callers that only need the scope.

    Returns:
        Dict[str, Any]: ``project``, the scope ids, the scoped project list and
        the scoped content (teams, missions, spaces, members).
    """
    if settings is None:
        raise ValueError("build_project_context needs a project")

    scope: List[Any] = list(settings.get_isolation_scope() or [settings])
    context_project_id = _text(getattr(settings, "project_id", ""))
    scope_ids: List[str] = _ids(
        getattr(project, "project_id", "") for project in scope
    )
    if context_project_id and context_project_id not in scope_ids:
        scope_ids.insert(0, context_project_id)
    scope_id_set = set(scope_ids)

    try:
        descendant_ids = _ids(
            getattr(project, "project_id", "")
            for project in (settings.get_sub_projects() or [])
        )
    except Exception as ex:  # noqa: BLE001 - a broken link must not break the context
        logger.warning("Could not list the descendants of '%s': %s", context_project_id, ex)
        descendant_ids = []
    try:
        linked_ids = _ids(
            getattr(project, "project_id", "")
            for project in (settings.get_dependency_projects() or [])
        )
    except Exception as ex:  # noqa: BLE001 - a broken link must not break the context
        logger.warning("Could not list the linked projects of '%s': %s", context_project_id, ex)
        linked_ids = []

    if company is None and include_content:
        company = company_for_project(context_project_id, settings, create=True)

    links = {
        _text(getattr(link, "project_id", "")): link
        for link in (getattr(company, "projects", []) or [])
    }
    projects = [
        project_descriptor(project, links.get(_text(getattr(project, "project_id", ""))))
        for project in scope
    ]
    by_id = {project["project_id"]: project for project in projects}

    context: Dict[str, Any] = {
        "version": CONTEXT_VERSION,
        # The project is the root: it is not "one of the projects", it is the
        # context everything else hangs from.
        "context_project_id": context_project_id,
        "project": project_descriptor(settings, links.get(context_project_id)),
        # A project owns the projects of its scope. `root_project_ids` keeps the
        # company-era name the existing screens already read.
        "scope_project_ids": scope_ids,
        "visible_project_ids": scope_ids,
        "root_project_ids": [context_project_id] if context_project_id else [],
        "child_project_ids": [pid for pid in descendant_ids if pid in scope_id_set],
        "linked_project_ids": [pid for pid in linked_ids if pid in scope_id_set],
        "projects": projects,
        "child_projects": [
            by_id[pid] for pid in descendant_ids if pid in by_id
        ],
        "linked_projects": [
            by_id[pid] for pid in linked_ids if pid in by_id
        ],
    }

    if not include_content:
        return context

    if company is None:
        context.update(
            {
                "company_id": "",
                "company": None,
                "teams": [],
                "missions": [],
                "spaces": [],
                "members": [],
            }
        )
        return context

    context.update(
        {
            # Legacy pointers: the screens that still render a company document
            # keep working while they are migrated to `context.teams`, etc.
            "company_id": _text(getattr(company, "id", "")),
            "company": {
                "id": _text(getattr(company, "id", "")),
                "name": _text(getattr(company, "name", "")),
                "slug": _text(getattr(company, "slug", "")),
                "is_default": bool(getattr(company, "is_default", False)),
            },
            "teams": [
                _dump(team)
                for team in (getattr(company, "teams", []) or [])
                if _team_in_scope(team, scope_id_set)
            ],
            "missions": [
                _dump(mission)
                for mission in (getattr(company, "missions", []) or [])
                if _mission_in_scope(mission, scope_id_set)
            ],
            "spaces": [
                {
                    "id": _text(getattr(space, "id", "")),
                    "name": _text(getattr(space, "name", "")),
                    "description": _text(getattr(space, "description", "")),
                    "project_ids": _ids(getattr(space, "project_ids", None)),
                }
                for space in (getattr(company, "spaces", []) or [])
                if _space_in_scope(space, scope_id_set)
            ],
            "members": _members_of(company),
            # The dashboard payload the project screens render. It is built from
            # the project's OWN document, so it travels with the context instead
            # of being addressed by ``GET /api/companies/{id}/snapshot`` — a
            # route that needed a company id the caller should not have to know.
            "snapshot": _snapshot_of(company),
        }
    )
    return context


def _snapshot_of(company: Any) -> Optional[Dict[str, Any]]:
    """
    The dashboard payload the project screens render, built from *company*.

    A broken document must never break the context: the screens fall back to the
    scoped ``teams``/``missions``/``spaces`` lists that travel beside it.
    """
    company_id = _text(_attr(company, "id"))
    if not company_id:
        return None
    manager = manager_for_project()
    if manager is None:
        return None
    try:
        return manager.snapshot(company_id)
    except Exception as ex:  # noqa: BLE001 - the context is project-owned
        logger.warning("Could not build the snapshot of '%s': %s", company_id, ex)
        return None


def _members_of(company: Any) -> List[Dict[str, Any]]:
    """Read a company roster without letting a broken document break the call."""
    manager = manager_for_project()
    if manager is None:
        return []
    try:
        return manager.company_members(company)
    except Exception as ex:  # noqa: BLE001 - a broken roster must not break the context
        logger.warning(
            "Could not read the members of '%s': %s",
            _text(getattr(company, "id", "")),
            ex,
        )
        return []


def resolve_context_project(
    reference: str,
    *,
    active: Any = None,
    user: Any = None,
    projects: Optional[Iterable[Any]] = None,
) -> Any:
    """
    Resolve the project a context request names, enforcing the boundary.

    Args:
        reference: Project id, name or absolute path.
        active: The project the request runs in (``request.state`` session
            settings). When present it is the isolation boundary: a project
            outside :meth:`CODXJuniorSettings.get_isolation_scope` is refused.
        user: Authenticated user, used only when there is no active context
            (bootstrap / project picker).
        projects: Catalogue override (tests and callers that already hold one).

    Returns:
        The matching ``CODXJuniorSettings`` or ``None``.

    Raises:
        PermissionError: The reference names a project outside the active
            project's isolation scope.
    """
    wanted = _text(reference).lower()
    if not wanted:
        return None

    if projects is None:
        from codx.junior.project.project_discover import find_all_projects

        projects = list(find_all_projects().values())
    else:
        projects = list(projects)

    match = None
    for project in projects:
        values = {
            _text(getattr(project, "project_id", "")).lower(),
            _text(getattr(project, "project_name", "")).lower(),
            _text(getattr(project, "abs_project_path", "")).lower(),
        }
        values.discard("")
        if wanted in values:
            match = project
            break
    if match is None:
        return None

    if active is not None:
        # PROJECT ISOLATION: the request may name a project of its own scope,
        # never a neighbour. `is_in_isolation_scope` compares exact values, so
        # `codx-junior` is not reachable from `codx-junior-it`.
        if not active.is_in_isolation_scope(match):
            raise PermissionError(
                f"Project '{_text(getattr(match, 'project_name', ''))}' is outside "
                f"the scope of '{_text(getattr(active, 'project_name', ''))}'"
            )
        return match

    if user is None:
        return match

    from codx.junior.project.project_discover import find_all_user_projects

    allowed = {
        _text(getattr(project, "project_id", ""))
        for project in find_all_user_projects(user)
    }
    if _text(getattr(match, "project_id", "")) in allowed:
        return match
    raise PermissionError(
        f"Project '{_text(getattr(match, 'project_name', ''))}' is not available "
        "to this user"
    )


def context_project_ids(settings: Any) -> List[str]:
    """The ids of the projects that belong to *settings*' context."""
    if settings is None:
        return []
    return _ids(getattr(settings, "get_isolation_project_ids", lambda: [])())
