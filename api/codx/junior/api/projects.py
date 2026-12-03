import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from codx.junior.engine import CODXJuniorSession
from codx.junior.project.context import build_project_context, resolve_context_project
from codx.junior.security.user_management import get_authenticated_user
from codx.junior.model.model import CodxUser

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/projects/repo/branches")
def get_repo_branches(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    codx_junior_session: CODXJuniorSession = request.state.codx_junior_session
    return codx_junior_session.get_repo_branches()

@router.get("/projects/repo/changes")
def get_repo_changes(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    codx_junior_session: CODXJuniorSession = request.state.codx_junior_session
    from_branch = request.query_params.get("from_branch")
    to_branch = request.query_params.get("to_branch")
    return codx_junior_session.get_repo_changes(from_branch=from_branch, to_branch=to_branch)

@router.get("/projects/repo/commits")
def get_repo_commits(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    """Return a structured list of commits for a branch (default: HEAD)."""
    codx_junior_session: CODXJuniorSession = request.state.codx_junior_session
    branch = request.query_params.get("branch", None)
    limit = int(request.query_params.get("limit", 50))
    git_engine = codx_junior_session.get_git_engine()
    return git_engine.get_commit_list(branch=branch, limit=limit)

@router.get("/projects/repo/commit-changes")
def get_commit_changes(request: Request, user: CodxUser = Depends(get_authenticated_user)):
    """Return diff and file changes between two commits."""
    codx_junior_session: CODXJuniorSession = request.state.codx_junior_session
    from_commit = request.query_params.get("from_commit")
    to_commit = request.query_params.get("to_commit")
    git_engine = codx_junior_session.get_git_engine()
    return git_engine.get_commit_changes(
        from_commit=from_commit,
        to_commit=to_commit
    )


@router.get("/projects/{project_id}/context")
def get_project_context(
    project_id: str,
    request: Request,
    include_content: bool = Query(
        default=True,
        description=(
            "Also publish the scoped content (teams, missions, spaces, members). "
            "Set to false for the slim project list the router needs."
        ),
    ),
    user: Optional[CodxUser] = Depends(get_authenticated_user),
):
    """
    Return the context of one project.

    The PROJECT is the root of the product: this payload replaces the
    company document every screen used to resolve the active project through.
    It contains the project, the projects it owns (its isolation scope:
    itself, its descendants and the projects linked to it) and the content that
    belongs to them.

    Isolation is enforced here, not by the caller: when the request carries a
    project context (``codx_path``) only a project of *that* project's scope can
    be read. Asking for a neighbour answers ``403``, asking for a project that
    does not exist answers ``404`` — never another project's data.
    """
    session = getattr(request.state, "codx_junior_session", None)
    active = getattr(session, "settings", None)
    try:
        settings = resolve_context_project(project_id, active=active, user=user)
    except PermissionError as ex:
        raise HTTPException(status_code=403, detail=str(ex)) from ex
    if settings is None:
        raise HTTPException(status_code=404, detail="project_not_found")
    return build_project_context(settings, include_content=include_content)
