"""Offline tests for the local animation provider and its content addressed cache.

The provider turns a text script (title, subtitle, ordered steps) into a looping
GIF with Pillow. Nothing here touches the network, an image model or a video
model: the whole module is skipped when Pillow is missing.
"""

import hashlib
import os

import pytest

pytest.importorskip("PIL")

from PIL import Image  # noqa: E402

from codx.junior.media.providers import (  # noqa: E402
    MediaProvider,
    default_image_registry,
)
from codx.junior.media.providers import animation_local  # noqa: E402
from codx.junior.media.providers.animation_local import (  # noqa: E402
    GIF_MAGIC,
    GIF_MIME,
    MAX_FRAMES,
    MAX_STEPS,
    LocalAnimationProvider,
    animation_cache_key,
    frame_plan,
    normalize_animation_request,
    normalize_steps,
    render_animation_gif,
)
from codx.junior.media.store import MediaStore  # noqa: E402


def _store(tmp_path):
    return MediaStore(tmp_path / "media")


def _request(title="Rendering the animation", fmt="16:9", **extra):
    request = {
        "title": title,
        "subtitle": "How the assistant answers with motion instead of paragraphs",
        "steps": ["Collect the steps", "Render every frame", "Loop the GIF"],
        "format": fmt,
        "project": "codx-junior",
        # Small and fast: the assertions never depend on the resolution
        "step_frames": 2,
        "frame_ms": 100,
    }
    request.update(extra)
    return request


def _open(store, asset):
    return Image.open(store.root / asset.path)


# ------------------------------------------------------------------ registry


def test_animation_capability_is_registered_offline():
    registry = default_image_registry()

    assert registry.names("animation") == ["local-anim"]
    provider = registry.resolve("animation")
    assert provider.info().name == "local-anim"
    assert provider.info().capability == "animation"


def test_image_resolution_is_untouched_by_the_animation_provider(monkeypatch):
    """Regression guard: the cover channel must keep resolving local-cover."""
    monkeypatch.delenv("COMFYUI_URL", raising=False)
    monkeypatch.delenv("COMFYUI_API_URL", raising=False)

    registry = default_image_registry()

    assert set(registry.names("image")) == {"local-cover", "comfyui"}
    assert registry.resolve("image").info().name == "local-cover"


def test_provider_declares_a_free_local_animation_capability():
    provider = LocalAnimationProvider()

    assert isinstance(provider, MediaProvider)
    info = provider.info()
    assert info.name == "local-anim"
    assert info.capability == "animation"
    assert info.local is True
    assert info.available is True
    assert provider.available() is True
    assert provider.estimate(_request()) == 0.0


# -------------------------------------------------------------- normalizing


def test_steps_accept_a_list_a_text_blob_and_a_json_array():
    assert normalize_steps(["a", "b"]) == ["a", "b"]
    assert normalize_steps("first\nsecond; third | fourth") == [
        "first",
        "second",
        "third",
        "fourth",
    ]
    assert normalize_steps('["one", "two"]') == ["one", "two"]
    assert normalize_steps(None) == []


def test_steps_are_capped_in_number_and_length():
    steps = normalize_steps([f"step {index}" for index in range(MAX_STEPS + 4)])
    assert len(steps) == MAX_STEPS

    long_step = normalize_steps(["x" * 400])[0]
    assert len(long_step) <= animation_local.MAX_STEP_CHARS
    assert long_step.endswith("…")


def test_normalize_uses_chat_sized_canvases_and_clamps_the_timing():
    wide = normalize_animation_request(_request(fmt="16:9"))
    tall = normalize_animation_request(_request(fmt="9:16"))
    fallback = normalize_animation_request(_request(fmt="nonsense", step_frames=999))

    assert (wide["width"], wide["height"]) == (960, 540)
    assert (tall["width"], tall["height"]) == (540, 960)
    assert (fallback["width"], fallback["height"]) == (960, 540)
    assert fallback["step_frames"] == 40
    assert normalize_animation_request(_request(frame_ms=1))["frame_ms"] == 40


def test_normalization_is_idempotent_and_title_falls_back_to_the_project():
    once = normalize_animation_request(_request())
    assert normalize_animation_request(once) == once
    assert normalize_animation_request({"project": "codx-junior"})["title"] == "codx-junior"


