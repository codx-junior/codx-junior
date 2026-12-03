"""The agent facing page tool: publish a projection, return its doors.

M5 of the rich media work: the doors existed as routes but nothing *emitted*
them. These tests prove the tool answers with the text first, the poster inline
and one url per door, and that every url it hands out is addressed by the page
(the poster is rendered from the page script, so a poster id would 404).
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from codx.junior.media.providers.html_page import extract_page_script
from codx.junior.tools import TOOLS
from codx.junior.tools.page_tools import (
    as_script,
    format_page_answer,
    generate_page,
    project_store,
    publish_page,
    script_as_text,
)

SCRIPT = {
    "title": "Last week overview",
    "kicker": "Business review",
    "subtitle": "2026-11-26 -> 2026-12-02",
    "meta": [["Project", "codx-junior"]],
    "sections": [
        {"kind": "kpis", "title": "Totals", "items": {"Delivered": 191}},
        {"kind": "bars", "title": "Top projects", "items": [["platform", 84]]},
        {"kind": "steps", "title": "Flow", "items": ["read", "render"]},
        {
            "kind": "table",
            "title": "Detail",
            "columns": ["id", "state"],
            "rows": [["a1", "done"]],
        },
        {"kind": "callout", "text": "91.4% of cards are automation runs."},
    ],
}


def settings_for(tmp_path):
    return SimpleNamespace(abs_project_path=str(tmp_path))


def test_the_tool_is_registered_for_the_agent():
    names = {tool["tool_json"]["function"]["name"] for tool in TOOLS}
    assert "generate_page" in names


def test_publish_page_returns_every_door_addressed_by_the_page(tmp_path):
    result = publish_page(SCRIPT, project_store(settings_for(tmp_path)))
    asset_id = result["asset_id"]

    assert set(result["doors"]) == {
        "chat",
        "poster",
        "print",
        "sealed",
        "data",
        "file",
    }
    # regression: the chat/poster doors describe the still frame but are served
    # from the page, so the url must carry the *page* id, not the poster id
    assert result["poster_id"] and result["poster_id"] != asset_id
    assert result["doors"]["chat"]["url"] == f"/api/media/pages/{asset_id}/chat"
    assert result["doors"]["poster"]["url"] == f"/api/media/pages/{asset_id}/poster"
    assert result["doors"]["print"]["url"] == f"/api/media/pages/{asset_id}/print"
    assert result["doors"]["sealed"]["disposition"].startswith("attachment;")
    assert result["doors"]["print"]["framing"] == "iframe"


def test_the_answer_carries_the_text_before_the_links(tmp_path):
    result = publish_page(SCRIPT, project_store(settings_for(tmp_path)))
    answer = format_page_answer(SCRIPT, result)

    assert answer.index("**Delivered:** 191") < answer.index("/api/media/pages/")
    assert f"![Last week overview](/api/media/pages/{result['asset_id']}/chat)" in answer
    for door in ("chat", "poster", "print", "sealed", "data", "file"):
        assert f"**{door}**" in answer


def test_the_answer_hands_back_the_html_report_and_never_a_pdf(tmp_path):
    result = publish_page(SCRIPT, project_store(settings_for(tmp_path)))
    answer = format_page_answer(SCRIPT, result)

    # a report is a document: the link handed back is the html page, not a pdf
    assert f"HTML report: /api/media/pages/{result['asset_id']}" in answer
    assert "Give the user the HTML report link" in answer
    assert "Do not hand back a PDF" in answer
    assert ".pdf" not in answer.lower()


def test_script_as_text_covers_every_section_kind():
    text = script_as_text(SCRIPT)

    assert "*Business review*" in text
    assert "## Last week overview" in text
    assert "- **Delivered:** 191" in text
    assert "- **platform:** 84" in text
    assert "1. read" in text and "2. render" in text
    assert "| id | state |" in text and "| a1 | done |" in text
    assert "> 91.4% of cards are automation runs." in text
    assert "- **Project:** codx-junior" in text


def test_a_repeat_render_reuses_the_same_asset(tmp_path):
    store = project_store(settings_for(tmp_path))
    first = publish_page(SCRIPT, store)
    second = publish_page(SCRIPT, store)

    assert first["asset_id"] == second["asset_id"]
    assert first["sha256"] == second["sha256"]


def test_the_script_round_trips_through_the_stored_page(tmp_path):
    store = project_store(settings_for(tmp_path))
    result = publish_page(SCRIPT, store)
    pages = [
        json.loads(json.dumps(extract_page_script(path.read_bytes())))
        for path in store.root.rglob("*.html")
    ]
    assert pages, "the page html is stored in the media store"
    stored = next(page for page in pages if page.get("title") == "Last week overview")

    assert stored["title"] == "Last week overview"
    assert stored["sections"][0]["kind"] == "kpis"


def test_a_json_string_is_accepted_like_a_dict():
    assert as_script(json.dumps(SCRIPT))["title"] == "Last week overview"
    assert as_script(SCRIPT)["title"] == "Last week overview"


@pytest.mark.parametrize(
    "script",
    ["", "   ", "not json", "[]", {"title": "empty"}, None],
)
def test_a_script_without_sections_is_rejected(script):
    with pytest.raises(ValueError):
        as_script(script)


def test_generate_page_requires_project_settings():
    with pytest.raises(Exception):
        asyncio.get_event_loop().run_until_complete(generate_page(SCRIPT))


def test_generate_page_answers_with_the_report_and_its_doors(tmp_path):
    answer = asyncio.get_event_loop().run_until_complete(
        generate_page(SCRIPT, settings=settings_for(tmp_path))
    )

    assert answer.startswith("Report page ready: **Last week overview**")
    assert "- **print**" in answer
    assert "deterministic" in answer


def test_the_shorthand_of_the_animation_channel_is_accepted(tmp_path):
    store = project_store(settings_for(tmp_path))
    result = publish_page({"title": "Loop it", "steps": ["one", "two"]}, store)

    assert result["script"]["sections"][0]["kind"] == "steps"
    assert result["doors"]["chat"]["url"].endswith("/chat")
