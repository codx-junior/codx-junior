"""Rich page provider: a self-contained HTML report rendered from a text script.

Why a page and not a GIF or a video: a GIF restarts every time it is looked at,
cannot be printed, cannot be searched and cannot show more than a handful of
steps. A page fixes all of that at once — CSS separates *entrance* (play once)
from *ambient* (loop forever), it prints, it is 100x smaller than the equivalent
GIF, and every widget a report needs already exists in the browser.

The page is a **projection of a script**, never hand written: the same JSON that
feeds the GIF provider (``{title, subtitle, steps[]}``) is the degenerate case of
the page script (``{title, meta[], sections[]}``), so nothing already produced
breaks and the text always ships with the media (embedded in the page, recoverable
with :func:`extract_page_script`).

Two properties make the artifact safe to cache and safe to print:

* **deterministic** — no clock, no randomness, no network. The same script always
  renders the same bytes, so ``MediaStore.put_asset`` content addressing works
  (a repeated request returns the same asset id).
* **print deterministic** — every final geometry is baked into the markup (bars
  carry their width in an inline ``--v`` custom property, the entrance animation
  only exists under ``html[data-cxj-animate="1"]``). Printing therefore never
  catches an element mid-flight: Chromium prints the *current* animation state,
  so the print profile stops the motion **and restates the end state** (disabling
  a ``forwards`` animation alone would delete it and the bars would vanish).
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from codx.junior.media.model import MediaAsset, ProviderInfo
from codx.junior.media.providers.image_local import (
    DEFAULT_FORMAT,
    PNG_MIME,
    _load_font,
    _pillow,
    _rgb,
    _text_width,
    _wrap_text,
    normalize_cover_request,
)

logger = logging.getLogger(__name__)

LOCAL_PAGE_PROVIDER = "local-page"
PAGE_MODEL = "cxj-page-v1"

PAGE_SCHEMA = "page.v1"
PAGE_MIME = "text/html; charset=utf-8"
PAGE_EXT = ".html"
HTML_MAGIC = b"<!doctype html>"

#: Sidecar file (next to the assets) that maps a cache key to a stored asset
CACHE_SIDECAR_SUFFIX = ".page.json"
#: Bumped whenever the rendering changes so old entries stop matching
CACHE_KEY_VERSION = 2

#: Bounds: a page is a report, not a document dump
MAX_SECTIONS = 12
MAX_ITEMS = 12
MAX_ROWS = 40
MAX_COLUMNS = 8
MAX_SECTION_CHARS = 1600
MAX_ITEM_CHARS = 180

#: Section kinds the renderer knows how to draw
SECTION_KINDS = ("text", "kpis", "steps", "bars", "table", "callout")

#: Poster (``card.png``) sizes: the chat/card door of the same script
POSTER_SIZES: Dict[str, tuple] = {"16:9": (1200, 675), "9:16": (675, 1200)}


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------


def _esc(value: Any) -> str:
    """Escape ``value`` for html text and attribute contexts."""
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _squash(value: Any, limit: int = MAX_ITEM_CHARS) -> str:
    """Single line text, whitespace collapsed and hard capped."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def _block(value: Any, limit: int = MAX_SECTION_CHARS) -> str:
    """Multi line text: keeps paragraph breaks, drops runs of blank lines."""
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def _number(value: Any) -> float:
    """Best effort number from "191", "91.4%", "1,204" or 191."""
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"[^0-9eE+\-.]", "", str(value or ""))
    try:
        return float(text)
    except ValueError:
        return 0.0


def _slug(value: Any, index: int) -> str:
    """Stable anchor id derived from a section title."""
    text = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    return (text[:40].strip("-") or "") or f"section-{index + 1}"


# ---------------------------------------------------------------------------
# request normalization
# ---------------------------------------------------------------------------


def _pairs(value: Any) -> List[Dict[str, Any]]:
    """Normalize ``{k: v}`` / ``[[k, v]]`` / ``["k: v"]`` into label/value dicts."""
    items: List[Dict[str, Any]] = []
    if isinstance(value, dict):
        source = list(value.items())
    elif isinstance(value, (list, tuple)):
        source = list(value)
    else:
        source = []

    for entry in source:
        if isinstance(entry, dict):
            label = entry.get("label") or entry.get("name") or entry.get("key") or ""
            items.append(
                {
                    "label": _squash(label),
                    "value": entry.get("value", entry.get("count", 0)),
                    "unit": _squash(entry.get("unit"), 24),
                }
            )
            continue
        if isinstance(entry, (list, tuple)) and entry:
            items.append(
                {
                    "label": _squash(entry[0]),
                    "value": entry[1] if len(entry) > 1 else 0,
                    "unit": _squash(entry[2], 24) if len(entry) > 2 else "",
                }
            )
            continue
        text = _squash(entry)
        if not text:
            continue
        if ":" in text:
            label, _, rest = text.partition(":")
            items.append({"label": _squash(label), "value": rest.strip(), "unit": ""})
        else:
            items.append({"label": text, "value": "", "unit": ""})
    return items