# --------------------------------------------------------------------- plan


def test_frame_plan_counts_the_reveal_and_the_final_hold():
    plan = frame_plan(normalize_animation_request(_request()))

    assert plan["steps"] == 3
    assert plan["step_frames"] == 2
    assert plan["frames"] == 3 * 2 + 2
    assert plan["duration_ms"] == plan["frames"] * 100


def test_frame_plan_never_exceeds_the_frame_budget():
    plan = frame_plan(
        normalize_animation_request(_request(steps=["a", "b", "c", "d", "e", "f"] * 1,
                                           step_frames=40))
    )

    assert plan["frames"] <= MAX_FRAMES


# ----------------------------------------------------------------- rendering


@pytest.mark.parametrize("fmt, size", [("16:9", (960, 540)), ("9:16", (540, 960))])
def test_render_writes_a_valid_looping_gif_per_format(tmp_path, fmt, size):
    store = _store(tmp_path)

    asset = LocalAnimationProvider().render(_request(fmt=fmt), store)

    assert asset.kind == "image"
    assert asset.mime == GIF_MIME
    assert asset.provider == "local-anim"
    assert asset.path.endswith(".gif")

    path = store.root / asset.path
    content = path.read_bytes()
    assert content.startswith(GIF_MAGIC)
    assert asset.bytes == len(content)
    assert asset.sha256 == hashlib.sha256(content).hexdigest()

    with _open(store, asset) as image:
        assert image.format == "GIF"
        assert image.size == size
        assert image.n_frames == 3 * 2 + 2
        assert image.info.get("duration") == 100


def test_animation_render_is_deterministic():
    assert render_animation_gif(_request()) == render_animation_gif(_request())


def test_run_returns_the_gif_payload_and_its_timing():
    payload = LocalAnimationProvider().run(_request())

    assert payload["mime"] == GIF_MIME
    assert payload["content"].startswith(GIF_MAGIC)
    assert payload["frames"] == 8
    assert payload["duration_ms"] == 800
    assert (payload["width"], payload["height"]) == (960, 540)


def test_repeated_render_reuses_the_asset_without_rewriting_the_file(tmp_path):
    store = _store(tmp_path)
    provider = LocalAnimationProvider()
    request = _request()

    first = provider.render(request, store)
    path = store.root / first.path

    frozen = 1_000_000_000
    os.utime(path, (frozen, frozen))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    second = provider.render(dict(request), store)

    assert second.asset_id == first.asset_id
    assert second.path == first.path
    assert int(os.stat(path).st_mtime) == frozen
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    assert len(list((store.root / "assets").rglob("*.gif"))) == 1
    assert len(list((store.root / "assets").rglob("*.anim.json"))) == 1


def test_a_different_step_list_produces_a_different_asset(tmp_path):
    store = _store(tmp_path)
    provider = LocalAnimationProvider()

    first = provider.render(_request(steps=["open", "close"]), store)
    second = provider.render(_request(steps=["open", "wrap"]), store)

    assert first.asset_id != second.asset_id
    assert (store.root / first.path).read_bytes() != (store.root / second.path).read_bytes()


def test_cache_key_is_stable_and_sensitive_to_the_script():
    assert animation_cache_key(_request()) == animation_cache_key(_request())
    assert animation_cache_key(_request()) != animation_cache_key(_request(title="Other"))
    assert animation_cache_key(_request()) != animation_cache_key(_request(fmt="9:16"))
    assert animation_cache_key(_request()) != animation_cache_key(
        _request(steps=["only one"])
    )
    assert animation_cache_key(_request()) != animation_cache_key(
        _request(frame_ms=250)
    )
    assert animation_cache_key(_request()) != animation_cache_key(
        _request(step_frames=4)
    )


def test_render_refuses_a_cache_entry_whose_asset_disappeared(tmp_path):
    store = _store(tmp_path)
    provider = LocalAnimationProvider()

    first = provider.render(_request(), store)
    (store.root / first.path).unlink()

    second = provider.render(_request(), store)

    assert (store.root / second.path).exists()
    assert second.asset_id == first.asset_id
