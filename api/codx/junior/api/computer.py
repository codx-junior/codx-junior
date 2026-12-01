"""
Computer session REST API.

Computer sessions generalize browser sessions: a session is a shared machine
(Chromium page, Linux desktop, Windows/macOS VM or a remote host) with one live
view for the human and one control channel for the AI.

The canonical routes live here under ``/api/computers``.  The original
``/api/browsers`` routes stay mounted (see ``api/browser.py``) for existing
clients and chats.  Both prefixes use the same manager and the same session
records, so a session created from either one is visible from the other.

Endpoints
---------
``GET    /api/computers``                    list sessions
``POST   /api/computers``                    create (kind=browser|linux|macos|windows|remote)
``GET    /api/computers/{id}``               details
``PUT    /api/computers/{id}``               rename
``DELETE /api/computers/{id}``               stop, remove and delete
``POST   /api/computers/{id}/action``        page or desktop action
``POST   /api/computers/{id}/screenshot``    PNG data URI (+ OCR text)
``GET    /api/computers/{id}/source``        browser HTML (browser kind)
``GET    /api/computers/{id}/activity``      user/AI audit trail
``GET    /api/computers/{id}/cost``          AI cost of linked chats
``GET    /api/computers/{id}/files``         mounted folders + files
``POST   /api/computers/{id}/control``       handoff / take / give back
``POST   /api/computers/{id}/redeploy``      rebuild the container (after a project move)
``POST   /api/computers/{id}/restart``       restart the machine
``POST   /api/computers/{id}/stop``          stop it
``POST   /api/computers/{id}/vnc-ticket``    one-time noVNC WebSocket ticket
``WS     /api/computers/{id}/vnc``           raw RFB bridge for the built-in viewer

Made with ❤️ by codx-junior
"""

import asyncio
import logging
import os
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request, WebSocket, status
from fastapi.responses import FileResponse

from codx.junior.api.browser import (
    _browser_manager,
    control_session,
    create_session,
    delete_session,
    execute_action,
    get_activity,
    get_cost,
    get_session,
    get_session_context,
    get_source,
    list_sessions,
    open_session_chat,
    recording_analyze,
    recording_cancel,
    recording_save,
    recording_start,
    recording_state,
    recording_stop,
    redeploy_session,
    restart_session,
    delete_session_script,
    get_session_script,
    list_session_scripts,
    run_session_script,
    stop_session,
    update_session,
    update_session_script,
)
from codx.junior.api.browser_files import get_shared_files
from codx.junior.api.session_access import (
    requester_from_request,
    require_user_control,
)
from codx.junior.browser import events as browser_events
from codx.junior.api.browser_models import (
    BrowserSessionActionRequest,
    BrowserSessionChatRequest,
    BrowserSessionCreateRequest,
    BrowserSessionListResponse,
    BrowserSessionUpdateRequest,
    BrowserActionResponse,
    BrowserControlRequest,
    BrowserControlResponse,
    BrowserSessionChatResponse,
    BrowserSessionResponse,
    BrowserScreenshotRequest,
    BrowserScreenshotResponse,
    ComputerDesktopSizePreset,
    ComputerDesktopSizesResponse,
    ComputerPresenceRequest,
    ComputerSessionActionRequest,
    ComputerScreenshotRequest,
    ComputerVncTicketResponse,
    ComputerViewerCredentialsResponse,
    BrowserRecordingStartRequest,
    BrowserRecordingStopResponse,
    BrowserRecordingSaveRequest,
    BrowserRecordingAnalyzeRequest,
    BrowserScriptSaveRequest,
    BrowserScriptRunRequest,
)
from codx.junior.computer.images import (
    ComputerImageListResponse,
    ComputerImageTagsResponse,
    list_image_tags,
    list_images,
)
from codx.junior.computer.catalog import (
    CatalogImageListResponse,
    build_catalog,
    filter_catalog,
)
from codx.junior.computer.library import (
    SaveComputerRequest,
    SavedComputer,
    SavedComputerListResponse,
    save_session_to_library,
    saved_library_for,
)
from codx.junior.computer.custom_images import (
    CoworkingImage,
    CoworkingImageListResponse,
    CreateCoworkingImageRequest,
    ImageFileContent,
    ImageFileInfo,
    UpdateCoworkingImageRequest,
    can_edit,
    coworking_image_library,
    visible_to,
)
from codx.junior.computer.backend import DesktopControlError, UnsupportedComputerActionError
from codx.junior.computer.folder_images import (
    CreateFolderImageRequest,
    FolderImageBuildResponse,
    FolderImageBuilder,
)
from codx.junior.computer.resize import desktop_size_options
from codx.junior.computer.runtime import ComputerControlError
from codx.junior.computer.vnc_proxy import bridge_vnc, vnc_tickets

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/computers", tags=["computer"])

#: Desktop actions that only read the machine. Observers may run them even when
#: another human owns the control lease.
READ_ONLY_DESKTOP_ACTIONS = {
    "screenshot", "ocr", "screen_size", "windows", "active_window",
    "mouse_position", "clipboard_get", "list_apps",
}


# ============================================================================
# Helpers
# ============================================================================
def _desktop_action_params(req: ComputerSessionActionRequest) -> tuple[str, dict]:
    """Convert the API request into backend action parameters."""
    params = req.model_dump(exclude_none=True)
    action = str(params.pop("action", "") or "").lower().strip()
    if "x2" in params and "to_x" not in params:
        params["to_x"] = params["x2"]
    if "y2" in params and "to_y" not in params:
        params["to_y"] = params["y2"]
    # The UI sends the same fields a human would use; drop API-only fields.
    for key in ("session_id", "chat_id", "action"):
        params.pop(key, None)
    return action, params


def _action_message(action: str, result) -> str:
    """Human-readable summary of a desktop action result."""
    if not isinstance(result, dict):
        return f"{action} completed"
    if action == "screenshot":
        text = (result.get("text") or "").strip()
        return (
            f"Screenshot captured ({result.get('width')}x{result.get('height')})"
            + (f"; OCR read {len(text)} chars" if text else "")
        )
    if action == "ocr":
        return f"OCR read {len((result.get('text') or '').strip())} chars"
    if action == "run_command":
        return f"Command exited with {result.get('exit_code')}"
    if action == "windows":
        return f"{len(result.get('windows') or [])} window(s)"
    if action == "click_text":
        matched = result.get("matched") or {}
        return f"Clicked '{matched.get('text')}' at {matched.get('cx')},{matched.get('cy')}"
    if action == "batch":
        return f"Batch finished ({result.get('steps', 0)} step(s))"
    return f"{action} completed"


