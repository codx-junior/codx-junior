"""Media API of the Project's Channel: providers, queue, episodes and assets.

Thin HTTP layer over ``codx.junior.media`` (models, store, budget, providers).
No business logic lives here: the endpoints only translate a request into a
``MediaStore``/``ProviderRegistry``/``BudgetGate`` call and dump the result as
plain json, so the client can consume it directly.

The router is auto discovered: ``codx.junior.api.discover_routers()`` imports
every module of this package and registers its ``router`` with the ``/api``
prefix, so ``APIRouter(prefix="/media")`` serves ``/api/media/*``.
"""

import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import ValidationError

from codx.junior.api import get_current_session
from codx.junior.engine import CODXJuniorSession
from codx.junior.media.budget import BudgetGate
from codx.junior.media.channels import (
    DOOR_PURPOSES,
    DOORS,
    PAGE_CSP,
    POSTER_MIME,
    describe_channels,
    page_headers,
    resolve_channel,
    sealed_filename,
)
from codx.junior.media.model import EpisodeIR, MediaJob, ProviderInfo
from codx.junior.media.providers import default_image_registry
from codx.junior.media.providers.animation_local import (
    GIF_MIME,
    LocalAnimationProvider,
    frame_plan,
    normalize_animation_request,
    render_animation_gif,
)
from codx.junior.media.providers.html_page import (
    PAGE_MIME,
    LocalPageProvider,
    extract_page_script,
    normalize_page_request,
    page_stats,
    render_page_poster_png,
)
from codx.junior.media.store import MediaStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/media", tags=["media"])

#: Budget mirror kept next to the jobs/episodes/assets of the project store
BUDGET_FILENAME = "budget.json"
#: Never return more than this many jobs in a single queue snapshot
MAX_QUEUE_JOBS = 50
#: An asset id is a content hash; anything with a separator cannot be served
ASSET_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")

#: A page is a document, so it is served from an opaque origin: the sandbox
#: directive drops cookies and storage, and the policy forbids every network
#: fetch, so a page can never call home (no exfiltration through an asset).
#: The policy itself lives in :mod:`codx.junior.media.channels`, so the served
#: headers and the declared door profiles can never disagree.
PAGE_HEADERS = {
    **page_headers(),
    "Cache-Control": "private, max-age=60",
}

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def project_path(session: CODXJuniorSession) -> Path:
    """Project directory of the active session."""
    settings = getattr(session, "settings", None)
    path = getattr(settings, "abs_project_path", None) or getattr(
        settings, "project_path", None
    )
    if not path:
        raise HTTPException(
            status_code=400, detail="The active session has no project path"
        )
    return Path(path)


def store_for_project(project_dir: Path) -> MediaStore:
    """Store of a project: ``<project>/.codx/media``."""
    return MediaStore.for_project(Path(project_dir))


def budget_for_store(store: MediaStore) -> BudgetGate:
    """Budget gate bound to the store, so its counters survive a restart."""
    return BudgetGate(path=store.root / BUDGET_FILENAME)


def _store(session: CODXJuniorSession) -> MediaStore:
    return store_for_project(project_path(session))


def _provider_infos() -> List[ProviderInfo]:
    """Descriptions of the built in image providers (empty when unavailable)."""
    try:
        return default_image_registry().list()
    except Exception as ex:  # noqa: BLE001 - a broken provider must not 500
        logger.warning("Cannot describe the media providers: %s", ex)
        return []


