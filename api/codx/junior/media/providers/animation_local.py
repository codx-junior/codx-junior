"""Animated explanation provider: a deterministic GIF rendered from a text script.

Why an animation and not a video: a full video/voice pipeline needs a TTS voice,
a video model and minutes of rendering, and the model has to *act* through it.
Text, on the other hand, is lossy for anything that has order or motion ("first
this, then that, while the other moves"). A short looping GIF sits in between:
it carries *sequence in time* and spatial layout, it is silent by design (so it
can be consumed in a chat at work, on mute), and it is generated from the same
structured text the model already produces — title, subtitle and an ordered list
of steps — with no image model, no video model and no network.

``LocalAnimationProvider`` renders that animation locally with Pillow: the title
block slides in, the steps appear in order, a progress bar fills and a dot
travels along it. Rendering is deterministic (frame index only: no clock, no
randomness), which is what makes the content addressed cache safe — the same
request always produces exactly the same bytes.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from codx.junior.media.model import MediaAsset, ProviderInfo
from codx.junior.media.providers.image_local import (
    DEFAULT_FORMAT,
    _load_font,
    _mix,
    _pillow,
    _rgb,
    _text_width,
    _wrap_text,
    normalize_cover_request,
)

logger = logging.getLogger(__name__)

LOCAL_ANIMATION_PROVIDER = "local-anim"
ANIMATION_MODEL = "pillow-anim-v1"

GIF_MIME = "image/gif"
GIF_MAGIC = b"GIF8"

#: An animation is a chat sized artifact: half HD keeps the file small and the
#: render fast, and a GIF is not meant to be watched full screen.
ANIMATION_SIZES: Dict[str, Tuple[int, int]] = {
    "16:9": (960, 540),
    "9:16": (540, 960),
}

#: Hard limits so a request can never render an unbounded animation
MAX_STEPS = 6
MAX_STEP_CHARS = 72
DEFAULT_STEP_FRAMES = 8
DEFAULT_FRAME_MS = 90
MAX_FRAMES = 240

#: Sidecar file (next to the assets) that maps a cache key to a stored asset
CACHE_SIDECAR_SUFFIX = ".anim.json"
#: Bumped whenever the rendering changes so old entries stop matching
CACHE_KEY_VERSION = 1


# ---------------------------------------------------------------------------
# request normalization
# ---------------------------------------------------------------------------


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    """``value`` as an int inside ``[low, high]``, ``default`` when unusable."""
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def normalize_steps(value: Any) -> List[str]:
    """Canonical step list from a list, a json array or one text blob.

    A single string is split on newlines, semicolons and pipes, so the caller
    can pass either ``["a", "b"]`` or ``"a\\nb"``. Steps are trimmed, capped in
    length and in number: the animation has a fixed number of rows.
    """
    raw: List[Any]
    if value is None:
        raw = []
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    elif isinstance(value, str):
        text = value.strip()
        decoded = None
        if text.startswith("["):
            try:
                decoded = json.loads(text)
            except Exception:  # noqa: BLE001 - plain text, not json
                decoded = None
        raw = list(decoded) if isinstance(decoded, list) else re.split(r"[\n;|]+", text)
    else:
        raw = [value]

    steps: List[str] = []
    for item in raw:
        text = re.sub(r"\s+", " ", str(item or "")).strip()
        if not text:
            continue
        if len(text) > MAX_STEP_CHARS:
            text = text[: MAX_STEP_CHARS - 1].rstrip() + "…"
        steps.append(text)
        if len(steps) >= MAX_STEPS:
            break
    return steps


def normalize_animation_request(
    request: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Canonical form of an animation request.

    Reuses the cover normalization (title, subtitle, theme, format) and adds the
    animation specific parts: the step list, the frames per step and the frame
    duration. Idempotent, so it can be applied to an already normalized dict.
    """
    request = request if isinstance(request, dict) else {}
    base = normalize_cover_request(request)
    fmt = base["format"]
    width, height = ANIMATION_SIZES.get(fmt, ANIMATION_SIZES[DEFAULT_FORMAT])

    return {
        **base,
        "width": width,
        "height": height,
        "steps": normalize_steps(request.get("steps")),
        "step_frames": _clamp_int(
            request.get("step_frames"), DEFAULT_STEP_FRAMES, 2, 40
        ),
        "frame_ms": _clamp_int(request.get("frame_ms"), DEFAULT_FRAME_MS, 40, 500),
    }