# ============================================================================
# CRUD (reuse the browser handlers; same manager and records)
# ============================================================================
@router.get("", response_model=BrowserSessionListResponse, summary="List computer sessions")
async def list_computers(request: Request):
    """List every computer session of the project (all kinds)."""
    return await list_sessions(request)


@router.post(
    "",
    response_model=BrowserSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a computer session",
)
async def create_computer(request: Request, req: BrowserSessionCreateRequest):
    """
    Create and start a computer session.

    ``kind`` selects the machine: ``browser`` (Chromium), ``linux`` (desktop
    container), ``windows``/``macos`` (QEMU VM) or ``remote`` (existing VNC/SSH
    host).  Folder sharing and downloads work for every container kind; remote
    sessions only expose the machine (no bind mounts).
    """
    return await create_session(request, req)


@router.get(
    "/images",
    response_model=ComputerImageListResponse,
    summary="Browse the desktop image library",
)
async def list_computer_images(
    request: Request,
    provider: Optional[str] = None,
    q: Optional[str] = None,
    category: Optional[str] = None,
    kind: str = "linux",
    refresh: bool = False,
):
    """
    List Kasmweb and LinuxServer desktop images with their live-view profile.

    The catalog is curated (desktops and popular applications) and is enriched
    from the LinuxServer API when reachable.  ``refresh`` bypasses the cache.
    """
    await get_session_context(request)
    images = await asyncio.to_thread(
        list_images,
        provider=provider,
        query=q,
        category=category,
        kind=kind,
        refresh=refresh,
    )
    return ComputerImageListResponse(count=len(images), images=images)


@router.get(
    "/images/tags",
    response_model=ComputerImageTagsResponse,
    summary="List tags for one image repository",
)
async def list_computer_image_tags(
    request: Request,
    provider: str,
    repository: str,
    refresh: bool = False,
):
    """Return selectable tags (Docker Hub / LinuxServer API, cached)."""
    await get_session_context(request)
    tags = await asyncio.to_thread(
        list_image_tags,
        provider=provider,
        repository=repository,
        refresh=refresh,
    )
    default = tags[0].name if tags else ""
    return ComputerImageTagsResponse(
        provider=provider,
        repository=repository,
        default_tag=default,
        count=len(tags),
        tags=tags,
    )


@router.get(
    "/images/catalog",
    response_model=CatalogImageListResponse,
    summary="Merged catalog of the image library",
)
async def list_image_catalog(
    request: Request,
    provider: Optional[str] = None,
    q: Optional[str] = None,
    type: Optional[str] = None,
    tag: Optional[str] = None,
    visibility: Optional[str] = None,
    status: Optional[str] = None,
    source: Optional[str] = None,
    kind: str = "linux",
    refresh: bool = False,
):
    """
    One merged feed for the image grid.

    Provider images (linuxserver / kasmweb / browseruse), the project's saved
    computers and the custom coworking gallery come back as a single list of
    cards already filtered server-side: one grid, one request.  Custom images
    keep their whole manifest nested under ``coworking_image`` so the
    create-session form keeps its ENV fields.
    """
    session_ctx = await get_session_context(request)
    library = saved_library_for(_browser_manager(session_ctx))
    gallery, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)

    provider_images, saved_computers, custom_images = await asyncio.gather(
        asyncio.to_thread(
            list_images,
            provider=provider,
            query=q,
            category=None,
            kind=kind,
            refresh=refresh,
        ),
        # Saved computers and custom gallery images are desktops: they cannot
        # be a browser session (no CDP browser inside), so a browser-kind feed
        # only carries browser images.
        asyncio.to_thread(library.list) if (kind or "").lower() != "browser" else asyncio.sleep(0, result=[]),
        asyncio.to_thread(
            gallery.list_visible,
            username=username,
            project_id=project_id,
            is_admin=is_admin,
            q=q,
            visibility=visibility,
            tag=tag,
        ) if (kind or "").lower() != "browser" else asyncio.sleep(0, result=[]),
    )
    items = build_catalog(provider_images, saved_computers, custom_images)
    images = filter_catalog(
        items,
        query=q,
        type=type,
        tag=tag,
        visibility=visibility,
        status=status,
        source=source,
    )
    return CatalogImageListResponse(count=len(images), images=images)


@router.get(
    "/library",
    response_model=SavedComputerListResponse,
    summary="List saved computers",
)
async def list_saved_computers(request: Request):
    """Return reusable computers saved by project users."""
    session_ctx = await get_session_context(request)
    library = saved_library_for(_browser_manager(session_ctx))
    computers = await asyncio.to_thread(library.list)
    return SavedComputerListResponse(count=len(computers), computers=computers)


# ============================================================================
# Custom coworking images (.codx/coworking/images)
#
# Static routes are declared BEFORE "/library/{item_id}" so that
# GET /computers/library/custom is not captured by the dynamic one.
# ============================================================================
def _request_identity(session_ctx) -> tuple[Optional[str], bool]:
    """Username and admin flag of the request behind ``session_ctx``."""
    user = getattr(session_ctx, "user", None)
    username = (getattr(user, "username", "") or "") or None
    role = (getattr(user, "role", "") or "").lower()
    return username, role in ("admin", "owner")


#: Content types of the gallery media (icon / preview).
_MEDIA_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _gallery(session_ctx):
    manager = _browser_manager(session_ctx)
    return coworking_image_library(manager.settings), getattr(manager.settings, "project_id", None)


@router.get(
    "/library/custom",
    response_model=CoworkingImageListResponse,
    summary="List custom coworking images",
)
async def list_coworking_images(
    request: Request,
    q: Optional[str] = None,
    visibility: Optional[str] = None,
    tag: Optional[str] = None,
):
    """
    Custom desktop images the caller may see.

    Visibility scopes the result: ``user`` (creator only), ``project`` (the
    owning project), ``custom`` (a list of projects) and ``global`` (all).
    """
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    images = await asyncio.to_thread(
        library.list_visible,
        username=username,
        project_id=project_id,
        is_admin=is_admin,
        q=q,
        visibility=visibility,
        tag=tag,
    )
    return CoworkingImageListResponse(count=len(images), images=images)