def _queue_counts(jobs: List[MediaJob]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for job in jobs:
        counts[job.state] = counts.get(job.state, 0) + 1
    return dict(sorted(counts.items()))


def asset_file(store: MediaStore, asset_id: str) -> Path:
    """Resolve ``asset_id`` to a file stored under ``<store>/assets``.

    Raises 400 when the id could escape the store (separators, ``..``) and 404
    when no stored file matches it. Content addressed assets live in sharded
    folders (``assets/<id[:2]>/<id><ext>``), hence the shard lookup.
    """
    value = (asset_id or "").strip()
    if not value or ".." in value or not ASSET_ID_PATTERN.fullmatch(value):
        raise HTTPException(status_code=400, detail=f"Invalid asset id: {asset_id!r}")

    root = store.assets_dir.resolve()
    shard = store.assets_dir / value[:2]
    found: Optional[Path] = None
    if shard.is_dir():
        for candidate in sorted(shard.iterdir()):
            if candidate.is_file() and (
                candidate.stem == value or candidate.name == value
            ):
                found = candidate
                break
    if found is None:
        raise HTTPException(status_code=404, detail=f"Asset not found: {value}")

    resolved = found.resolve()
    if resolved != root and root not in resolved.parents:
        raise HTTPException(status_code=400, detail=f"Invalid asset id: {asset_id!r}")
    return resolved


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────


@router.get("/providers")
async def list_providers(
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Registered media providers, their capabilities and the budget snapshot."""
    store = _store(session)
    infos = _provider_infos()
    capabilities = sorted({info.capability for info in infos})
    return {
        "providers": [info.model_dump(mode="json") for info in infos],
        "capabilities": capabilities,
        "budget": budget_for_store(store).snapshot(),
    }


@router.get("/queue")
async def get_queue(
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Job counts per state plus the oldest jobs (at most ``MAX_QUEUE_JOBS``)."""
    store = _store(session)
    jobs = store.list_jobs()
    return {
        "counts": _queue_counts(jobs),
        "jobs": [job.model_dump(mode="json") for job in jobs[:MAX_QUEUE_JOBS]],
    }


@router.post("/episodes")
async def create_episode(
    payload: Dict[str, Any] = Body(...),
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Persist an ``EpisodeIR`` shaped body and return the stored ir."""
    store = _store(session)
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400, detail="An episode payload must be a json object"
        )
    try:
        ir = EpisodeIR.model_validate(payload)
    except ValidationError as ex:
        raise HTTPException(
            status_code=400, detail={"message": "Invalid episode payload", "errors": ex.errors()[:5]}
        )
    return store.put_episode(ir).model_dump(mode="json")


@router.get("/episodes/{episode_id}")
async def get_episode(
    episode_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Stored ``EpisodeIR`` or 404 when the episode is unknown."""
    store = _store(session)
    ir = store.get_episode(episode_id)
    if ir is None:
        raise HTTPException(status_code=404, detail=f"Episode not found: {episode_id}")
    return ir.model_dump(mode="json")


@router.get("/assets/{asset_id}")
async def get_asset(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> FileResponse:
    """Serve an asset file resolved inside the project store root."""
    path = asset_file(_store(session), asset_id)
    return FileResponse(path)


@router.post("/animations")
async def create_animation(
    payload: Dict[str, Any] = Body(...),
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Render (or reuse) an animated explanation and return its stored asset.

    The body is the animation script: ``title``, ``subtitle``, ``steps`` (an
    ordered list), ``format`` (``16:9``/``9:16``), ``theme`` plus the optional
    ``step_frames``/``frame_ms`` timing. Rendering is offline, free and
    deterministic, and a repeated identical request returns the cached asset.
    """
    store = _store(session)
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400, detail="An animation payload must be a json object"
        )

    provider = LocalAnimationProvider()
    if not provider.available():
        raise HTTPException(
            status_code=503,
            detail="Pillow is not installed: the local animation provider cannot render",
        )

    try:
        asset = provider.render(payload, store)
    except Exception as ex:  # noqa: BLE001 - a render failure is a client error
        logger.exception("Error rendering animation: %s", ex)
        raise HTTPException(status_code=400, detail=f"Animation render failed: {ex}")

    plan = frame_plan(normalize_animation_request(payload))
    return {
        "asset": asset.model_dump(mode="json"),
        "url": f"/api/media/assets/{asset.asset_id}",
        "frames": plan["frames"],
        "duration_ms": plan["duration_ms"],
        "steps": plan["steps"],
    }


@router.get("/animations/preview")
async def preview_animation(
    title: str = Query(default="", description="Headline of the animation"),
    subtitle: str = Query(default="", description="Secondary line"),
    steps: List[str] = Query(
        default=[], description="Ordered step, repeated once per row"
    ),
    fmt: str = Query(default="16:9", alias="format", description="16:9 or 9:16"),
    bg: str = Query(default="", description="Background colour (#rrggbb)"),
    fg: str = Query(default="", description="Text colour (#rrggbb)"),
    accent: str = Query(default="", description="Accent colour (#rrggbb)"),
    step_frames: int = Query(default=0, description="Frames per step (2-40)"),
    frame_ms: int = Query(default=0, description="Milliseconds per frame (40-500)"),
    session: CODXJuniorSession = Depends(get_current_session),
) -> Response:
    """Render the animation inline as ``image/gif``.

    Nothing is written to the store: the response is meant for an ``<img>``
    (``<img src="/api/media/animations/preview?title=...&steps=a&steps=b">``),
    so a human can see the animation without creating an asset.
    """
    theme = {
        key: value
        for key, value in (("bg", bg), ("fg", fg), ("accent", accent))
        if value
    }
    request: Dict[str, Any] = {
        "title": title,
        "subtitle": subtitle,
        "steps": steps,
        "format": fmt,
        "theme": theme,
    }
    if step_frames:
        request["step_frames"] = step_frames
    if frame_ms:
        request["frame_ms"] = frame_ms

    try:
        content = render_animation_gif(request)
    except RuntimeError as ex:
        raise HTTPException(status_code=503, detail=str(ex))

    return Response(
        content=content,
        media_type=GIF_MIME,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@router.post("/pages")
async def create_page(
    payload: Dict[str, Any] = Body(...),
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Render (or reuse) a rich html report page and return its stored asset.

    The body is the page script: ``title``, ``subtitle``, ``kicker``, ``meta``
    pairs and ``sections`` (``text``/``kpis``/``steps``/``bars``/``table``/
    ``callout``). The ``{title, subtitle, steps[]}`` shorthand of the GIF
    channel is accepted too and expands into a single steps section, so the same
    script yields both channels. Rendering is offline, free and deterministic:
    an identical request returns the cached asset id.
    """
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400, detail="A page payload must be a json object"
        )

    store = _store(session)
    provider = LocalPageProvider()
    try:
        asset = provider.render(payload, store)
    except Exception as ex:  # noqa: BLE001 - a render failure is a client error
        logger.exception("Error rendering page: %s", ex)
        raise HTTPException(status_code=400, detail=f"Page render failed: {ex}")

    poster = provider.render_poster(payload, store)
    params = normalize_page_request(payload)
    return {
        "asset": asset.model_dump(mode="json"),
        "url": f"/api/media/pages/{asset.asset_id}",
        "script_url": f"/api/media/pages/{asset.asset_id}/script",
        "poster_url": (
            f"/api/media/assets/{poster.asset_id}" if poster is not None else None
        ),
        "poster": poster.model_dump(mode="json") if poster is not None else None,
        "bytes": asset.bytes,
        "sha256": asset.sha256,
        "doors": describe_channels(asset, poster=poster),
        **page_stats(params),
    }


def _page_content(store: MediaStore, asset_id: str) -> bytes:
    """Bytes of a stored page asset; 404 when it is not a page."""
    path = asset_file(store, asset_id)
    content = Path(path).read_bytes()
    if not content.lstrip()[:15].lower().startswith(b"<!doctype html"):
        raise HTTPException(status_code=404, detail="The asset is not a page")
    return content


@router.get("/pages/{asset_id}")
async def get_page(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Response:
    """Serve a stored page as a sandboxed document (the 'live' door)."""
    content = _page_content(_store(session), asset_id)
    return Response(content=content, media_type=PAGE_MIME, headers=PAGE_HEADERS)


# ─────────────────────────────────────────────────────────────────────────────
# Channels: the doors a stored projection is delivered through
#
# The profile is resolved from the asset, never from the caller: a surface asks
# for a door by name (chat, poster, print, sealed, data, file) and gets the
# bytes, the framing and the headers it can actually render. See
# :mod:`codx.junior.media.channels`.
# ─────────────────────────────────────────────────────────────────────────────

#: Content addressed assets never change: a re-render is the same id.
IMMUTABLE = "private, max-age=31536000, immutable"


@router.get("/channels")
async def list_channels(
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Catalogue of the doors a projection can be delivered through."""
    return {
        "doors": [{"door": door, "purpose": DOOR_PURPOSES[door]} for door in DOORS]
    }


def _page_probe(asset_id: str) -> Dict[str, Any]:
    """Minimal asset description used to resolve a door of a stored page."""
    return {"asset_id": asset_id, "kind": "page", "mime": PAGE_MIME}


def _page_poster_bytes(store: MediaStore, asset_id: str) -> bytes:
    """Poster of a stored page, rendered from its embedded script.

    Deterministic (the script is the only input), so no side index is needed:
    any holder of the asset id asks for the still frame and gets the same frame
    the page declares for print.
    """
    try:
        script = extract_page_script(_page_content(store, asset_id))
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    try:
        return render_page_poster_png(script)
    except RuntimeError as ex:
        raise HTTPException(status_code=503, detail=str(ex))


@router.get("/pages/{asset_id}/poster")
async def get_page_poster(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Response:
    """The declared still frame of a page (the 'poster' door)."""
    content = _page_poster_bytes(_store(session), asset_id)
    profile = resolve_channel(_page_probe(asset_id), "poster")
    headers = {
        **profile.headers,
        "Cache-Control": IMMUTABLE,
        "X-CXJ-Door": "poster",
    }
    return Response(content=content, media_type=POSTER_MIME, headers=headers)


@router.get("/pages/{asset_id}/chat")
async def get_page_chat(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Response:
    """The chat form of a page: the poster plus a link to the live document."""
    content = _page_poster_bytes(_store(session), asset_id)
    profile = resolve_channel(_page_probe(asset_id), "chat")
    headers = {
        **profile.headers,
        "Cache-Control": IMMUTABLE,
        "X-CXJ-Door": "chat",
        "Link": f'</api/media/pages/{asset_id}>; rel="alternate"; '
        'title="live report"',
    }
    return Response(content=content, media_type=POSTER_MIME, headers=headers)


@router.get("/pages/{asset_id}/print")
async def get_page_print(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Response:
    """The document opened for paper/PDF (the 'print' door).

    Same bytes as the live door: the print profile lives in the document, so the
    page stops its own motion and restates the end state when printed.
    """
    content = _page_content(_store(session), asset_id)
    profile = resolve_channel(_page_probe(asset_id), "print")
    headers = {**profile.headers, "X-CXJ-Door": "print"}
    return Response(content=content, media_type=PAGE_MIME, headers=headers)


@router.get("/pages/{asset_id}/sealed")
async def get_page_sealed(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Response:
    """The self-contained download of a page (the 'sealed' door).

    The document embeds its script and requests nothing, so the file opens
    offline: this is the door for the attendee who leaves the building.
    """
    content = _page_content(_store(session), asset_id)
    profile = resolve_channel(_page_probe(asset_id), "sealed")
    headers = {
        **profile.headers,
        "X-CXJ-Door": "sealed",
        "Content-Disposition": profile.disposition,
    }
    return Response(content=content, media_type=PAGE_MIME, headers=headers)


@router.get("/pages/{asset_id}/data")
async def get_page_data(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """The script as JSON (the 'data' door; `/script` stays as an alias)."""
    content = _page_content(_store(session), asset_id)
    try:
        return extract_page_script(content)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))


@router.get("/pages/{asset_id}/script")
async def get_page_script(
    asset_id: str,
    session: CODXJuniorSession = Depends(get_current_session),
) -> Dict[str, Any]:
    """Return the script embedded in a page (the 'data' door).

    The page is a projection of a text script, so the projection is reversible:
    a consumer that cannot render html still gets the numbers and the structure.
    """
    content = _page_content(_store(session), asset_id)
    try:
        return extract_page_script(content)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))