def animation_cache_key(
    request: Optional[Dict[str, Any]] = None,
    provider: str = LOCAL_ANIMATION_PROVIDER,
    model: str = ANIMATION_MODEL,
) -> str:
    """Content addressed cache key of an animation request."""
    payload = {
        "version": CACHE_KEY_VERSION,
        "provider": provider or "",
        "model": model or "",
        "params": normalize_animation_request(request),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def frame_plan(params: Dict[str, Any]) -> Dict[str, int]:
    """Frame count, frames per step and duration of a normalized request.

    The plan is pure arithmetic (no drawing), so callers can report the size and
    the duration of an animation without rendering it.
    """
    steps = params.get("steps") or [params.get("title") or "Untitled"]
    step_frames = int(params.get("step_frames") or DEFAULT_STEP_FRAMES)
    frames = len(steps) * step_frames + step_frames

    if frames > MAX_FRAMES:
        # Keep the reveal + hold proportion, dividing the budget by steps + 1
        step_frames = max(2, MAX_FRAMES // (max(1, len(steps)) + 1))
        frames = len(steps) * step_frames + step_frames

    frames = max(2, frames)
    frame_ms = int(params.get("frame_ms") or DEFAULT_FRAME_MS)
    return {
        "steps": len(steps),
        "step_frames": step_frames,
        "frames": frames,
        "frame_ms": frame_ms,
        "duration_ms": frames * frame_ms,
    }


# ---------------------------------------------------------------------------
# cache sidecars (stored inside the MediaStore assets folder)
# ---------------------------------------------------------------------------


def animation_cache_path(store: Any, cache_key: str) -> Path:
    """Path of the cache entry of ``cache_key`` inside ``store``."""
    return Path(store.assets_dir) / cache_key[:2] / f"{cache_key}{CACHE_SIDECAR_SUFFIX}"


def load_cached_animation(store: Any, cache_key: str) -> Optional[MediaAsset]:
    """Return the stored asset for ``cache_key``; ``None`` when not cached."""
    path = animation_cache_path(store, cache_key)
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception:  # noqa: BLE001 - a broken entry is a cache miss
        logger.warning("ignoring unreadable animation cache entry %s", path, exc_info=True)
        return None

    try:
        asset = MediaAsset.model_validate(payload)
    except Exception:  # noqa: BLE001
        logger.warning("ignoring invalid animation cache entry %s", path, exc_info=True)
        return None

    if not asset.path or not (Path(store.root) / asset.path).exists():
        return None
    return asset


def save_cached_animation(store: Any, cache_key: str, asset: MediaAsset) -> None:
    """Persist the ``cache_key -> asset`` mapping (best effort)."""
    path = animation_cache_path(store, cache_key)
    try:
        data = json.dumps(asset.model_dump(mode="json"), indent=2, sort_keys=True)
        store.write_atomic(path, data.encode("utf-8") + b"\n")
    except Exception:  # noqa: BLE001 - caching must never fail a render
        logger.warning(
            "could not persist animation cache entry %s", cache_key, exc_info=True
        )


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------


def _ease(value: float) -> float:
    """Smoothstep of ``value`` clamped to 0..1 (deterministic)."""
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def _palette_step(frames: List[Any], Image: Any) -> List[Any]:
    """Quantize every frame to the same 128 colours (GIF compatible)."""
    quantize = getattr(Image, "Quantize", None)
    mode = getattr(quantize, "ADAPTIVE", getattr(Image, "ADAPTIVE", 1))
    return [frame.convert("P", palette=mode, colors=128) for frame in frames]


def _draw_frame(params: Dict[str, Any], index: int, plan: Dict[str, int]):
    """Draw one animation frame; only ``index``/``plan`` carry the time."""
    pil = _pillow()
    if pil is None:
        raise RuntimeError("Pillow is not available")
    Image, ImageDraw, _ImageFont = pil

    width = int(params["width"])
    height = int(params["height"])
    theme = params["theme"]
    background = _rgb(theme["bg"])
    foreground = _rgb(theme["fg"])
    accent = _rgb(theme["accent"])
    muted = _mix(foreground, background, 0.55)

    image = Image.new("RGB", (width, height), background)
    draw = ImageDraw.Draw(image)

    frames = max(1, int(plan["frames"]))
    progress = (index + 1) / float(frames)

    margin = max(16, int(round(width * 0.055)))
    bar_width = max(4, int(round(width * 0.009)))
    gap = max(8, int(round(width * 0.020)))
    text_left = margin + bar_width + gap
    text_width = max(120, width - text_left - margin)

    title_size = max(18, int(round(height * 0.072)))
    subtitle_size = max(12, int(round(height * 0.033)))
    step_size = max(12, int(round(height * 0.036)))
    badge_size = max(10, int(round(height * 0.024)))

    title_font = _load_font(title_size)
    subtitle_font = _load_font(subtitle_size)
    step_font = _load_font(step_size)
    badge_font = _load_font(badge_size)

    # The accent bar slides in during the first fifth of the loop
    bar_full = int(round(height * 0.20))
    bar_height = int(round(bar_full * _ease(progress / 0.20)))
    if bar_height > 1:
        draw.rounded_rectangle(
            [margin, margin, margin + bar_width, margin + bar_height],
            radius=max(1, bar_width // 2),
            fill=accent,
        )

    y = margin
    for line in _wrap_text(draw, params["title"], title_font, text_width, max_lines=2):
        draw.text((text_left, y), line, font=title_font, fill=foreground)
        y += int(round(title_size * 1.22))

    if params["subtitle"]:
        for line in _wrap_text(
            draw, params["subtitle"], subtitle_font, text_width, max_lines=2
        ):
            draw.text((text_left, y), line, font=subtitle_font, fill=muted)
            y += int(round(subtitle_size * 1.30))

    steps = params["steps"] or []
    steps_top = y + int(round(height * 0.035))
    row_height = max(18, int(round(height * 0.086)))
    progress_bar_height = max(3, int(round(height * 0.007)))
    bottom = height - margin - progress_bar_height * 3

    step_count = max(1, int(plan["steps"]))
    for position, step in enumerate(steps[:step_count]):
        reveal_at = (position + 1) / float(step_count + 0.5)
        ratio = _ease((progress - (reveal_at - 0.12)) / 0.12)
        if ratio <= 0:
            continue
        row_top = steps_top + position * row_height
        if row_top + row_height > bottom:
            break

        colour = _mix(background, foreground, ratio)
        badge_colour = _mix(background, accent, ratio)
        radius = max(7, int(round(row_height * 0.26)))
        centre_x = text_left + radius
        centre_y = row_top + row_height // 2
        draw.ellipse(
            [centre_x - radius, centre_y - radius, centre_x + radius, centre_y + radius],
            outline=badge_colour,
            width=max(1, radius // 4),
        )

        number = str(position + 1)
        number_x = centre_x - _text_width(draw, number, badge_font) / 2.0
        draw.text(
            (number_x, centre_y - badge_size * 0.62),
            number,
            font=badge_font,
            fill=badge_colour,
        )

        step_x = centre_x + radius + gap
        step_width = max(60, width - margin - step_x)
        lines = _wrap_text(draw, step, step_font, step_width, max_lines=1)
        if lines:
            draw.text(
                (step_x, centre_y - step_size * 0.62), lines[0], font=step_font, fill=colour
            )

    # Progress bar: filled proportion + a dot travelling on the tip
    bar_y = height - margin
    track = _mix(background, foreground, 0.16)
    draw.rounded_rectangle(
        [margin, bar_y - progress_bar_height, width - margin, bar_y],
        radius=max(1, progress_bar_height // 2),
        fill=track,
    )
    span = max(1, width - 2 * margin)
    filled = int(round(span * progress))
    if filled > 0:
        draw.rounded_rectangle(
            [margin, bar_y - progress_bar_height, margin + filled, bar_y],
            radius=max(1, progress_bar_height // 2),
            fill=accent,
        )
    dot_radius = max(2, int(round(height * 0.009)))
    dot_x = margin + filled
    dot_y = bar_y - progress_bar_height // 2
    draw.ellipse(
        [dot_x - dot_radius, dot_y - dot_radius, dot_x + dot_radius, dot_y + dot_radius],
        fill=accent,
    )

    return image


def render_animation_frames(
    request: Optional[Dict[str, Any]] = None,
) -> List[Any]:
    """Render every frame of the animation of ``request`` as PIL images."""
    params = normalize_animation_request(request)
    plan = frame_plan(params)
    return [_draw_frame(params, index, plan) for index in range(plan["frames"])]


def render_animation_gif(request: Optional[Dict[str, Any]] = None) -> bytes:
    """Render the animation of ``request`` and return the looping GIF bytes.

    Deterministic: the same request always renders the same bytes (no clock, no
    randomness), which is what makes the content addressed cache safe.
    """
    pil = _pillow()
    if pil is None:
        raise RuntimeError(
            "Pillow is not installed: the local animation provider cannot render"
        )
    Image, _ImageDraw, _ImageFont = pil

    params = normalize_animation_request(request)
    plan = frame_plan(params)
    frames = _palette_step(
        [_draw_frame(params, index, plan) for index in range(plan["frames"])], Image
    )

    buffer = io.BytesIO()
    frames[0].save(
        buffer,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=plan["frame_ms"],
        loop=0,
        optimize=False,
        disposal=2,
    )
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# provider
# ---------------------------------------------------------------------------


class LocalAnimationProvider:
    """Render looping animated explanations locally with Pillow.

    Free, offline, silent and deterministic: the provider that always works, so
    the assistant can attach a motion answer to a chat without a video model, a
    TTS voice or a network round trip.
    """

    name = LOCAL_ANIMATION_PROVIDER
    model = ANIMATION_MODEL

    def info(self) -> ProviderInfo:
        available = self.available()
        return ProviderInfo(
            name=self.name,
            capability="animation",
            available=available,
            local=True,
            model=self.model,
            reason=None if available else "Pillow (PIL) is not importable",
            cost_per_unit=0.0,
        )

    def available(self) -> bool:
        """True when Pillow can be imported (it ships with the api)."""
        return _pillow() is not None

    def estimate(self, request: dict) -> float:
        """Local rendering is free."""
        return 0.0

    def run(self, request: dict) -> Dict[str, Any]:
        """Render the animation and return the GIF payload."""
        params = normalize_animation_request(request)
        plan = frame_plan(params)
        return {
            "cache_key": animation_cache_key(
                params, provider=self.name, model=self.model
            ),
            "mime": GIF_MIME,
            "content": render_animation_gif(params),
            "format": params["format"],
            "width": params["width"],
            "height": params["height"],
            "frames": plan["frames"],
            "duration_ms": plan["duration_ms"],
        }

    def render(self, request: dict, store: Any) -> MediaAsset:
        """Return the cached animation asset, rendering it on a cache miss."""
        cache_key = animation_cache_key(
            request, provider=self.name, model=self.model
        )
        cached = load_cached_animation(store, cache_key)
        if cached is not None:
            logger.debug("animation cache hit: %s", cache_key)
            return cached

        content = render_animation_gif(request)
        asset = store.put_asset(
            content,
            kind="image",
            mime=GIF_MIME,
            provider=self.name,
            model=self.model,
            ext=".gif",
        )
        save_cached_animation(store, cache_key, asset)
        logger.info("animation rendered: asset=%s key=%s", asset.asset_id, cache_key)
        return asset