@router.post(
    "/library/custom",
    response_model=CoworkingImage,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom coworking image",
)
async def create_coworking_image(request: Request, req: CreateCoworkingImageRequest):
    """
    Create the image definition folder with its Dockerfile/README scaffold.

    The response carries ``assistant_prompt``: the instruction to hand the
    folder to the ``codx-junior-max`` assistant, which completes the recipe.
    """
    session_ctx = await get_session_context(request)
    library, _project_id = _gallery(session_ctx)
    username, _is_admin = _request_identity(session_ctx)
    try:
        return await asyncio.to_thread(library.create, req, created_by=username)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.post(
    "/library/custom/import",
    response_model=CoworkingImage,
    status_code=status.HTTP_201_CREATED,
    summary="Import an image from Docker Hub or a git repository",
)
async def import_coworking_image(request: Request, req: CreateCoworkingImageRequest):
    """Import an existing image; the folder keeps a reference to its origin."""
    session_ctx = await get_session_context(request)
    library, _project_id = _gallery(session_ctx)
    username, _is_admin = _request_identity(session_ctx)
    extra = dict(
        name=req.name,
        description=req.description,
        tags=req.tags,
        visibility=req.visibility,
        projects=req.projects,
        icon_url=req.icon_url,
        screenshot_url=req.screenshot_url,
    )
    try:
        if req.source == "dockerhub":
            return await asyncio.to_thread(
                library.import_from_dockerhub, req.docker_ref, created_by=username, **extra
            )
        if req.source == "git":
            return await asyncio.to_thread(
                library.import_from_git, req.git_url, created_by=username, git_ref=req.git_ref, **extra
            )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    raise HTTPException(status_code=400, detail="Import source must be 'dockerhub' or 'git'")


def _folder_response(result) -> FolderImageBuildResponse:
    """Map a :class:`FolderBuildResult` into the API model."""
    image = result.image
    as_dict = image.model_dump() if hasattr(image, "model_dump") else image
    return FolderImageBuildResponse(
        image=as_dict,
        scan=result.scan,
        image_ref=result.image_ref,
        built=result.built,
        ok=result.ok,
        log=result.tail() if result.log else "",
        duration=result.duration,
        session_id=getattr(result.session, "id", None),
        live_url=result.live_url,
        live_changes=bool(getattr(image, "live_mount", False)),
        prompt=result.prompt,
        notes=result.notes,
    )


#: Profile that owns a delegated image build. It is a built-in profile with a
#: NARROW toolset — ``get_coworking_image`` (resolve the gallery definition) and
#: ``create_coworking_image`` (build it) — so the task never has to search the
#: project source by the image name.
IMAGE_BUILD_TASK_PROFILE = "coworking_image_builder"
#: Tags of the created task, so the build cards are easy to filter.
IMAGE_BUILD_TASK_TAGS = ["coworking", "image", "build"]


def image_build_task_text(req: CreateFolderImageRequest) -> tuple:
    """
    Name, description and first message of the task that builds a folder image.

    The description is self-contained on purpose: the task is worked by another
    chat (or by an autonomous worker) that never sees this request, so it names
    the tool and every argument the build needs.

    Args:
        req: The folder → image request the user submitted.

    Returns:
        ``(name, description, content)`` of the task.
    """
    folder = (req.folder or "").strip()
    label = folder.rstrip("/") or (req.name or "folder")
    name = f"Build coworking image from {label}"
    prompt = (req.prompt or "").strip() or f"Create an image from the {label} folder"
    live = "on" if req.live else "off"
    run = "yes" if req.run else "no"
    web = "auto" if req.web is None else ("yes" if req.web else "no")
    visibility = req.visibility or "project"
    description = "\n".join(
        [
            "## Context",
            f"The user pressed **Build image** on the coworking gallery entry "
            f"*From folder* for the project folder `{folder}`.",
            "",
            "## Do this",
            "1. Call the `create_coworking_image` tool with:",
            f"   - `folder`: `{folder}`",
            f"   - `prompt`: `{prompt}`",
            f"   - `live`: {live}",
            f"   - `run`: {run}",
            f"   - `web`: {web}",
            f"   - `visibility`: `{visibility}`",
            "2. Report the docker reference, the build result and the live view "
            "URL (or the last line of the build log when it failed).",
            "",
            "## Notes",
            "The build runs `docker build` on the folder recipe and takes "
            "minutes: do not start it twice, and never rebuild when the tool "
            "already reported a built image.",
        ]
    )
    content = "\n".join(
        [
            f"Build the coworking image from the project folder `{folder}` "
            "and tell me when it is ready.",
            "",
            "Everything the build needs is already here: do not search the project.",
            f"- folder: `{folder}`",
            f"- prompt: `{prompt}`",
            f"- live: {live}",
            f"- run: {run}",
            f"- web: {web}",
            f"- visibility: `{visibility}`",
            "",
            "Call `create_coworking_image` with those arguments.",
        ]
    )
    return name, description, content


def image_rebuild_task_text(item) -> tuple:
    """
    Name, description and first message of the task that rebuilds an image.

    The card *Build* button rebuilds an existing definition, so the task must
    not re-inspect the folder (that would overwrite the recipe the definition
    ships): it names the definition by id and lets the tool rebuild it with its
    own ``Dockerfile``.

    Args:
        item: The coworking image definition to rebuild.

    Returns:
        ``(name, description, content)`` of the task.
    """
    image_id = getattr(item, "id", "") or ""
    label = getattr(item, "name", None) or image_id or "image"
    folder = getattr(item, "context_folder", None) or ""
    name = f"Rebuild coworking image {label}"
    description = "\n".join(
        [
            "## Context",
            f"The user pressed **Build** on the coworking gallery entry *{label}* "
            f"(`{image_id}`) to rebuild its Docker image.",
            "",
            "## Do this",
            "1. Call the `create_coworking_image` tool with:",
            f"   - `image_id`: `{image_id}`",
            f"   - `folder`: `{folder}`",
            "2. Report the docker reference and the build result (or the last "
            "line of the build log when it failed).",
            "",
            "## Notes",
            "With `image_id` the tool rebuilds the existing definition with its own "
            "`Dockerfile`: it does not re-inspect the folder and never overwrites "
            "the recipe. The build takes minutes: do not start it twice.",
            f"The definition is the gallery manifest of `{image_id}`, not project "
            "source: `get_coworking_image` resolves it, never a project search.",
        ]
    )
    docker = ""
    docker_image = getattr(item, "docker_image", None)
    if callable(docker_image):
        try:
            docker = docker_image()
        except Exception:  # pragma: no cover - defensive
            docker = ""
    recipe = getattr(item, "dockerfile", None) or "Dockerfile"
    gallery_folder = getattr(item, "folder", None) or ""
    content = "\n".join(
        [
            f"Rebuild the coworking image '{label}' and tell me when it is ready.",
            "",
            "The definition is already resolved: do not search the project.",
            f"- image_id: `{image_id}`",
            *([f"- docker: `{docker}`"] if docker else []),
            *([f"- folder: `{folder}`"] if folder else []),
            *([f"- gallery folder: `{gallery_folder}`"] if gallery_folder else []),
            f"- recipe: `{recipe}`",
            "",
            f"Call `create_coworking_image` with `image_id`: `{image_id}`.",
        ]
    )
    return name, description, content


