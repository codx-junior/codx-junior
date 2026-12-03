"""Offline tests of the rich page provider.

No network, no browser and no Pillow requirement: the page is pure python, and
the tests check the properties that make it a safe artifact — determinism (so
the content addressed cache is valid), the print profile (so a PDF matches the
screen, the bug the report documents), the embedded script (so the media keeps
its text) and the hostile-input guards.
"""

import json

import pytest

from codx.junior.media.providers import default_image_registry
from codx.junior.media.providers.html_page import (
    HTML_MAGIC,
    LOCAL_PAGE_PROVIDER,
    MAX_ITEMS,
    MAX_SECTIONS,
    PAGE_MIME,
    LocalPageProvider,
    extract_page_script,
    normalize_page_request,
    normalize_sections,
    page_cache_key,
    page_stats,
    render_page_html,
    render_page_poster_png,
)
from codx.junior.media.store import MediaStore


def script(**overrides):
    """A realistic page script: the family of projections from one turn."""
    payload = {
        "title": "Last week in review",
        "subtitle": "Nov 26 - Dec 2",
        "kicker": "PROJECT REPORT",
        "meta": {"Period": "Nov 26 - Dec 2", "Delivered": "191 cards"},
        "sections": [
            {
                "kind": "kpis",
                "title": "The week",
                "items": [
                    {"label": "Delivered", "value": 191, "unit": "cards"},
                    {"label": "Commits", "value": 66},
                    {"label": "Projects", "value": 59},
                ],
            },
            {"kind": "steps", "title": "How it flows", "items": ["a", "b", "c"]},
            {"kind": "bars", "title": "Cost", "items": [["text", 1], ["page", 4]]},
            {
                "kind": "table",
                "title": "Projects",
                "columns": ["Project", "Delivered"],
                "rows": [["codx-junior", 191]],
            },
            {"kind": "callout", "title": "Note", "body": "Automation is excluded."},
        ],
    }
    payload.update(overrides)
    return payload


def html(**overrides) -> bytes:
    return render_page_html(script(**overrides))


# ─────────────────────────────────────────────────────────────────────────────
# Registry
# ─────────────────────────────────────────────────────────────────────────────


def test_page_provider_is_registered_under_its_own_capability():
    registry = default_image_registry()
    infos = {info.name: info for info in registry.list()}

    assert LOCAL_PAGE_PROVIDER in infos
    assert infos[LOCAL_PAGE_PROVIDER].capability == "page"
    # the still image resolution order must not be disturbed by the new channel
    assert registry.resolve("image").info().name == "local-cover"


def test_page_provider_is_always_available_and_free():
    provider = LocalPageProvider()

    assert provider.available() is True
    assert provider.estimate(script()) == 0.0
    assert provider.info().local is True
    assert provider.info().cost_per_unit == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Normalization
# ─────────────────────────────────────────────────────────────────────────────


def test_the_animation_shorthand_expands_into_one_steps_section():
    params = normalize_page_request(
        {"title": "How the answer travels", "steps": ["read", "render", "loop"]}
    )

    assert [section["kind"] for section in params["sections"]] == ["steps"]
    assert params["sections"][0]["items"] == ["read", "render", "loop"]


def test_a_steps_blob_is_split_like_the_gif_provider_does():
    params = normalize_page_request({"title": "t", "steps": "one\n two; three|four"})

    assert params["sections"][0]["items"] == ["one", "two", "three", "four"]


def test_a_page_without_sections_still_has_one():
    params = normalize_page_request({"title": "Just a title", "subtitle": "and a line"})

    assert len(params["sections"]) == 1
    assert params["sections"][0]["kind"] == "text"
    assert params["sections"][0]["body"] == "and a line"


def test_sections_and_items_are_bounded():
    sections = [
        {"kind": "steps", "title": f"s{index}", "items": [f"i{n}" for n in range(40)]}
        for index in range(40)
    ]

    params = normalize_page_request({"title": "t", "sections": sections})

    assert len(params["sections"]) == MAX_SECTIONS
    assert len(params["sections"][0]["items"]) == MAX_ITEMS