def _step_list(value: Any) -> List[str]:
    """Ordered step texts from a list, a json array or one text blob."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        decoded = None
        if text.startswith("["):
            try:
                decoded = json.loads(text)
            except Exception:  # noqa: BLE001 - plain text, not json
                decoded = None
        value = decoded if isinstance(decoded, list) else re.split(r"[\n;|]+", text)
    if not isinstance(value, (list, tuple)):
        value = [value]

    steps: List[str] = []
    for entry in value:
        if isinstance(entry, dict):
            entry = entry.get("label") or entry.get("text") or entry.get("title") or ""
        text = _squash(entry)
        if not text:
            continue
        steps.append(text)
        if len(steps) >= MAX_ITEMS:
            break
    return steps


def normalize_sections(value: Any) -> List[Dict[str, Any]]:
    """Canonical section list, bounded and kind ordered.

    Accepts the generic form (``[{"kind": "kpis", ...}]``), a list of strings
    (rendered as steps) and the ``{title, subtitle, steps[]}`` shorthand used by
    the GIF provider, which expands into a single steps section.
    """
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        decoded = None
        if text.startswith("["):
            try:
                decoded = json.loads(text)
            except Exception:  # noqa: BLE001 - plain text, not json
                decoded = None
        value = decoded if isinstance(decoded, list) else [text]
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []

    sections: List[Dict[str, Any]] = []
    for index, entry in enumerate(list(value)):
        if len(sections) >= MAX_SECTIONS:
            break
        if isinstance(entry, str):
            entry = {"kind": "text", "body": entry}
        if not isinstance(entry, dict):
            continue

        kind = str(entry.get("kind") or entry.get("type") or "text").strip().lower()
        if kind not in SECTION_KINDS:
            kind = "text"
        title = _squash(entry.get("title") or entry.get("heading"), MAX_ITEM_CHARS)
        section: Dict[str, Any] = {
            "kind": kind,
            "id": _slug(entry.get("id") or title, index),
            "title": title,
            "body": _block(entry.get("body") or entry.get("text") or ""),
            "items": [],
            "columns": [],
            "rows": [],
        }

        if kind in ("kpis", "bars"):
            section["items"] = _pairs(entry.get("items") or entry.get("data"))[
                :MAX_ITEMS
            ]
        elif kind == "steps":
            section["items"] = [
                _squash(item.get("label") if isinstance(item, dict) else item)
                for item in (entry.get("items") or entry.get("steps") or [])
            ][:MAX_ITEMS]
            section["items"] = [item for item in section["items"] if item]
        elif kind == "table":
            columns = entry.get("columns") or []
            section["columns"] = [_squash(column, 60) for column in columns][
                :MAX_COLUMNS
            ]
            rows = entry.get("rows") or []
            section["rows"] = [
                [_squash(cell, 80) for cell in row][: max(1, len(section["columns"]))]
                for row in rows[:MAX_ROWS]
                if isinstance(row, (list, tuple))
            ]
        sections.append(section)

    return sections


def normalize_page_request(request: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Canonical form of a page request.

    Reuses the cover normalization (title, subtitle, theme, format) and adds the
    page specific parts: kicker, meta pairs and the bounded section list. The
    ``steps`` shorthand of the GIF provider is folded into sections, so an
    animation script and a page script are the same object at different sizes.
    """
    request = request if isinstance(request, dict) else {}
    base = normalize_cover_request(request)

    sections = normalize_sections(request.get("sections"))
    if not sections:
        steps = _step_list(request.get("steps"))
        if steps:
            sections = [
                {
                    "kind": "steps",
                    "id": "steps",
                    "title": _squash(request.get("steps_title"), MAX_ITEM_CHARS)
                    or "Steps",
                    "body": "",
                    "items": steps[:MAX_ITEMS],
                    "columns": [],
                    "rows": [],
                }
            ]
        else:
            sections = [
                {
                    "kind": "text",
                    "id": "summary",
                    "title": "Summary",
                    "body": _block(request.get("body") or base["subtitle"]),
                    "items": [],
                    "columns": [],
                    "rows": [],
                }
            ]

    return {
        **base,
        "schema": PAGE_SCHEMA,
        "kicker": _squash(request.get("kicker") or request.get("eyebrow"), 60),
        "meta": _pairs(request.get("meta"))[:MAX_ITEMS],
        "footer": _squash(request.get("footer"), 200),
        "sections": sections,
    }