def create_build_task(
    session,
    name: str,
    description: str,
    content: str,
    username: Optional[str] = None,
    reason: str = "Image build",
) -> dict:
    """
    Create (but do not run) a task that builds a coworking image.

    Shared by the *From folder* build and the rebuild of an existing definition:
    both card the same instructions into a task worked by
    :data:`IMAGE_BUILD_TASK_PROFILE`, the built-in profile that owns only the
    gallery tools (``get_coworking_image`` + ``create_coworking_image``), so the
    task resolves the definition instead of searching the project.

    Args:
        session: The active ``CODXJuniorSession`` (owns the TaskManager).
        name: Task name.
        description: Self-contained description (tool and every argument).
        content: First user message of the task.
        username: Author of the task.
        reason: Prefix of the log line.

    Returns:
        ``{"task_id", "task_name", "task_board", "task_column"}`` of the task.
    """
    task = session.get_task_manager().create_task(
        name=name,
        description=description,
        content=content,
        profiles=[IMAGE_BUILD_TASK_PROFILE],
        tags=list(IMAGE_BUILD_TASK_TAGS),
        status="todo",
        priority="medium",
        user=username,
    )
    logger.info("%s delegated to task '%s'", reason, getattr(task, "id", None))
    return {
        "task_id": getattr(task, "id", None),
        "task_name": getattr(task, "name", name),
        "task_board": getattr(task, "board", None),
        "task_column": getattr(task, "column", None),
    }


def create_image_build_task(
    session,
    req: CreateFolderImageRequest,
    username: Optional[str] = None,
) -> dict:
    """
    Create (but do not run) the codx-junior task that builds the folder image.

    Args:
        session: The active ``CODXJuniorSession`` (owns the TaskManager).
        req: The folder → image request the user submitted.
        username: Author of the task.

    Returns:
        ``{"task_id", "task_name", "task_board", "task_column"}`` of the task.
    """
    name, description, content = image_build_task_text(req)
    return create_build_task(
        session,
        name,
        description,
        content,
        username,
        reason=f"Image build from folder '{(req.folder or '').strip()}'",
    )


def _start_task_turn(session, chat_id: Optional[str]) -> bool:
    """Run the turn of the created task behind the response; never blocks."""
    if not chat_id:
        return False
    turn = getattr(session, "chat_with_project", None)
    if not callable(turn):
        return False

    async def _run() -> None:
        try:
            await turn(chat_id=chat_id)
        except Exception as ex:  # pragma: no cover - defensive
            logger.exception("Image build task '%s' failed: %s", chat_id, ex)

    try:
        asyncio.create_task(_run())
        return True
    except RuntimeError:  # pragma: no cover - no running loop
        logger.warning(
            "Image build task '%s' was created but its turn was not started", chat_id
        )
        return False


async def _delegate_image_build(
    session_ctx,
    req: CreateFolderImageRequest,
    username: Optional[str] = None,
) -> FolderImageBuildResponse:
    """
    Hand the build to a codx-junior task and answer immediately.

    ``docker build`` of a folder image takes minutes, which is far too long for
    an HTTP request: the task card carries the complete instructions, its turn
    is started behind the response and the gallery gets ``queued=true`` with the
    task so it can tell the user a new task was created.
    """
    try:
        created = await asyncio.to_thread(
            create_image_build_task, session_ctx, req, username
        )
    except Exception as ex:
        logger.exception("Could not create the coworking image build task: %s", ex)
        raise HTTPException(
            status_code=500,
            detail=f"Could not create the task that builds the image: {ex}",
        )
    started = _start_task_turn(session_ctx, created.get("task_id"))
    folder = (req.folder or "").strip()
    name = created.get("task_name") or f"Build coworking image from {folder}"
    return FolderImageBuildResponse(
        queued=True,
        task_id=created.get("task_id"),
        task_name=name,
        task_board=created.get("task_board"),
        task_column=created.get("task_column"),
        task_started=started,
        live_changes=bool(req.live),
        prompt=req.prompt or "",
        image_ref="",
        notes=[f"A codx-junior task builds the image from '{folder}'"],
        message=(
            f"A new task '{name}' was created to build the image from "
            f"'{folder}'. The build runs there, so you can keep working."
        ),
    )


async def _delegate_image_rebuild(
    session_ctx,
    item,
    username: Optional[str] = None,
) -> FolderImageBuildResponse:
    """
    Hand the rebuild of an existing definition to a task and answer at once.

    The card *Build* button rebuilds a definition, which is the same minutes long
    ``docker build``: the task carries the image id, its turn is started behind
    the response and the gallery gets ``queued=true`` with the created task.

    Args:
        session_ctx: The active ``CODXJuniorSession``.
        item: The definition to rebuild.
        username: Author of the task.

    Returns:
        The queued answer naming the created task.
    """
    name, description, content = image_rebuild_task_text(item)
    try:
        created = await asyncio.to_thread(
            create_build_task, session_ctx, name, description, content, username
        )
    except Exception as ex:
        logger.exception("Could not create the coworking image rebuild task: %s", ex)
        raise HTTPException(
            status_code=500,
            detail=f"Could not create the task that rebuilds the image: {ex}",
        )
    started = _start_task_turn(session_ctx, created.get("task_id"))
    label = getattr(item, "name", None) or getattr(item, "id", "")
    task_name = created.get("task_name") or name
    return FolderImageBuildResponse(
        queued=True,
        task_id=created.get("task_id"),
        task_name=task_name,
        task_board=created.get("task_board"),
        task_column=created.get("task_column"),
        task_started=started,
        live_changes=bool(getattr(item, "live_mount", False)),
        image_ref="",
        notes=[f"A codx-junior task rebuilds '{label}'"],
        message=(
            f"A new task '{task_name}' was created to rebuild '{label}'. The build "
            "runs there, so you can keep working."
        ),
    )


@router.post(
    "/library/custom/from-folder",
    response_model=FolderImageBuildResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Build a coworking image from a project folder",
)
async def create_coworking_image_from_folder(request: Request, req: CreateFolderImageRequest):
    """
    Inspect a project folder, write the docker recipe, build the image and
    (optionally) run it.

    The folder is the build context: a folder that already ships a
    ``Dockerfile`` keeps it, any other folder gets a recipe generated from what
    the inspection found (static site, Node app, Python app).  ``live=true``
    also bind mounts the folder into every session, so a change on disk shows up
    in the container without rebuilding the image.

    With ``as_task`` the build is not executed here: a codx-junior task is
    created with the complete build instructions, its turn is started behind the
    response and the request answers ``queued=true`` with the created task, so
    the gallery can tell the user a new task was created instead of blocking the
    page for the minutes a ``docker build`` takes.
    """
    session_ctx = await get_session_context(request)
    username, _is_admin = _request_identity(session_ctx)
    if req.as_task:
        return await _delegate_image_build(session_ctx, req, username)
    library, _project_id = _gallery(session_ctx)
    manager = _browser_manager(session_ctx)
    builder = FolderImageBuilder(library, getattr(manager.settings, "abs_project_path", None))
    payload = req.model_copy(update={"created_by": username})
    try:
        result = await asyncio.to_thread(builder.create, payload, manager if req.run else None, None)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return _folder_response(result)