def test_meta_pairs_accept_dicts_lists_and_colon_strings():
    params = normalize_page_request(
        {"title": "t", "meta": {"a": 1}, "sections": [{"kind": "text", "body": "x"}]}
    )
    assert params["meta"] == [{"label": "a", "value": 1, "unit": ""}]

    params = normalize_page_request(
        {
            "title": "t",
            "meta": [["Period", "week 48"], "Owner: platform"],
            "sections": [{"kind": "text", "body": "x"}],
        }
    )
    assert [item["label"] for item in params["meta"]] == ["Period", "Owner"]
    assert params["meta"][1]["value"] == "platform"


def test_normalization_is_idempotent():
    once = normalize_page_request(script())
    assert normalize_page_request(once) == once


def test_unknown_section_kinds_degrade_to_text():
    sections = normalize_sections([{"kind": "hologram", "body": "still readable"}])

    assert sections[0]["kind"] == "text"
    assert sections[0]["body"] == "still readable"


def test_section_ids_are_stable_slugs():
    params = normalize_page_request(
        {"title": "t", "sections": [{"kind": "text", "title": "Cost / Latency!"}]}
    )
    assert params["sections"][0]["id"] == "cost-latency"


# ─────────────────────────────────────────────────────────────────────────────
# Rendering
# ─────────────────────────────────────────────────────────────────────────────


def test_render_is_a_standalone_document():
    content = html()

    assert content.startswith(HTML_MAGIC)
    assert content.rstrip().endswith(b"</html>")
    assert b"<style>" in content and b"<script>" in content
    assert b'data-cxj-schema="page.v1"' in content


def test_render_references_no_external_resource():
    content = html()

    assert b"http://" not in content
    assert b"https://" not in content
    assert b"//cdn" not in content
    assert b"src=" not in content  # no image/font request at all


def test_render_is_byte_identical_on_repeat():
    payload = script()

    assert render_page_html(payload) == render_page_html(payload)


def test_bars_bake_their_final_width_into_the_markup():
    content = html()

    # 4 is the peak, so the two bars are 0.25 and 1.0 of the track
    assert b"--v:0.2500" in content
    assert b"--v:1.0000" in content


def test_print_profile_stops_the_motion_and_restates_the_end_state():
    content = html()

    assert b"@media print" in content
    # disabling a forwards animation deletes its end state: it must be restated
    assert b"animation:none!important" in content
    assert b"opacity:1!important" in content
    assert b"transform:none!important" in content
    assert b"width:calc(var(--v,0) * 100%)!important" in content


def test_every_report_ships_a_dark_and_a_light_palette():
    content = html().decode("utf-8")

    # dark is the rendering default and light always ships with it: no report
    # exists with only one palette
    assert ":root{--bg:#0f1220" in content
    assert 'html[data-cxj-theme="light"]{--bg:#ffffff' in content
    # before any script runs the operating system decides, so a light-mode
    # reader never sees a flash of the dark palette
    assert "@media (prefers-color-scheme:light)" in content
    assert 'html:not([data-cxj-theme="dark"])' in content


def test_the_theme_choice_is_remembered_and_wired_to_the_toggle():
    content = html().decode("utf-8")

    # the control ships inert and is upgraded by the script, so a client without
    # JS never shows a dead button
    assert 'data-cxj-theme-toggle hidden' in content
    assert "data-cxj-theme-label" in content
    assert '"cxj.theme"' in content
    assert 'root.setAttribute("data-cxj-theme",mode)' in content
    assert "localStorage.setItem(THEME_KEY,next)" in content
    assert "prefers-color-scheme: light" in content


def test_print_is_always_the_light_palette_and_hides_the_toggle():
    content = html().decode("utf-8")
    print_profile = content.split("@media print", 1)[1]

    # the on-screen choice cannot leak into paper: `:root:root` outranks
    # `html[data-cxj-theme=...]`
    assert ":root:root{--bg:#ffffff" in print_profile
    assert ".cxj-theme{display:none}" in print_profile


def test_motion_only_exists_under_the_animate_flag():
    content = html()

    # the base state of a fade is the final one; the keyframes are opt in
    assert b".cxj-fade{opacity:1;transform:none}" in content
    assert b'html[data-cxj-animate="1"] .cxj-fade{animation:' in content


