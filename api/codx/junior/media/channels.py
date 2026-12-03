"""Communication channels: one projection, several doors.

A projection is stored **once** and then delivered through *doors*. A door is a
delivery profile, not a file format: the caller asks for ``chat``, ``poster``,
``print``, ``sealed``, ``data`` or ``file`` and this module decides which bytes,
which framing and which headers answer that request.

Why a registry instead of a query parameter chosen by the author: the artifact is
authored once and never re-authored per surface. A report read in a chat bubble,
printed on paper, projected in a meeting room, downloaded for an offline
attendee, and consumed by an agent that cannot render html are the *same* asset
behind five doors. Letting the author pick the profile means the same script can
look right in one place and broken in another; resolving the profile from the
asset means every surface gets the profile it can actually render.

The doors, and what each one is for:

===========  ===================================================================
``chat``     a bubble: the poster still + a link to the live document (a chat
             iframe is a bad citizen: no scoping, focus traps, no scroll sync)
``poster``   the still frame (``card.png``): kanban cards, PR comments, mail
``print``    the document opened for paper/PDF: print profile, no motion
``sealed``   the same document as a self-contained download (offline attendees)
``data``     the embedded script as JSON: machines, tests, the textual answer
``file``     the raw stored bytes, whatever they are
===========  ===================================================================

The rule this module encodes: **the door picks the profile, never the author.**
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

#: Doors in display order (chat first: it is where every projection is born).
DOORS = ("chat", "poster", "print", "sealed", "data", "file")

#: One line per door: what the surface that asks for it actually needs.
DOOR_PURPOSES = {
    "chat": "poster still plus a link to the live document",
    "poster": "the declared still frame (kanban cards, PR comments, mail)",
    "print": "the document for paper/PDF, motion stopped, end state restated",
    "sealed": "a self-contained download for an offline attendee",
    "data": "the embedded script as JSON, for machines and tests",
    "file": "the raw stored bytes, no profile applied",
}
#: Mime of a stored page (the renderer writes utf-8 html).
PAGE_MIME = "text/html; charset=utf-8"
#: Mime the poster is rendered with.
POSTER_MIME = "image/png"
#: A page is a document, so it is served from an opaque origin: ``sandbox``
#: drops cookies and storage and the policy forbids every network fetch, so an
#: asset can never call home (no exfiltration through a rendered report).
PAGE_CSP = (
    "sandbox allow-scripts allow-popups; default-src 'none'; "
    "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "img-src data:; font-src data:; base-uri 'none'; form-action 'none'"
)

#: Headers every served asset carries, whatever the door.
BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def page_headers() -> Dict[str, str]:
    """Headers of a served page: base headers plus the sandboxing policy.

    Content addressed assets never change, so the document is immutable: a
    re-render of the same script yields the same id, not a new URL.
    """
    return {
        **BASE_HEADERS,
        "Content-Security-Policy": PAGE_CSP,
        "Cache-Control": "private, max-age=31536000, immutable",
    }


def _field(asset: Any, name: str, default: Any = "") -> Any:
    """Read a field from a ``MediaAsset`` or from its json dump."""
    if isinstance(asset, dict):
        return asset.get(name, default)
    return getattr(asset, name, default)


def asset_kind(asset: Any) -> str:
    """Classify an asset into one of the kinds the doors reason about."""
    mime = str(_field(asset, "mime") or "").split(";")[0].strip().lower()
    kind = str(_field(asset, "kind") or "").strip().lower()
    if mime == "text/html" or kind == "page":
        return "page"
    if mime == "image/gif":
        return "gif"
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("video/"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    if "json" in mime or kind in {"board", "data"}:
        return "data"
    return "file"


def slug(value: Any, limit: int = 48) -> str:
    """A filename safe form of ``value`` (never empty, never a path)."""
    text = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "")).strip("-._")
    text = re.sub(r"-{2,}", "-", text)[:limit].strip("-._")
    return text or "report"


def door_url(asset_id: str, door: str) -> str:
    """Route that serves ``asset_id`` through ``door``."""
    if door == "file":
        return f"/api/media/assets/{asset_id}"
    return f"/api/media/pages/{asset_id}/{door}"


def sealed_filename(asset: Any) -> str:
    """Download filename of the sealed door (always html for a page).

    The asset id is a content hash, so it must survive verbatim: ``slug`` would
    lowercase it, collapse separators and truncate it, and then two different
    ids can collide in a download folder. Only characters that are unsafe in a
    filename are dropped.
    """
    kind = asset_kind(asset)
    safe = re.sub(r"[^A-Za-z0-9._-]", "", str(_field(asset, "asset_id", "")))[:96]
    # no hidden file and no ".." prefix: a hostile id loses its traversal
    safe = safe.strip(".")
    base = f"cxj-{safe or 'report'}"
    return f"{base}.json" if kind == "data" else f"{base}.html"

@dataclass(frozen=True)
class ChannelProfile:
    """How one asset is delivered through one door."""

    door: str
    kind: str
    mime: str
    framing: str
    disposition: str
    asset_id: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    fallback: Optional[str] = None
    note: str = ""

    @property
    def inline(self) -> bool:
        """True when the bytes are rendered in place (not a download)."""
        return self.disposition == "inline"

    @property
    def url(self) -> str:
        return door_url(self.asset_id, self.door) if self.asset_id else ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "door": self.door,
            "kind": self.kind,
            "mime": self.mime,
            "framing": self.framing,
            "disposition": self.disposition,
            "asset_id": self.asset_id,
            "url": self.url,
            "inline": self.inline,
            "headers": dict(self.headers),
            "fallback": self.fallback,
            "note": self.note,
        }


def _profile(
    door: str,
    asset: Any,
    *,
    kind: str,
    mime: str,
    framing: str,
    disposition: str = "inline",
    headers: Optional[Dict[str, str]] = None,
    fallback: Optional[str] = None,
    note: str = "",
    url_asset: Any = None,
) -> ChannelProfile:
    """Build the profile of one door.

    ``url_asset`` is the asset the route is addressed by when it differs from the
    asset the door *describes*: the ``chat`` and ``poster`` doors describe the
    still frame, but they are served from the page (the poster is rendered from
    the page's embedded script), so addressing the poster id would 404.
    """
    served = url_asset if url_asset is not None else asset
    return ChannelProfile(
        door=door,
        kind=kind,
        mime=mime,
        framing=framing,
        disposition=disposition,
        asset_id=str(_field(served, "asset_id", "") or ""),
        headers=dict(headers if headers is not None else BASE_HEADERS),
        fallback=fallback,
        note=note,
    )


def resolve_channel(
    asset: Any, door: str, *, poster: Any = None
) -> ChannelProfile:
    """Resolve the delivery profile of ``asset`` through ``door``.

    ``poster`` is the still frame of the same script when the caller has one; a
    page without a poster still resolves, it just points at the door that can
    produce it (``render_page_poster_png``).
    """
    wanted = str(door or "").strip().lower()
    if wanted not in DOORS:
        raise ValueError(
            f"Unknown channel door {door!r}; valid doors: {', '.join(DOORS)}"
        )

    kind = asset_kind(asset)
    page = kind == "page"

    if wanted == "chat":
        if poster is not None:
            return _profile(
                "chat",
                poster,
                kind="image",
                mime=POSTER_MIME,
                framing="img",
                url_asset=asset,
                note="a bubble shows the poster; the card links to the live door",
            )
        if page:
            return _profile(
                "chat",
                asset,
                kind=kind,
                mime=PAGE_MIME,
                framing="link",
                fallback="poster",
                note="no poster yet: render one from the embedded script",
            )
        return _profile(
            "chat",
            asset,
            kind=kind,
            mime=str(_field(asset, "mime", "")),
            framing="img" if kind in {"image", "gif"} else "link",
            note="the still is the chat form of this asset",
        )

    if wanted == "poster":
        if poster is not None:
            return _profile(
                "poster",
                poster,
                kind="image",
                mime=POSTER_MIME,
                framing="img",
                url_asset=asset,
                note="declared still frame of the script",
            )
        if kind in {"image", "gif"}:
            return _profile(
                "poster",
                asset,
                kind=kind,
                mime=str(_field(asset, "mime", "")),
                framing="img",
                note="the asset is already a still",
            )
        return _profile(
            "poster",
            asset,
            kind="image",
            mime=POSTER_MIME,
            framing="img",
            fallback="data",
            note="render it from the script: render_page_poster_png",
        )

    if wanted == "print":
        if page:
            return _profile(
                "print",
                asset,
                kind=kind,
                mime=PAGE_MIME,
                framing="iframe",
                headers=page_headers(),
                note="print profile stops the motion and restates the end state",
            )
        return _profile(
            "print",
            asset,
            kind=kind,
            mime=str(_field(asset, "mime", "")),
            framing="img" if kind in {"image", "gif"} else "link",
            fallback="chat",
            note="only a page carries a print profile",
        )

    if wanted == "sealed":
        if page:
            return _profile(
                "sealed",
                asset,
                kind=kind,
                mime=PAGE_MIME,
                framing="download",
                disposition=f"attachment; filename=\"{sealed_filename(asset)}\"",
                headers=page_headers(),
                note="self contained: opens offline, needs no network",
            )
        return _profile(
            "sealed",
            asset,
            kind=kind,
            mime=str(_field(asset, "mime", "")),
            framing="download",
            disposition=f"attachment; filename=\"{sealed_filename(asset)}\"",
            fallback="file",
            note="a download of the stored bytes",
        )

    if wanted == "data":
        if page or kind == "data":
            return _profile(
                "data",
                asset,
                kind=kind,
                mime="application/json",
                framing="json",
                note="the script, reversible with extract_page_script",
            )
        return _profile(
            "data",
            asset,
            kind=kind,
            mime=str(_field(asset, "mime", "")),
            framing="download",
            disposition=f"attachment; filename=\"{sealed_filename(asset)}\"",
            fallback="file",
            note="no embedded script: the bytes are the data",
        )

    # door == "file": the raw stored bytes.
    return _profile(
        "file",
        asset,
        kind=kind,
        mime=str(_field(asset, "mime", "")),
        framing="raw" if kind not in {"image", "gif", "video", "audio"} else "img",
        disposition=(
            "inline" if kind in {"image", "gif", "video", "audio"} else "attachment"
        ),
        note="the stored bytes, no profile applied",
    )


def describe_channels(asset: Any, *, poster: Any = None) -> Dict[str, Dict[str, Any]]:
    """Every door of ``asset`` as a json friendly map, in ``DOORS`` order.

    This is what a producer returns when it publishes a projection: the caller
    picks a door by name and never has to know which route or which format the
    surface it targets happens to need.
    """
    doors: Dict[str, Dict[str, Any]] = {}
    for door in DOORS:
        doors[door] = resolve_channel(asset, door, poster=poster).as_dict()
    return doors


def available_doors(asset: Any, *, poster: Any = None) -> List[str]:
    """Doors that answer with something of their own (no fallback needed)."""
    return [
        door
        for door in DOORS
        if resolve_channel(asset, door, poster=poster).fallback is None
    ]