@router.post(
    "/library/custom/{image_id}/build",
    response_model=FolderImageBuildResponse,
    summary="Build a custom coworking image",
)
async def build_coworking_image(request: Request, image_id: str, as_task: bool = False):
    """
    Build the Docker image of a definition (``docker build`` of its context).

    With ``as_task`` the build is not executed here: a codx-junior task is
    created with the complete rebuild instructions (the image id included), its
    turn is started behind the response and the request answers ``queued=true``
    with the created task, so pressing *Build* on a card never blocks the
    gallery for the minutes a ``docker build`` takes.
    """
    session_ctx = await get_session_context(request)
    library, _project_id = _gallery(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if as_task:
        username, _is_admin = _request_identity(session_ctx)
        return await _delegate_image_rebuild(session_ctx, item, username)
    manager = _browser_manager(session_ctx)
    builder = FolderImageBuilder(library, getattr(manager.settings, "abs_project_path", None))
    try:
        result = await asyncio.to_thread(builder.build, image_id)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return _folder_response(result)


@router.get(
    "/library/custom/{image_id}",
    response_model=CoworkingImage,
    summary="Get a custom coworking image",
)
async def get_coworking_image(request: Request, image_id: str):
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if not visible_to(item, username=username, project_id=project_id, is_admin=is_admin):
        raise HTTPException(status_code=403, detail="This image is not shared with you")
    return item


@router.put(
    "/library/custom/{image_id}",
    response_model=CoworkingImage,
    summary="Update a custom coworking image",
)
async def update_coworking_image(
    request: Request,
    image_id: str,
    req: UpdateCoworkingImageRequest,
):
    """Update the definition: name, description, tags, media or visibility."""
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if not can_edit(item, username=username, project_id=project_id, is_admin=is_admin):
        raise HTTPException(status_code=403, detail="Only the owner or an admin can edit this image")
    try:
        updated = await asyncio.to_thread(library.update, image_id, req)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return updated


@router.delete(
    "/library/custom/{image_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a custom coworking image",
)
async def delete_coworking_image(request: Request, image_id: str):
    """Delete the definition folder (Dockerfile, support files and media)."""
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if not can_edit(item, username=username, project_id=project_id, is_admin=is_admin):
        raise HTTPException(status_code=403, detail="Only the owner or an admin can delete this image")
    await asyncio.to_thread(library.delete, image_id)
    return None


@router.get(
    "/library/custom/{image_id}/files",
    response_model=list[ImageFileInfo],
    summary="Files of a custom coworking image",
)
async def list_coworking_image_files(request: Request, image_id: str):
    """List the definition folder: manifest, Dockerfile, support files, media."""
    session_ctx = await get_session_context(request)
    library, _project_id = _gallery(session_ctx)
    if not await asyncio.to_thread(library.get, image_id):
        raise HTTPException(status_code=404, detail="Coworking image not found")
    return await asyncio.to_thread(library.files, image_id)


@router.get(
    "/library/custom/{image_id}/file",
    response_model=ImageFileContent,
    summary="Read one file of a custom coworking image",
)
async def read_coworking_image_file(request: Request, image_id: str, path: str = Query(...)):
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if not visible_to(item, username=username, project_id=project_id, is_admin=is_admin):
        raise HTTPException(status_code=403, detail="This image is not shared with you")
    try:
        return await asyncio.to_thread(library.read_file, image_id, path)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="File not found")


@router.get(
    "/library/custom/{image_id}/media",
    summary="Serve the icon or preview of a custom coworking image",
)
async def get_coworking_image_media(
    request: Request,
    image_id: str,
    path: str = Query(..., description="Folder-relative media path, e.g. media/icon.svg"),
):
    """
    Stream one media file of the definition folder.

    The manifest declares ``media``, ``icon_url`` and ``screenshot_url`` as
    folder-relative paths; this endpoint turns them into URLs the gallery can
    render, so a card shows the real icon and preview of the image.
    """
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if not visible_to(item, username=username, project_id=project_id, is_admin=is_admin):
        raise HTTPException(status_code=403, detail="This image is not shared with you")
    try:
        media_path = await asyncio.to_thread(library.file_path, image_id, path)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Media not found")
    if not os.path.isfile(media_path):
        raise HTTPException(status_code=404, detail="Media not found")
    media_type = _MEDIA_TYPES.get(os.path.splitext(media_path)[1].lower(), "application/octet-stream")
    return FileResponse(media_path, media_type=media_type)


@router.put(
    "/library/custom/{image_id}/file",
    response_model=ImageFileContent,
    summary="Write one file of a custom coworking image",
)
async def write_coworking_image_file(
    request: Request,
    image_id: str,
    req: ImageFileContent,
):
    """Save the Dockerfile or a support file edited in the gallery."""
    session_ctx = await get_session_context(request)
    library, project_id = _gallery(session_ctx)
    username, is_admin = _request_identity(session_ctx)
    item = await asyncio.to_thread(library.get, image_id)
    if not item:
        raise HTTPException(status_code=404, detail="Coworking image not found")
    if not can_edit(item, username=username, project_id=project_id, is_admin=is_admin):
        raise HTTPException(status_code=403, detail="Only the owner or an admin can edit this image")
    try:
        return await asyncio.to_thread(library.write_file, image_id, req.path, req.content)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))


@router.get(
    "/library/{item_id}/preview",
    summary="Saved computer preview",
)
async def get_saved_computer_preview(request: Request, item_id: str):
    """Return the screenshot captured when the computer was saved."""
    session_ctx = await get_session_context(request)
    library = saved_library_for(_browser_manager(session_ctx))
    path = library.preview_path(item_id)
    if not library.get(item_id) or not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Preview not found")
    return FileResponse(path, media_type="image/png")