def page_cache_key(
    request: Optional[Dict[str, Any]] = None,
    provider: str = LOCAL_PAGE_PROVIDER,
    model: str = PAGE_MODEL,
) -> str:
    """Content addressed cache key of a page request."""
    payload = {
        "version": CACHE_KEY_VERSION,
        "provider": provider or "",
        "model": model or "",
        "params": normalize_page_request(request),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def page_stats(params: Dict[str, Any]) -> Dict[str, Any]:
    """Counters of a normalized request, so callers can report without rendering."""
    sections = params.get("sections") or []
    return {
        "sections": len(sections),
        "items": sum(len(section.get("items") or []) for section in sections),
        "rows": sum(len(section.get("rows") or []) for section in sections),
        "kinds": [section.get("kind") for section in sections],
    }


# ---------------------------------------------------------------------------
# cache sidecars (stored inside the MediaStore assets folder)
# ---------------------------------------------------------------------------


def page_cache_path(store: Any, cache_key: str) -> Path:
    """Path of the cache entry of ``cache_key`` inside ``store``."""
    return Path(store.assets_dir) / cache_key[:2] / f"{cache_key}{CACHE_SIDECAR_SUFFIX}"


def load_cached_page(store: Any, cache_key: str) -> Optional[MediaAsset]:
    """Return the stored asset for ``cache_key``; ``None`` when not cached."""
    path = page_cache_path(store, cache_key)
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception:  # noqa: BLE001 - a broken entry is a cache miss
        logger.warning("ignoring unreadable page cache entry %s", path, exc_info=True)
        return None

    try:
        asset = MediaAsset.model_validate(payload)
    except Exception:  # noqa: BLE001
        logger.warning("ignoring invalid page cache entry %s", path, exc_info=True)
        return None

    if not asset.path or not (Path(store.root) / asset.path).exists():
        return None
    return asset


def save_cached_page(store: Any, cache_key: str, asset: MediaAsset) -> None:
    """Persist the ``cache_key -> asset`` mapping (best effort)."""
    path = page_cache_path(store, cache_key)
    try:
        data = json.dumps(asset.model_dump(mode="json"), indent=2, sort_keys=True)
        store.write_atomic(path, data.encode("utf-8") + b"\n")
    except Exception:  # noqa: BLE001 - caching must never fail a render
        logger.warning("could not persist page cache entry %s", cache_key, exc_info=True)


# ---------------------------------------------------------------------------
# rendering: the shell
# ---------------------------------------------------------------------------

#: Final geometry lives in the markup; the CSS below only *adds* motion when the
#: root carries ``data-cxj-animate="1"``, and the print profile both stops it and
#: restates the end state.
PAGE_CSS = """
:root{--bg:#0f1220;--card:#161a2c;--fg:#f5f7ff;--muted:#9aa4c4;--accent:#4f8cff;
--line:rgba(255,255,255,.10);--meter:rgba(255,255,255,.09);--radius:14px;--max:1040px;
color-scheme:dark}
/* Every report ships BOTH palettes: a reader never has to ask for the one their
   screen needs. Dark is the rendering default, light is either chosen with the
   header toggle or inherited from the operating system, and paper is always
   light (see the print profile below). */
html[data-cxj-theme="light"]{--bg:#ffffff;--card:#f7f8fb;--fg:#111726;--muted:#55607a;
--line:#d8dce8;--accent:#1f5fd0;--meter:rgba(17,23,38,.10);color-scheme:light}
/* no script has run yet: honour the system setting so the first paint is
   already the right palette instead of flashing the wrong one */
@media (prefers-color-scheme:light){
html:not([data-cxj-theme="dark"]){--bg:#ffffff;--card:#f7f8fb;--fg:#111726;
--muted:#55607a;--line:#d8dce8;--accent:#1f5fd0;--meter:rgba(17,23,38,.10);
color-scheme:light}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
a{color:var(--accent)}
.cxj-skip{position:absolute;left:-9999px}
.cxj-skip:focus{left:12px;top:12px;background:var(--accent);color:#06101f;
padding:8px 12px;border-radius:8px;z-index:9}
.cxj-wrap{max-width:var(--max);margin:0 auto;padding:40px 24px 72px}
.cxj-hero{position:relative;border-bottom:1px solid var(--line);padding-bottom:24px;
margin-bottom:8px}
.cxj-kicker{margin:0 0 10px;font-size:12px;letter-spacing:.16em;text-transform:uppercase;
color:var(--accent);font-weight:700}
.cxj-hero h1{margin:0 0 10px;font-size:clamp(26px,4vw,42px);line-height:1.15;letter-spacing:-.02em}
.cxj-sub{margin:0;color:var(--muted);font-size:17px;max-width:70ch}
.cxj-meta{display:flex;flex-wrap:wrap;gap:8px 28px;margin:18px 0 0;padding:0}
.cxj-meta div{display:flex;gap:8px;font-size:13px}
.cxj-meta dt{color:var(--muted);margin:0}
.cxj-meta dd{margin:0;font-weight:600}
/* the theme toggle is inert markup until the script upgrades it, so a client
   without JS (or a crawler, or the print engine) never shows a dead control */
.cxj-theme{position:absolute;top:0;right:0;display:inline-flex;align-items:center;gap:6px;
padding:6px 12px;font:inherit;font-size:12px;font-weight:600;color:var(--fg);
background:var(--card);border:1px solid var(--line);border-radius:999px;cursor:pointer;
line-height:1.4}
.cxj-theme[hidden]{display:none}
.cxj-theme:hover,.cxj-theme:focus-visible{border-color:var(--accent);color:var(--accent)}
.cxj-toc{margin:28px 0 8px;padding:16px 18px;border:1px solid var(--line);
border-radius:var(--radius);background:var(--card)}
.cxj-toc p{margin:0 0 8px;font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.cxj-toc ol{margin:0;padding-left:20px;columns:2;column-gap:32px;font-size:14px}
.cxj-toc li{margin:2px 0;break-inside:avoid}
.cxj-toc a{color:var(--fg);text-decoration:none}
.cxj-toc a:hover{color:var(--accent);text-decoration:underline}
.cxj-sec{margin:40px 0 0;scroll-margin-top:16px}
.cxj-sec h2{display:flex;gap:12px;align-items:baseline;margin:0 0 14px;
font-size:20px;letter-spacing:-.01em}
.cxj-num{font-size:12px;font-weight:700;color:var(--accent);
font-variant-numeric:tabular-nums;letter-spacing:.08em}
.cxj-text p{margin:0 0 12px;max-width:78ch}
.cxj-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
cxj-kpi{display:block;padding:16px 18px;border:1px solid var(--line);
border-radius:var(--radius);background:var(--card)}
.cxj-kpi-v{display:block;font-size:28px;font-weight:700;letter-spacing:-.02em;
font-variant-numeric:tabular-nums;line-height:1.2}
.cxj-kpi-u{font-size:14px;color:var(--muted);font-weight:600;margin-left:4px}
.cxj-kpi-l{display:block;margin-top:6px;font-size:13px;color:var(--muted)}
.cxj-steps{margin:0;padding:0;list-style:none;counter-reset:cxj-step}
.cxj-steps li{counter-increment:cxj-step;position:relative;padding:12px 16px 12px 52px;
border:1px solid var(--line);border-radius:var(--radius);background:var(--card);margin:0 0 8px}
.cxj-steps li::before{content:counter(cxj-step,decimal-leading-zero);position:absolute;
left:16px;top:12px;font-size:12px;font-weight:700;color:var(--accent);letter-spacing:.08em}
.cxj-bars{margin:0;padding:0;list-style:none}
.cxj-bars li{display:grid;grid-template-columns:minmax(90px,180px) 1fr auto;
gap:14px;align-items:center;padding:6px 0;font-size:14px}
.cxj-bar-l{color:var(--muted);overflow-wrap:anywhere}
cxj-meter{display:block;height:10px;border-radius:999px;background:var(--meter);
overflow:hidden}
.cxj-bar-i{display:block;height:100%;width:calc(var(--v,0) * 100%);
background:var(--accent);
background:linear-gradient(90deg,var(--accent),color-mix(in srgb,var(--accent) 55%,#a8ffe0));
border-radius:999px}
.cxj-bar-v{font-variant-numeric:tabular-nums;font-weight:600}
.cxj-tablewrap{overflow:auto;border:1px solid var(--line);border-radius:var(--radius)}
table{border-collapse:collapse;width:100%;font-size:14px;background:var(--card)}
th,td{padding:10px 14px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700}
tbody tr:last-child td{border-bottom:0}
.cxj-callout{margin:0;padding:14px 18px;border-left:3px solid var(--accent);
border-radius:0 var(--radius) var(--radius) 0;background:var(--card);max-width:80ch}
.cxj-foot{margin-top:56px;padding-top:16px;border-top:1px solid var(--line);
color:var(--muted);font-size:12px;display:flex;gap:16px;flex-wrap:wrap;justify-content:space-between}
.cxj-fade{opacity:1;transform:none}
/* entrance only: the markup is already in its final state */
html[data-cxj-animate="1"] .cxj-fade{animation:cxj-in .5s cubic-bezier(.2,.7,.3,1) both}
html[data-cxj-animate="1"] .cxj-bar-i{animation:cxj-grow .7s cubic-bezier(.2,.7,.3,1) both}
@keyframes cxj-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes cxj-grow{from{width:0}to{width:calc(var(--v,0) * 100%)}}
@media (prefers-reduced-motion:reduce){
html[data-cxj-animate="1"] .cxj-fade,html[data-cxj-animate="1"] .cxj-bar-i{animation:none}}
/* print profile: stop the motion AND restate the end state, or the element
   reverts to its animation start (a forwards animation that is disabled loses
   the value it was holding) */
@media print{
/* paper is always the light palette, whatever the reader picked on screen:
   `:root:root` outranks `html[data-cxj-theme=...]`, so the reader's choice can
   never leak into the printed artifact */
:root:root{--bg:#ffffff;--card:#f7f8fb;--fg:#111726;--muted:#55607a;--line:#d8dce8;
--accent:#1f5fd0;--meter:rgba(17,23,38,.10);color-scheme:light}
.cxj-theme{display:none}
html[data-cxj-animate="1"] .cxj-fade,html[data-cxj-animate="1"] .cxj-bar-i{
animation:none!important}
.cxj-fade{opacity:1!important;transform:none!important}
.cxj-bar-i{width:calc(var(--v,0) * 100%)!important}
body{background:#fff}
.cxj-wrap{max-width:none;padding:0}
.cxj-sec{break-inside:auto;page-break-inside:auto}
.cxj-sec h2{break-after:avoid}
.cxj-tablewrap{overflow:visible}
table{break-inside:auto}
thead{display:table-header-group}
tr,li,cxj-kpi{break-inside:avoid}
.cxj-toc{break-inside:avoid}
.cxj-foot{margin-top:24px}
}
"""

PAGE_THEME_TOGGLE = (
    '<button type="button" class="cxj-theme" data-cxj-theme-toggle hidden>'
    '<span data-cxj-theme-label>Dark</span></button>'
)

PAGE_JS = """
(function(){
  var root=document.documentElement;
  var CXJ=(window.CXJ=window.CXJ||{});
  CXJ.version="cxj-page-v1";
  /* ---- theme: every report carries a dark and a light palette ------------ */
  /* The reader's choice is the only thing persisted, never the rendering: the
     bytes stay deterministic, the palette is a client-side decision. */
  var THEME_KEY="cxj.theme";
  var THEME_BUTTONS="[data-cxj-theme-toggle]";
  function storedTheme(){
    try{
      var value=localStorage.getItem(THEME_KEY);
      return value==="light"||value==="dark"?value:null;
    }catch(error){return null;}
  }
  function systemTheme(){
    try{
      return window.matchMedia&&window.matchMedia("(prefers-color-scheme: light)").matches
        ?"light":"dark";
    }catch(error){return "dark";}
  }
  function themeButtons(){return document.querySelectorAll(THEME_BUTTONS);}
  function decorateTheme(button,mode){
    var dark=mode!=="light";
    button.hidden=false;
    button.setAttribute("aria-pressed",dark?"true":"false");
    button.setAttribute("aria-label","Theme: "+(dark?"dark":"light"));
    var label=button.querySelector("[data-cxj-theme-label]");
    if(label){label.textContent=dark?"Dark":"Light";}
  }
  function applyTheme(mode){
    if(mode==="light"||mode==="dark"){root.setAttribute("data-cxj-theme",mode);}
    else{root.removeAttribute("data-cxj-theme");}
    CXJ.themeMode=mode||"auto";
    var buttons=themeButtons();
    for(var i=0;i<buttons.length;i++){decorateTheme(buttons[i],CXJ.themeMode);}
    return CXJ.themeMode;
  }
  CXJ.applyTheme=applyTheme;
  /* the only entry point that writes: an explicit choice outlives the visit,
     while following the system setting never does */
  CXJ.theme=function(mode){
    var next=(mode==="light"||mode==="dark")?mode:
      (root.getAttribute("data-cxj-theme")==="light"?"dark":"light");
    try{localStorage.setItem(THEME_KEY,next);}catch(error){/* private mode */}
    return applyTheme(next);
  };
  (function(){
    applyTheme(storedTheme()||systemTheme());
    var buttons=themeButtons();
    for(var i=0;i<buttons.length;i++){
      buttons[i].addEventListener("click",function(){CXJ.theme();});
    }
    /* keep following the operating system while nobody has chosen */
    if(window.matchMedia){
      var scheme=window.matchMedia("(prefers-color-scheme: light)");
      var onScheme=function(){if(!storedTheme()){applyTheme(systemTheme());}};
      if(scheme.addEventListener){scheme.addEventListener("change",onScheme);}
      else if(scheme.addListener){scheme.addListener(onScheme);}
    }
  })();
  /* ---- the reusable element library -------------------------------------- */
  /* Server renders plain html into these tags, so a client without JS (or a
     crawler, or the print engine) sees the finished element; the definitions
     only upgrade behaviour on top of markup that already stands alone. */
  CXJ.elements={};
  CXJ.define=function(name,behaviour){
    CXJ.elements[name]=behaviour;
    if(!window.customElements||customElements.get(name)){return;}
    customElements.define(name,class extends HTMLElement{
      connectedCallback(){
        if(this.__cxj){return;}
        this.__cxj=true;
        try{behaviour(this);}catch(error){/* a broken upgrade never breaks the page */}
      }
    });
  };
  function reduced(){
    return !!(window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }
  /* The motion flag has to exist *before* the element definitions below:
     customElements.define upgrades the elements already in the markup
     synchronously, and a counter that reads the flag during its upgrade would
     otherwise always see null and finish immediately (no count up, and
     `counters` stays empty so `CXJ.snap()` becomes a no-op). */
  if(!reduced()){root.setAttribute("data-cxj-animate","1");}
  /* ---- counters can be snapped to their final value ---------------------- */
  /* The value is already the final one in the markup; JS only animates towards
     it. Print/PDF, the poster and any screenshot client can therefore ask for
     the end state at any moment: `CXJ.snap()` writes every counter's final value
     at once, and it is bound to `beforeprint` and to the print media query, so a
     render never catches a number in the middle of its count-up (a CSS print
     profile cannot stop JavaScript, which is exactly how the PDF used to show a
     different picture than the screen). */
  var counters=[];
  CXJ.snap=function(){
    var pending=counters.slice();
    counters.length=0;
    for(var i=0;i<pending.length;i++){
      try{pending[i]();}catch(error){/* a broken counter never breaks the page */}
    }
  };
  /* cxj-kpi: counts up only when motion is on, always ends on the markup value. */
  CXJ.define("cxj-kpi",function(el){
    var raw=el.getAttribute("value")||"0";
    var value=Number(raw);
    var out=el.querySelector(".cxj-kpi-v");
    if(!out){return;}
    var decimals=(raw.split(".")[1]||"").replace(/[^0-9]/g,"").length;
    var done=false;
    function finish(){if(done){return;}done=true;out.textContent=raw;}
    if(!isFinite(value)||reduced()||root.getAttribute("data-cxj-animate")!=="1"){
      finish();
      return;
    }
    counters.push(finish);
    var start=performance.now();
    function frame(now){
      if(done){return;}
      var t=Math.min(1,(now-start)/700);
      var eased=1-Math.pow(1-t,3);
      out.textContent=(value*eased).toFixed(decimals);
      if(t<1){requestAnimationFrame(frame);}else{finish();}
    }
    out.textContent=(0).toFixed(decimals);
    requestAnimationFrame(frame);
  });
  /* cxj-meter: the width is baked in the inline --v property; nothing to do,
     the element exists so a theme can restyle every meter in one place. */
  CXJ.define("cxj-meter",function(){});
  /* ---- the settle contract ------------------------------------------------ */
  /* Print, poster and screenshot clients wait for html[data-cxj-settled="1"],
     so a render never catches an element mid-flight. */
  CXJ.settled=new Promise(function(resolve){
    var done=false;
    function finish(){
      if(done){return;}
      done=true;
      CXJ.snap();
      root.setAttribute("data-cxj-settled","1");
      resolve(true);
    }
    function wait(){
      var animations=document.getAnimations?document.getAnimations():[];
      var running=animations.map(function(animation){
        try{return animation.finished;}catch(error){return Promise.resolve();}
      });
      Promise.all(running).then(finish,finish);
      setTimeout(finish,1500);
    }
    if(document.readyState==="complete"){wait();}
    else{window.addEventListener("load",wait);}
  });
  CXJ.settle=function(){return CXJ.settled;};
  window.cxjSettled=CXJ.settled;
  /* printing is a render like any other: freeze the numbers before the snapshot,
     whether the client asked for the settle contract or not */
  window.addEventListener("beforeprint",function(){CXJ.snap();});
  if(window.matchMedia){
    var printMedia=window.matchMedia("print");
    var onPrintChange=function(){CXJ.snap();};
    if(printMedia.addEventListener){printMedia.addEventListener("change",onPrintChange);}
    else if(printMedia.addListener){printMedia.addListener(onPrintChange);}
  }
})();
"""


def _render_meta(params: Dict[str, Any]) -> str:
    pairs = [item for item in params.get("meta") or [] if item.get("label")]
    if not pairs:
        return ""
    rows = "".join(
        f"<div><dt>{_esc(item['label'])}</dt><dd>{_esc(item['value'])}</dd></div>"
        for item in pairs
    )
    return f'<dl class="cxj-meta">{rows}</dl>'


def _render_body(section: Dict[str, Any]) -> str:
    kind = section.get("kind")
    body = section.get("body") or ""

    if kind == "kpis":
        cells = []
        for item in section.get("items") or []:
            raw = _squash(item.get("value"), 40)
            unit = (
                f'<span class="cxj-kpi-u">{_esc(item["unit"])}</span>'
                if item.get("unit")
                else ""
            )
            cells.append(
                '<cxj-kpi class="cxj-fade" '
                f'value="{_esc(raw)}" label="{_esc(item.get("label"))}">'
                f'<span class="cxj-kpi-v">{_esc(raw)}</span>{unit}'
                f'<span class="cxj-kpi-l">{_esc(item.get("label"))}</span>'
                "</cxj-kpi>"
            )
        grid = f'<div class="cxj-kpis">{"".join(cells)}</div>'
        return grid + _paragraphs(body)

    if kind == "steps":
        steps = "".join(
            f'<li class="cxj-fade">{_esc(item)}</li>' for item in section.get("items") or []
        )
        return f'<ol class="cxj-steps">{steps}</ol>' + _paragraphs(body)

    if kind == "bars":
        items = section.get("items") or []
        peak = max([_number(item.get("value")) for item in items] or [1.0]) or 1.0
        rows = []
        for item in items:
            value = _number(item.get("value"))
            ratio = max(0.0, min(1.0, value / peak)) if peak else 0.0
            rows.append(
                '<li class="cxj-fade">'
                f'<span class="cxj-bar-l">{_esc(item.get("label"))}</span>'
                f'<cxj-meter style="--v:{ratio:.4f}"><span class="cxj-bar-i"></span></cxj-meter>'
                f'<span class="cxj-bar-v">{_esc(_squash(item.get("value"), 24))}</span>'
                "</li>"
            )
        return f'<ul class="cxj-bars">{"".join(rows)}</ul>' + _paragraphs(body)

    if kind == "table":
        columns = section.get("columns") or []
        if not columns:
            return _paragraphs(body)
        head = "".join(f"<th>{_esc(column)}</th>" for column in columns)
        rows = "".join(
            "<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in row) + "</tr>"
            for row in section.get("rows") or []
        )
        table = (
            '<div class="cxj-tablewrap cxj-fade"><table>'
            f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>"
        )
        return table + _paragraphs(body)

    if kind == "callout":
        return f'<aside class="cxj-callout cxj-fade">{_paragraphs(body or "")}</aside>'

    return _paragraphs(body)


def _paragraphs(text: str) -> str:
    if not text:
        return ""
    blocks = [block.strip() for block in str(text).split("\n\n") if block.strip()]
    return "".join(f'<p class="cxj-fade">{_esc(block)}</p>' for block in blocks)


def _render_sections(params: Dict[str, Any]) -> str:
    rendered = []
    for index, section in enumerate(params.get("sections") or []):
        title = section.get("title") or section.get("kind", "").title()
        rendered.append(
            f'<section class="cxj-sec" id="{_esc(section.get("id"))}">'
            f'<h2><span class="cxj-num">{index + 1:02d}</span>{_esc(title)}</h2>'
            f"{_render_body(section)}"
            "</section>"
        )
    return "".join(rendered)


def _render_toc(params: Dict[str, Any]) -> str:
    entries = "".join(
        f'<li><a href="#{_esc(section.get("id"))}">'
        f"{_esc(section.get('title') or section.get('kind', '').title())}</a></li>"
        for section in params.get("sections") or []
    )
    if not entries:
        return ""
    return (
        '<nav class="cxj-toc" aria-label="Sections">'
        "<p>Contents</p>"
        f"<ol>{entries}</ol></nav>"
    )


def _render_script(params: Dict[str, Any]) -> str:
    """The page script, embedded so the artifact stays a projection of text."""
    encoded = json.dumps(params, sort_keys=True, ensure_ascii=False)
    # `<` cannot appear verbatim inside a <script> block: escaping it keeps the
    # json valid and makes a `</script>` breakout impossible.
    encoded = encoded.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    return (
        '<script type="application/json" id="cxj-script">' + encoded + "</script>"
    )


def render_page_html(request: Optional[Dict[str, Any]] = None) -> bytes:
    """Render the page of ``request`` and return the html bytes.

    Deterministic: the same request always renders the same bytes (no clock, no
    randomness, no network, no external resource), so the content addressed cache
    is safe and the same script always maps to the same asset id.
    """
    params = normalize_page_request(request)
    theme = params["theme"]
    title = params["title"]
    kicker = params.get("kicker") or ""
    subtitle = params.get("subtitle") or ""
    footer = params.get("footer") or ""

    # ``PAGE_CSS`` ships neutral defaults; the request only overrides the palette.
    css = PAGE_CSS.replace("--bg:#0f1220", f"--bg:{theme['bg']}", 1)
    css = css.replace("--fg:#f5f7ff", f"--fg:{theme['fg']}", 1)
    css = css.replace("--accent:#4f8cff", f"--accent:{theme['accent']}", 1)

    meta_html = _render_meta(params)
    toc_html = _render_toc(params)
    sections_html = _render_sections(params)
    sub_html = f'<p class="cxj-sub">{_esc(subtitle)}</p>' if subtitle else ""
    kicker_html = f'<p class="cxj-kicker">{_esc(kicker)}</p>' if kicker else ""
    footer_html = (
        f'<footer class="cxj-foot"><span>{_esc(footer)}</span>'
        f'<span>{PAGE_MODEL} · {_esc(params.get("schema"))}</span></footer>'
        if footer
        else f'<footer class="cxj-foot"><span>{PAGE_MODEL} · '
        f'{_esc(params.get("schema"))}</span></footer>'
    )

    document = (
        "<!doctype html>\n"
        '<html lang="en" data-cxj-schema="' + _esc(params["schema"]) + '">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        '<meta name="generator" content="' + PAGE_MODEL + '">\n'
        f'<meta name="description" content="{_esc(subtitle)}">\n'
        "<style>\n" + css + "</style>\n"
        "</head>\n"
        "<body>\n"
        '<a class="cxj-skip" href="#cxj-main">Skip to the report</a>\n'
        '<div class="cxj-wrap">\n'
        '<header class="cxj-hero">\n' + PAGE_THEME_TOGGLE + "\n"
        + kicker_html + f"<h1>{_esc(title)}</h1>\n"
        + sub_html + "\n" + meta_html + "\n</header>\n"
        + toc_html + "\n"
        '<main id="cxj-main">\n' + sections_html + "\n</main>\n"
        + footer_html + "\n"
        "</div>\n"
        + _render_script(params) + "\n"
        "<script>\n" + PAGE_JS + "</script>\n"
        "</body>\n"
        "</html>\n"
    )
    return document.encode("utf-8")


SCRIPT_PATTERN = re.compile(
    r'<script type="application/json" id="cxj-script">(.*?)</script>', re.DOTALL
)


def extract_page_script(html: Any) -> Dict[str, Any]:
    """Return the script embedded in a rendered page (the text of the media).

    The page is a projection, so the projection must be reversible: this is the
    ``--extract`` of the artifact, and it is what keeps a report reviewable and
    diffable after it became a picture.
    """
    text = html.decode("utf-8") if isinstance(html, (bytes, bytearray)) else str(html)
    match = SCRIPT_PATTERN.search(text)
    if not match:
        raise ValueError("the html does not embed a cxj page script")
    return json.loads(match.group(1))


# ---------------------------------------------------------------------------
# rendering: the poster (``card.png``)
# ---------------------------------------------------------------------------


def render_page_poster_png(request: Optional[Dict[str, Any]] = None) -> bytes:
    """Render the chat poster of ``request`` (PNG bytes), deterministically.

    The poster is the still frame of the same script: title, subtitle and the
    first three kpis, on the same palette, so a card in a chat and the page it
    opens look like one product.
    """
    pil = _pillow()
    if pil is None:
        raise RuntimeError("Pillow is not installed: cannot render a page poster")
    Image, ImageDraw, _ = pil

    params = normalize_page_request(request)
    theme = params["theme"]
    width, height = POSTER_SIZES.get(params["format"], POSTER_SIZES[DEFAULT_FORMAT])
    margin = int(width * 0.07)

    image = Image.new("RGB", (width, height), _rgb(theme["bg"]))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, width, max(4, int(height * 0.012))], fill=_rgb(theme["accent"]))

    y = margin
    if params.get("kicker"):
        kicker_font = _load_font(max(12, int(height * 0.026)))
        draw.text((margin, y), params["kicker"].upper(), font=kicker_font,
                  fill=_rgb(theme["accent"]))
        y += int(height * 0.055)

    title_font = _load_font(max(20, int(height * 0.072)))
    for line in _wrap_text(draw, params["title"], title_font, width - margin * 2, 3):
        draw.text((margin, y), line, font=title_font, fill=_rgb(theme["fg"]))
        y += int(height * 0.082)

    if params.get("subtitle"):
        sub_font = _load_font(max(12, int(height * 0.030)))
        y += int(height * 0.012)
        for line in _wrap_text(draw, params["subtitle"], sub_font,
                               width - margin * 2, 2):
            draw.text((margin, y), line, font=sub_font, fill=_rgb(theme["accent"]))
            y += int(height * 0.044)

    kpis = [
        (item.get("label", ""), _squash(item.get("value"), 18), item.get("unit", ""))
        for section in params.get("sections") or []
        if section.get("kind") == "kpis"
        for item in section.get("items") or []
    ][:3]
    if kpis:
        box_h = int(height * 0.17)
        top = height - margin - box_h
        gap = int(width * 0.02)
        box_w = int((width - margin * 2 - gap * (len(kpis) - 1)) / len(kpis))
        value_font = _load_font(max(16, int(height * 0.062)))
        label_font = _load_font(max(10, int(height * 0.024)))
        for index, (label, value, unit) in enumerate(kpis):
            x = margin + index * (box_w + gap)
            draw.rounded_rectangle(
                [x, top, x + box_w, top + box_h],
                radius=int(height * 0.02),
                fill=_rgb(theme["bg"]),
                outline=_rgb(theme["accent"]),
                width=1,
            )
            draw.text((x + int(box_w * 0.08), top + int(box_h * 0.18)), value,
                      font=value_font, fill=_rgb(theme["fg"]))
            if unit:
                unit_font = _load_font(max(10, int(height * 0.026)))
                used = _text_width(draw, value, value_font)
                draw.text((x + int(box_w * 0.08) + used + 6,
                           top + int(box_h * 0.34)), unit, font=unit_font,
                          fill=_rgb(theme["accent"]))
            draw.text((x + int(box_w * 0.08), top + int(box_h * 0.62)),
                      _squash(label, 26), font=label_font, fill=_rgb(theme["accent"]))

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# provider
# ---------------------------------------------------------------------------


