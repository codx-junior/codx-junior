"""
Development control API (``/api/dev/*``), admin-only.

The Development section of the main menu uses these routes on a dev instance
(``CODX_JUNIOR_DEV=1``) to apply the latest code without a deploy:

    GET  /api/dev/info     branch, commit, dirty count, supervisor programs
    POST /api/dev/reload   {"target": "client|api|background|all", "git": bool}

``client`` restarts the Vite dev server, ``background`` the orchestration
worker and ``api`` uvicorn. ``all`` runs ``git pull --ff-only`` first and then
restarts web, worker and API (the API last, so this response is sent). A
scheduled restart answers ``202``; the client polls ``/api/health`` and reloads
the page when the instance is back. See :mod:`codx.junior.dev_mode`.

The routes are admin-only: restarting processes is privileged, and a dev
instance can be exposed on a domain (a DIND instance behind Traefik).
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from codx.junior import dev_mode
from codx.junior.api import require_admin
from codx.junior.model.model import CodxUser

router = APIRouter(tags=["dev"])


class DevReloadRequest(BaseModel):
    """Body of ``POST /api/dev/reload``."""

    target: str = Field(
        ...,
        description="client (Vite) | api (uvicorn) | background (worker) | all",
    )
    git: bool = Field(
        False,
        description="run `git pull --ff-only` on the current branch first",
    )


@router.get("/dev/info")
def api_dev_info(_: CodxUser = Depends(require_admin)) -> dict:
    """Development capability + branch/program state for the main menu."""
    return dev_mode.dev_info()


@router.post("/dev/reload")
def api_dev_reload(
    body: DevReloadRequest,
    _: CodxUser = Depends(require_admin),
):
    """
    Restart the requested part of the dev stack.

    Returns ``200`` when the restart completed inline (client/background),
    ``202`` when it was scheduled after the response (api/all), ``400`` for an
    unknown target, ``409`` when the instance is not in dev mode and ``503``
    when there is no supervisor to restart.
    """
    if not dev_mode.is_dev_mode():
        raise HTTPException(
            status_code=409,
            detail="This instance is not running in development mode",
        )
    try:
        result = dev_mode.reload_target(body.target, with_git=body.git)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))

    if not result.get("ok"):
        return JSONResponse(status_code=503, content=result)

    status_code = 202 if result.get("scheduled") else 200
    return JSONResponse(status_code=status_code, content=result)