@router.get(
    "/library/{item_id}",
    response_model=SavedComputer,
    summary="Get a saved computer",
)
async def get_saved_computer(request: Request, item_id: str):
    session_ctx = await get_session_context(request)
    library = saved_library_for(_browser_manager(session_ctx))
    item = await asyncio.to_thread(library.get, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Saved computer not found")
    return item


@router.delete(
    "/library/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a saved computer",
)
async def delete_saved_computer(request: Request, item_id: str):
    """Delete the library entry and its local Docker image."""
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    library = saved_library_for(manager)
    item = await asyncio.to_thread(library.get, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Saved computer not found")
    in_use = [
        session for session in manager.list_sessions()
        if getattr(session, "library_item_id", None) == item_id
    ]
    if in_use:
        names = ", ".join(session.name or session.id[:8] for session in in_use[:5])
        raise HTTPException(
            status_code=409,
            detail=f"Saved computer is used by running session(s): {names}",
        )
    user = getattr(session_ctx, "user", None)
    username = getattr(user, "username", "") or ""
    if item.created_by and item.created_by != username and getattr(user, "role", "") != "admin":
        raise HTTPException(status_code=403, detail="Only the creator or an admin can delete this saved computer")
    await asyncio.to_thread(library.delete, item_id)
    return None


@router.get(
    "/desktop-sizes",
    response_model=ComputerDesktopSizesResponse,
    summary="Desktop-size selector options",
)
async def list_desktop_sizes(request: Request):
    """
    Return the options for the desktop-size selector.

    ``auto`` is first and is the default: the machine resizes to the client
    viewport.  Fixed presets keep a resolution and let the viewer scale the
    framebuffer; ``custom`` asks the UI for a width/height pair.
    """
    await get_session_context(request)
    options = desktop_size_options()
    return ComputerDesktopSizesResponse(
        count=len(options),
        default="auto",
        presets=[ComputerDesktopSizePreset(**option) for option in options],
    )


@router.get(
    "/{session_id}",
    response_model=BrowserSessionResponse,
    summary="Get a computer session",
)
async def get_computer(request: Request, session_id: str):
    """Return one session with its live-view and control endpoints."""
    return await get_session(request, session_id)


@router.put("/{session_id}", response_model=BrowserSessionResponse, summary="Update a computer session")
async def update_computer(request: Request, session_id: str, req: BrowserSessionUpdateRequest):
    """Update the name, connection or advanced image/resource settings."""
    return await update_session(request, session_id, req)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a computer session")
async def delete_computer(request: Request, session_id: str, background: bool = False):
    """
    Stop and delete a session (profile/storage is moved to trash).

    ``background=true`` accepts the order and answers at once: the frontend can
    continue while the container is stopped and the profile is removed, and the
    progress travels through the ``computer_sessions`` collection event.
    """
    return await delete_session(request, session_id, background=background)


@router.post("/{session_id}/chat", response_model=BrowserSessionChatResponse, summary="Open the session chat")
async def open_chat(request: Request, session_id: str, req: Optional[BrowserSessionChatRequest] = None):
    """Reuse or create the chat linked to the session (browser or computer profile)."""
    return await open_session_chat(request, session_id, req)


# ============================================================================
# Actions
# ============================================================================
@router.post("/{session_id}/action", response_model=BrowserActionResponse, summary="Execute an action")
async def execute_computer_action(
    request: Request,
    session_id: str,
    req: ComputerSessionActionRequest,
):
    """
    Execute an action on the shared machine.

    Browser sessions accept the page actions (navigate, click, fill, snapshot,
    batch...).  Desktop sessions accept the computer actions (screenshot, ocr,
    click, click_text, type, key, run_command, open_app, windows, batch...).

    Desktop coordinates are **display pixels**; the UI scales the rendered
    screenshot back to them before calling this endpoint.
    """
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    action = (req.action or "").strip().lower()
    if action not in READ_ONLY_DESKTOP_ACTIONS:
        require_user_control(
            session,
            requester_from_request(request, session_ctx),
        )
    if session.kind == "browser":
        browser_req = BrowserSessionActionRequest(
            action=req.action,
            selector=req.selector,
            ref=req.ref,
            text=req.text,
            value=req.value,
            url=req.url,
            script=req.script,
            key=req.key or req.combo,
            timeout=int(req.timeout * 1000) if req.timeout else 5000,
            x=req.x or 0,
            y=req.y or 0,
            full_page=req.full_page if req.full_page is not None else True,
            steps=req.steps,
            variables=req.variables,
        )
        return await execute_action(request, session_id, browser_req)

    if session.status != "running":
        raise HTTPException(
            status_code=400,
            detail=f"Session is not running (status: {session.status})",
        )
    action, params = _desktop_action_params(req)
    if not action:
        raise HTTPException(status_code=400, detail="action is required")
    try:
        runtime = await manager.get_runtime(session)
        if action == "batch":
            result = await runtime.run_steps(
                params.get("steps") or [],
                params.get("variables") or {},
                force=True,
                actor="user",
            )
        else:
            result = await runtime.run(action, force=True, actor="user", **params)
        session = getattr(runtime, "session", None) or session
        return BrowserActionResponse(
            success=True,
            message=_action_message(action, result),
            data=result if isinstance(result, dict) else {"result": result},
        )
    except ComputerControlError as ex:
        raise HTTPException(status_code=409, detail=str(ex))
    except UnsupportedComputerActionError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except DesktopControlError as ex:
        logger.warning("Desktop action '%s' failed for %s: %s", action, session_id[:8], ex)
        raise HTTPException(status_code=502, detail=str(ex))
    except HTTPException:
        raise
    except Exception as ex:
        logger.exception("Desktop action '%s' failed: %s", action, ex)
        raise HTTPException(status_code=500, detail=str(ex))


@router.post("/{session_id}/screenshot", response_model=BrowserScreenshotResponse, summary="Screenshot")
async def take_computer_screenshot(
    request: Request,
    session_id: str,
    req: Optional[ComputerScreenshotRequest] = None,
):
    """Capture the page (browser) or desktop (computer) as a PNG data URI."""
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.kind == "browser":
        return await take_browser_screenshot(request, session_id, req)
    if session.status != "running":
        return BrowserScreenshotResponse(success=False, error="Session is not running")
    try:
        runtime = await manager.get_runtime(session)
        result = await runtime.screenshot(
            include_text=bool(req.include_text) if req and req.include_text is not None else True,
            max_width=int(req.max_width) if req and req.max_width else 1600,
            actor="user",
        )
        return BrowserScreenshotResponse(
            success=True,
            screenshot=result.get("image"),
            data={key: value for key, value in result.items() if key != "image"},
        )
    except Exception as ex:
        logger.warning("Computer screenshot failed for %s: %s", session_id[:8], ex)
        return BrowserScreenshotResponse(success=False, error=str(ex))


async def take_browser_screenshot(request: Request, session_id: str, req=None):
    """Delegate to the browser screenshot handler (lazy import avoids a cycle)."""
    from codx.junior.api.browser import take_screenshot

    browser_req = BrowserScreenshotRequest(full_page=True)
    return await take_screenshot(request, session_id, browser_req)


@router.get("/{session_id}/source", summary="Browser page source")
async def get_computer_source(request: Request, session_id: str):
    """Return the page HTML (browser sessions only)."""
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.kind != "browser":
        raise HTTPException(
            status_code=400,
            detail="Page source is only available for browser sessions; use action='ocr' for desktops",
        )
    return await get_source(request, session_id)


# ============================================================================
# Audit / files / control / lifecycle
# ============================================================================
@router.get("/{session_id}/activity", summary="Shared activity trail")
async def get_computer_activity(
    request: Request,
    session_id: str,
    limit: int = 100,
    actor: Optional[str] = None,
    since: Optional[str] = None,
):
    """Return recent user/AI actions on the session."""
    return await get_activity(request, session_id, limit=limit, actor=actor, since=since)


@router.get("/{session_id}/cost", summary="AI cost of linked chats")
async def get_computer_cost(request: Request, session_id: str):
    """Return the cost summary of the chats connected to the session."""
    return await get_cost(request, session_id)


@router.get("/{session_id}/files", summary="Mounted folders and shared files")
async def get_computer_files(request: Request, session_id: str, limit: int = 200):
    """Return the folder mapping and the files saved by the machine."""
    return await get_shared_files(request, session_id, limit=limit)


@router.post(
    "/{session_id}/join",
    response_model=BrowserSessionResponse,
    summary="Join a shared session (presence heartbeat)",
)
async def join_computer_session(
    request: Request,
    session_id: str,
    req: Optional[ComputerPresenceRequest] = None,
):
    """
    Register this tab/device as a watcher of the session.

    Idempotent and cheap: the client calls it on open and every ~15 s.  It also
    returns the latest session record, so the participant list, control mode and
    pending request stay fresh without polling the full list.
    """
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    browser_session = manager.get_session(session_id)
    if not browser_session:
        raise HTTPException(status_code=404, detail="Session not found")
    requester = requester_from_request(request, session_ctx, req)
    browser_session.ensure_participant(
        requester.participant_id,
        username=requester.username,
        name=requester.display_name,
        avatar=requester.avatar,
        role=requester.role,
    )
    if browser_session.live_view == "web":
        # The heartbeat is what a web-IDE card polls: promoting the machine here
        # is what turns "still preparing" into the embedded IDE without waiting
        # for a /browser/{id} read that this screen never makes.
        await asyncio.to_thread(
            browser_manager.refresh_web_app_sessions, [browser_session]
        )
    requested_mode = getattr(req, "control_mode", None) if req else None
    if requested_mode and requested_mode != browser_session.control_mode:
        browser_session.set_session_control_mode(
            requested_mode,
            username=requester.username,
            participant_id=requester.participant_id,
            is_admin=requester.is_admin,
        )
    manager.save_session(browser_session)
    runtime = manager.peek_runtime(session_id)
    if runtime is not None and getattr(runtime, "session", None) is not None:
        runtime.session = browser_session
    browser_events.broadcast_participants(browser_session)
    return BrowserSessionResponse(**browser_session.to_public_dict())


@router.post(
    "/{session_id}/leave",
    response_model=BrowserSessionResponse,
    summary="Leave a shared session",
)
async def leave_computer_session(
    request: Request,
    session_id: str,
    req: Optional[ComputerPresenceRequest] = None,
):
    """Remove this tab/device from the participant list (best effort)."""
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    browser_session = manager.get_session(session_id)
    if not browser_session:
        raise HTTPException(status_code=404, detail="Session not found")
    requester = requester_from_request(request, session_ctx, req)
    browser_session.leave_participant(requester.participant_id)
    manager.save_session(browser_session)
    runtime = manager.peek_runtime(session_id)
    if runtime is not None and getattr(runtime, "session", None) is not None:
        runtime.session = browser_session
    browser_events.broadcast_participants(browser_session)
    browser_events.broadcast_control(browser_session)
    return BrowserSessionResponse(**browser_session.to_public_dict())


@router.post("/{session_id}/control", response_model=BrowserControlResponse, summary="Control lease")
async def control_computer(request: Request, session_id: str, req: BrowserControlRequest):
    """
    Move the human/AI control lease.

    ``take_control``/``request_control`` claim or ask for the lease (honouring
    the session's ``control_mode``), ``approve_request``/``deny_request`` let
    the owner resolve a request, and ``give_back`` returns it to the AI.
    ``set_mode`` switches the sharing mode between ``auto`` and ``request``.
    """
    return await control_session(request, session_id, req)


@router.post("/{session_id}/restart", response_model=BrowserSessionResponse, summary="Restart")
async def restart_computer(request: Request, session_id: str):
    """Restart the container machine (profile/storage preserved)."""
    return await restart_session(request, session_id)


@router.post("/{session_id}/redeploy", response_model=BrowserSessionResponse, summary="Redeploy")
async def redeploy_computer(request: Request, session_id: str, background: bool = True):
    """
    Rebuild the container of a co-desktop on this machine.

    This is the path for a project moved to another machine: the session record
    travelled with the project, the container and its absolute mount paths did
    not. The browser profile, the VM disk and the settings are preserved; only
    the container is new. With ``background=true`` the order is accepted at once.
    """
    return await redeploy_session(request, session_id, background)


@router.post("/{session_id}/stop", response_model=BrowserSessionResponse, summary="Stop")
async def stop_computer(request: Request, session_id: str):
    """Stop the machine but keep it for restart."""
    return await stop_session(request, session_id)


# ---------------------------------------------------------------------------
# Record a browser flow and turn it into a reusable recipe.
# The implementations live in ``api/browser.py``: the legacy /api/browsers
# routes and the canonical /api/computers routes share one code path.
# ---------------------------------------------------------------------------
router.add_api_route(
    "/{session_id}/recording",
    recording_state,
    methods=["GET"],
    summary="Get the recording state",
)
router.add_api_route(
    "/{session_id}/recording/start",
    recording_start,
    methods=["POST"],
    summary="Start recording the human's actions",
)
router.add_api_route(
    "/{session_id}/recording/stop",
    recording_stop,
    methods=["POST"],
    response_model=BrowserRecordingStopResponse,
    summary="Stop recording and preview the steps",
)
router.add_api_route(
    "/{session_id}/recording/save",
    recording_save,
    methods=["POST"],
    summary="Save the recorded flow as a reusable script",
)
router.add_api_route(
    "/{session_id}/recording/analyze",
    recording_analyze,
    methods=["POST"],
    summary="Review the recording with codx-junior and update the recipe",
)
router.add_api_route(
    "/{session_id}/recording",
    recording_cancel,
    methods=["DELETE"],
    summary="Discard the current recording",
)
router.add_api_route(
    "/{session_id}/scripts",
    list_session_scripts,
    methods=["GET"],
    summary="List recipes for the session's site",
)
router.add_api_route(
    "/{session_id}/scripts/{script_id}",
    get_session_script,
    methods=["GET"],
    summary="Read one recipe",
)
router.add_api_route(
    "/{session_id}/scripts/{script_id}",
    update_session_script,
    methods=["PUT"],
    summary="Edit a recipe",
)
router.add_api_route(
    "/{session_id}/scripts/{script_id}",
    delete_session_script,
    methods=["DELETE"],
    summary="Delete a recipe",
)
router.add_api_route(
    "/{session_id}/scripts/{script_id}/run",
    run_session_script,
    methods=["POST"],
    summary="Run a recipe on the shared browser",
)


@router.post(
    "/{session_id}/save",
    response_model=SavedComputer,
    summary="Save a running computer to the library",
)
async def save_computer_to_library(
    request: Request,
    session_id: str,
    req: SaveComputerRequest,
):
    """
    Commit the session container and store it as a reusable project computer.

    Linux/Kasmweb desktops only: VM state lives on a separate disk volume.
    """
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    user = getattr(session_ctx, "user", None)
    username = getattr(user, "username", "") or ""
    try:
        return await save_session_to_library(
            manager,
            session,
            name=req.name,
            description=req.description,
            include_profile=bool(req.include_profile),
            created_by=username,
        )
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    except Exception as ex:
        logger.exception("Could not save computer %s: %s", session_id[:8], ex)
        raise HTTPException(status_code=500, detail=str(ex))


@router.post(
    "/{session_id}/viewer-credentials",
    response_model=ComputerViewerCredentialsResponse,
    summary="Get live-view login credentials",
)
async def get_viewer_credentials(request: Request, session_id: str, role: Optional[str] = None):
    """
    Return the login credentials the embedded live view needs.

    Two humans may watch one machine: the control owner receives the full
    password, observers receive the separate view-only password (KasmVNC then
    refuses their input, even if they bypass the UI overlay).  Pass
    ``?role=view`` to force the view-only credential (used by an observer's
    iframe and by "watch only" links).
    """
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.viewer_password:
        raise HTTPException(
            status_code=400,
            detail="This session does not use password-protected KasmVNC",
        )
    requester = requester_from_request(request, session_ctx)
    requested_role = str(role or "").strip().lower()
    # Only the human that actually owns the lease gets the full password. When
    # the AI drives there is no human owner yet: the first click claims the
    # lease (auto/request), and only then does the credential switch to full.
    may_control = bool(requester.is_admin) or session.control_owner_matches(
        requester.username,
        requester.participant_id,
    )
    view_only = (
        requested_role in ("view", "view-only", "viewer")
        or not may_control
    )
    password = (
        session.viewer_view_password or session.viewer_password
        if view_only
        else session.viewer_password
    )
    note = (
        "View-only credentials: this window can watch but not type or click."
        if view_only
        else "Log in to the embedded KasmVNC view with these credentials."
    )
    return ComputerViewerCredentialsResponse(
        session_id=session.id,
        live_view=session.live_view or "kasmvnc",
        user=session.viewer_user or "kasm_user",
        password=password,
        role="view" if view_only else "control",
        view_only=view_only,
        note=note,
    )


# ============================================================================
# Live view: one-time ticket + raw RFB WebSocket bridge
# ============================================================================
@router.post(
    "/{session_id}/vnc-ticket",
    response_model=ComputerVncTicketResponse,
    summary="Issue a one-time noVNC ticket",
)
async def create_vnc_ticket(request: Request, session_id: str):
    """
    Return a short-lived WebSocket path for the built-in noVNC viewer.

    The path is relative and already contains the ticket, so the long-lived JWT
    is never placed in a WebSocket URL.  The ticket is bound to this session's
    VNC endpoint and can be redeemed once.
    """
    session_ctx = await get_session_context(request)
    manager = _browser_manager(session_ctx)
    session = manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.vnc_host or session.control != "vnc":
        raise HTTPException(
            status_code=400,
            detail=(
                "Session has no raw VNC endpoint; browser/Linux sessions use "
                "their web live view (vnc_url/vnc_path)"
            ),
        )
    user = getattr(getattr(session_ctx, "user", None), "username", "") or ""
    ticket = vnc_tickets.issue(
        session.id,
        host=session.vnc_host,
        port=session.vnc_port or 5900,
        user=user,
        session=session,
        manager=manager,
    )
    return ComputerVncTicketResponse(
        session_id=session.id,
        socket_path=f"/api/computers/{session.id}/vnc?ticket={ticket.value}",
        # The ticket is already authenticated and single-use; giving the viewer
        # the session password here avoids putting it in the general session
        # record that the UI/Socket.IO receive.
        password=session.vnc_password,
        expires_in=vnc_tickets.ttl,
    )


@router.websocket("/{session_id}/vnc")
async def computer_vnc_websocket(
    websocket: WebSocket,
    session_id: str,
    ticket: str = Query("", description="Single-use ticket from POST …/vnc-ticket"),
):
    """Tunnel raw RFB bytes between the browser's noVNC client and the machine."""
    ticket_data = vnc_tickets.consume(ticket)
    if ticket_data is None:
        # Close before accept: no unauthenticated WebSocket is upgraded.
        await websocket.close(code=4401, reason="Invalid or expired VNC ticket")
        return
    if ticket_data.session_id != session_id:
        await websocket.close(code=4403, reason="Ticket does not match this session")
        return
    await websocket.accept()
    logger.info(
        "VNC bridge open: session=%s host=%s:%s user=%s",
        session_id[:8], ticket_data.host, ticket_data.port, ticket_data.user or "-",
    )

    last_input = {"at": 0.0}

    def on_user_input():
        """Mark the human active (throttled) when their RFB input crosses."""
        now = time.monotonic()
        if now - last_input["at"] < 1.0:
            return
        last_input["at"] = now
        target = ticket_data.session
        if target is None:
            return
        target.mark_user_active(seconds=10)
        manager = ticket_data.manager
        if manager is not None:
            try:
                manager.save_session(target)
                from codx.junior.browser import events as browser_events
                browser_events.broadcast_control(target)
            except Exception:
                logger.debug("Could not persist VNC user activity", exc_info=True)

    await bridge_vnc(
        websocket,
        ticket_data.host,
        ticket_data.port,
        on_input=on_user_input,
    )
    logger.info("VNC bridge closed: session=%s", session_id[:8])


# Made with ❤️ by codx-junior