def test_render_ships_the_settle_contract():
    content = html()

    assert b"cxjSettled" in content
    assert b'data-cxj-settled' in content
    assert b"CXJ.settle" in content


def test_render_ships_the_reusable_element_library():
    content = html()

    assert b"CXJ.define" in content
    assert b'CXJ.define("cxj-kpi"' in content
    assert b"<cxj-kpi" in content
    assert b"<cxj-meter" in content


def test_hostile_text_is_escaped_everywhere():
    content = html(title="<script>alert(1)</script>", kicker='"><img onerror=x>')

    assert b"<script>alert(1)</script>" not in content
    assert b"&lt;script&gt;alert(1)&lt;/script&gt;" in content
    assert b"<img onerror" not in content


def test_the_embedded_script_cannot_break_out_of_its_tag():
    content = html(title="</script><script>alert(2)</script>")

    assert content.count(b"</script>") == 2  # the json block + the page js
    assert b"\\u003c/script\\u003e" in content


def test_the_script_round_trips_through_the_page():
    payload = script()

    assert extract_page_script(render_page_html(payload)) == normalize_page_request(payload)


def test_extracting_a_page_without_a_script_fails_loudly():
    with pytest.raises(ValueError):
        extract_page_script(b"<html><body>not a page</body></html>")


def test_page_stats_count_without_rendering():
    stats = page_stats(normalize_page_request(script()))

    assert stats["sections"] == 5
    assert stats["rows"] == 1
    assert stats["kinds"] == ["kpis", "steps", "bars", "table", "callout"]


# ─────────────────────────────────────────────────────────────────────────────
# Cache key
# ─────────────────────────────────────────────────────────────────────────────


def test_cache_key_is_stable_and_script_sensitive():
    base = page_cache_key(script())

    assert base == page_cache_key(dict(script()))
    assert base != page_cache_key(script(title="Another title"))
    assert base != page_cache_key(script(sections=[]))
    assert len(base) == 64


# ─────────────────────────────────────────────────────────────────────────────
# Store integration
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def store(tmp_path):
    return MediaStore.for_project(tmp_path)


def test_provider_render_stores_a_document_asset(store):
    asset = LocalPageProvider().render(script(), store)

    assert asset.mime == PAGE_MIME
    assert asset.kind == "doc"
    assert asset.provider == LOCAL_PAGE_PROVIDER
    assert asset.path.endswith(".html")
    stored = (store.root / asset.path).read_bytes()
    assert stored.startswith(HTML_MAGIC)
    assert asset.sha256 == asset.asset_id


def test_a_repeated_render_reuses_the_stored_asset(store):
    provider = LocalPageProvider()

    first = provider.render(script(), store)
    files_after_first = sorted(store.assets_dir.rglob("*.html"))
    second = provider.render(script(), store)

    assert second.asset_id == first.asset_id
    assert sorted(store.assets_dir.rglob("*.html")) == files_after_first


def test_a_different_script_produces_a_different_asset(store):
    provider = LocalPageProvider()

    first = provider.render(script(), store)
    second = provider.render(script(title="Another week"), store)

    assert second.asset_id != first.asset_id


def test_run_returns_the_payload_without_touching_the_store(store):
    result = LocalPageProvider().run(script())

    assert result["html"].startswith(HTML_MAGIC)
    assert result["bytes"] == len(result["html"])
    assert result["sections"] == 5
    assert not list(store.assets_dir.rglob("*.html"))


# ─────────────────────────────────────────────────────────────────────────────
# Poster
# ─────────────────────────────────────────────────────────────────────────────


def test_the_poster_is_a_deterministic_png(store):
    pytest.importorskip("PIL")

    provider = LocalPageProvider()
    first = provider.render_poster(script(), store)
    second = provider.render_poster(script(), store)

    assert first is not None
    assert (store.root / first.path).read_bytes().startswith(b"\x89PNG")
    assert second.asset_id == first.asset_id


def test_the_poster_is_reported_missing_without_pillow(monkeypatch):
    monkeypatch.setattr(
        "codx.junior.media.providers.html_page._pillow", lambda: None
    )

    with pytest.raises(RuntimeError):
        render_page_poster_png(script())