class LocalPageProvider:
    """Rich page provider: a self-contained html report, offline and free.

    The only rich channel that is always available: it needs no model, no
    network and no Pillow (the poster does, but the page does not), and it
    degrades to the text it was built from.
    """

    name = LOCAL_PAGE_PROVIDER
    model = PAGE_MODEL

    def info(self) -> ProviderInfo:
        return ProviderInfo(
            name=self.name,
            capability="page",
            available=True,
            local=True,
            model=self.model,
            cost_per_unit=0.0,
        )

    def available(self) -> bool:
        return True

    def estimate(self, request: dict) -> float:
        return 0.0

    def run(self, request: dict) -> Dict[str, Any]:
        """Render without touching the store: the payload, not an asset."""
        params = normalize_page_request(request)
        content = render_page_html(params)
        return {
            "html": content,
            "script": params,
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            **page_stats(params),
        }

    def render(self, request: dict, store: Any) -> MediaAsset:
        """Return the cached page asset, rendering it on a cache miss."""
        cache_key = page_cache_key(request, provider=self.name, model=self.model)
        cached = load_cached_page(store, cache_key)
        if cached is not None:
            logger.debug("page cache hit: %s", cache_key)
            return cached

        content = render_page_html(request)
        asset = store.put_asset(
            content,
            kind="doc",
            mime=PAGE_MIME,
            provider=self.name,
            model=self.model,
            ext=PAGE_EXT,
        )
        save_cached_page(store, cache_key, asset)
        logger.info("page rendered: asset=%s key=%s", asset.asset_id, cache_key)
        return asset

    def render_poster(self, request: dict, store: Any) -> Optional[MediaAsset]:
        """Store (or reuse) the poster of the same script; ``None`` without Pillow."""
        try:
            content = render_page_poster_png(request)
        except RuntimeError as ex:
            logger.warning("page poster unavailable: %s", ex)
            return None
        return store.put_asset(
            content,
            kind="image",
            mime=PNG_MIME,
            provider=self.name,
            model=self.model,
            ext=".png",
        )
