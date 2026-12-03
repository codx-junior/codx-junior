"""
Page tools for chat interactions.

This module provides tools for rich html reports:
- generate_page: render a self-contained ``page.v1`` report from a json script,
  store it as a content addressed media asset and return its *doors* (chat,
  poster, print, sealed, data, file) so every surface gets the profile it can
  actually render.

The text always ships with the projection: the tool answers with the script
rendered as markdown *and* the links, because the page is a projection of the
script and never a replacement for it.

Made with ❤️ by codx-junior
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from codx.junior.media.channels import DOORS, describe_channels
from codx.junior.media.providers.html_page import (
    LocalPageProvider,
    normalize_page_request,
    page_stats,
)
from codx.junior.media.store import MediaStore
from codx.junior.settings import CODXJuniorSettings

# Configure logging
logger = logging.getLogger(__name__)


def project_store(settings: CODXJuniorSettings) -> MediaStore:
    """Media store of the project owning ``settings`` (``<project>/.codx/media``)."""
    path = getattr(settings, "abs_project_path", None) or getattr(
        settings, "project_path", None
    )
    if not path:
        raise ValueError("The project has no path")
    return MediaStore.for_project(Path(path))


def as_script(script: Any) -> Dict[str, Any]:
    """Accept a ``page.v1`` dict, or the same document as a json string."""
    if isinstance(script, dict):
        payload = dict(script)
    elif isinstance(script, str) and script.strip():
        try:
            payload = json.loads(script)
        except json.JSONDecodeError as ex:
            raise ValueError(f"script is not valid json: {ex}") from ex
    else:
        raise ValueError("script must be a page.v1 json object")

    if not isinstance(payload, dict):
        raise ValueError("script must be a page.v1 json object")
    if not payload.get("sections") and not payload.get("steps"):
        raise ValueError("script needs at least one section (or a step list)")
    return payload


def publish_page(script: Any, store: MediaStore) -> Dict[str, Any]:
    """Render (or reuse) a page and describe its doors. No http, no session."""
    payload = as_script(script)
    provider = LocalPageProvider()
    asset = provider.render(payload, store)
    poster = provider.render_poster(payload, store)
    params = normalize_page_request(payload)
    return {
        "asset": asset.model_dump(mode="json"),
        "asset_id": asset.asset_id,
        "sha256": asset.sha256,
        "poster_id": getattr(poster, "asset_id", None),
        "poster": (
            poster.model_dump(mode="json") if poster is not None else None
        ),
        "doors": describe_channels(asset, poster=poster),
        "script": params,
        "stats": page_stats(params),
    }


def _kv_table(rows) -> str:
    """Label/value rows as a markdown list (kpis and bars share the shape)."""
    lines = []
    for row in rows or []:
        if isinstance(row, dict):
            label = row.get("label", "")
            value = row.get("value", "")
            unit = row.get("unit") or ""
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            label, value, unit = row[0], row[1], ""
        else:
            continue
        lines.append(f"- **{label}:** {value}{unit}")
    return "\n".join(lines)


def script_as_text(script: Any) -> str:
    """The script rendered as markdown.

    Every projection carries its text: this is what a reviewer reads, what a
    text only consumer quotes and what survives if the page cannot be opened.
    """
    params = normalize_page_request(as_script(script))
    out = []
    title = params.get("title") or ""
    subtitle = params.get("subtitle") or ""
    kicker = params.get("kicker") or ""
    if kicker:
        out.append(f"*{kicker}*")
    if title:
        out.append(f"## {title}")
    if subtitle:
        out.append(subtitle)

    for section in params.get("sections") or []:
        kind = section.get("kind")
        heading = section.get("title") or ""
        if heading:
            out.append(f"### {heading}")
        if kind == "text":
            body = section.get("text") or section.get("body") or ""
            if body:
                out.append(str(body))
        elif kind in ("kpis", "bars"):
            block = _kv_table(section.get("items"))
            if block:
                out.append(block)
        elif kind == "steps":
            lines = []
            for index, item in enumerate(section.get("items") or [], start=1):
                label = item.get("label") if isinstance(item, dict) else item
                lines.append(f"{index}. {label}")
            if lines:
                out.append("\n".join(lines))
        elif kind == "table":
            rows = section.get("rows") or []
            columns = section.get("columns") or []
            if columns:
                out.append("| " + " | ".join(str(c) for c in columns) + " |")
                out.append("|" + "|".join("---" for _ in columns) + "|")
                for row in rows:
                    cells = row if isinstance(row, (list, tuple)) else [row]
                    out.append("| " + " | ".join(str(c) for c in cells) + " |")
        elif kind == "callout":
            body = section.get("text") or section.get("body") or ""
            if body:
                out.append(f"> {body}")

    meta = params.get("meta") or []
    if meta:
        block = _kv_table(meta)
        if block:
            out.append(block)
    return "\n\n".join(part for part in out if part).strip()


def format_page_answer(script: Any, result: Dict[str, Any]) -> str:
    """The chat answer: the text first, then one line per delivery door."""
    doors = result.get("doors") or {}
    title = (result.get("script") or {}).get("title") or "Report"
    stats = result.get("stats") or {}

    lines = [
        f"Report page ready: **{title}**",
        "",
        script_as_text(script),
        "",
        f"![{title}](/api/media/pages/{result['asset_id']}/chat)",
        "",
        f"HTML report: /api/media/pages/{result['asset_id']}",
        "",
        "Give the user the HTML report link above. Do not hand back a PDF or "
        "the `print` door for a report unless the user explicitly asks for a "
        "file to print or download.",
        "",
        "Every report ships a dark AND a light palette: the toggle in the header "
        "switches it, the reader's choice is remembered, the system setting "
        "decides the first paint and print is always light.",
        "",
        "Doors (the profile is resolved from the asset, pick the one your "
        "surface can render):",
    ]
    purpose = {
        "chat": "this answer: poster still + link to the live document",
        "poster": "kanban cards, PR comments, mail",
        "print": "paper / PDF, motion stopped and end state restated "
        "(only when a file is explicitly requested)",
        "sealed": "offline download for an attendee who leaves the room",
        "data": "the script as json, for agents and tests",
        "file": "the raw stored bytes",
    }
    for door in DOORS:
        profile = doors.get(door)
        if not profile:
            continue
        lines.append(f"- **{door}** ({purpose.get(door, '')}): {profile['url']}")

    lines.append("")
    lines.append(
        f"`{result['asset_id'][:12]}...` "
        f"{result.get('asset', {}).get('bytes', 0)} bytes, "
        f"{stats.get('sections', 0)} sections, {stats.get('items', 0)} items, "
        f"{stats.get('rows', 0)} rows - deterministic: the same script returns "
        "this same id."
    )
    return "\n".join(lines)


async def generate_page(script: Any, **kwargs) -> str:
    """
    Render a rich html report page from a json script and return its links.

    The script is the ``page.v1`` document: a title, an optional subtitle/kicker,
    optional ``meta`` pairs and a bounded list of ``sections`` of kind
    ``text``/``kpis``/``steps``/``bars``/``table``/``callout``. The
    ``{title, subtitle, steps[]}`` shorthand of the animation channel is
    accepted too and expands into a single steps section, so one script yields a
    gif and a page.

    The page is self-contained (inline css/js, no network request), animated with
    css only and print stable: printing it gives the finished state, not the
    animation mid flight. The answer always includes the script as text, so a
    consumer that cannot render html still gets the content.

    Args:
        script: The page.v1 script, as a json object or a json string.
        **kwargs: Additional arguments including:
            - settings (CODXJuniorSettings): Project settings (required)

    Returns:
        str: The text of the report plus one url per delivery door.

    Raises:
        ValueError: If the script is missing, malformed or empty
        Exception: If project settings are not provided

    Example:
        >>> await generate_page({"title": "Last week", "steps": ["a", "b"]},
        ...                     settings=settings)
        # Returns: "Report page ready: **Last week** ... - **print** (...): /api/media/pages/ab12/print"
    """
    settings: CODXJuniorSettings = kwargs.get("settings", None)
    if not settings:
        raise Exception("Invalid project settings")

    try:
        payload = as_script(script)
        store = project_store(settings)
        result = publish_page(payload, store)
        logger.info(
            "Page generated: id=%s bytes=%s", result["asset_id"], result["asset"]["bytes"]
        )
        return format_page_answer(payload, result)
    except ValueError as ex:
        logger.warning("Page generation validation error: %s", ex)
        raise ValueError(f"Page generation failed: {ex}")
    except Exception as ex:  # noqa: BLE001 - the tool must answer, never crash
        logger.exception("Unexpected error in page generation: %s", ex)
        raise Exception(f"Page generation failed: {ex}")


# Made with ❤️ by codx-junior
