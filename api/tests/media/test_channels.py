"""Communication channels: one projection, several doors.

The registry is the piece that lets *one* stored asset answer five different
surfaces without being re-authored: the door resolves the profile, the caller
never picks the format. These tests pin the two properties that make that safe:

* the profile is derived from the asset (a chat bubble gets the still, a machine
  gets the script, an offline attendee gets the download), and
* the door is reachable over http, with the headers the surface needs.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import pytest

from codx.junior.api import media as media_api
from codx.junior.media import channels

PAGE_SCRIPT: Dict[str, Any] = {
    "title": "Last week in review",
    "subtitle": "Business overview of the project",
    "kicker": "Weekly report",
    "meta": [{"label": "Owner", "value": "codx-junior"}],
    "sections": [
        {
            "kind": "kpis",
            "title": "The week",
            "items": [
                {"label": "Delivered", "value": "191"},
                {"label": "Commits", "value": "66"},
            ],
        },
        {"kind": "steps", "items": ["Collect", "Explain", "Publish"]},
    ],
}


def page_asset(asset_id: str = "abc123") -> Dict[str, Any]:
    return {"asset_id": asset_id, "kind": "page", "mime": channels.PAGE_MIME}


def poster_asset(asset_id: str = "poster1") -> Dict[str, Any]:
    return {"asset_id": asset_id, "kind": "image", "mime": channels.POSTER_MIME}


# ─────────────────────────────────────────────────────────────────────────────
# The registry
# ─────────────────────────────────────────────────────────────────────────────


def test_doors_are_the_documented_set():
    assert channels.DOORS == ("chat", "poster", "print", "sealed", "data", "file")
    assert set(channels.DOOR_PURPOSES) == set(channels.DOORS)


def test_every_door_resolves_for_a_page():
    asset = page_asset()

    for door in channels.DOORS:
        profile = channels.resolve_channel(asset, door)

        assert profile.door == door
        assert profile.asset_id == "abc123"
        assert profile.mime
        assert profile.framing


def test_unknown_door_is_rejected_with_the_valid_ones():
    with pytest.raises(ValueError) as error:
        channels.resolve_channel(page_asset(), "email")

    message = str(error.value)
    assert "email" in message
    for door in channels.DOORS:
        assert door in message


def test_chat_door_uses_the_poster_and_links_to_the_live_document():
    profile = channels.resolve_channel(
        page_asset(), "chat", poster=poster_asset("card99")
    )

    # a chat bubble cannot run a page: it shows the still
    assert profile.kind == "image"
    assert profile.mime == channels.POSTER_MIME
    assert profile.framing == "img"
    # ... but the door is served from the page (the poster is rendered from the
    # page script), so the url carries the page id: a poster id would 404
    assert profile.asset_id == "abc123"
    assert profile.url == "/api/media/pages/abc123/chat"


def test_chat_door_without_a_poster_points_at_the_poster_door():
    profile = channels.resolve_channel(page_asset(), "chat")

    assert profile.framing == "link"
    assert profile.fallback == "poster"
    assert "render one" in profile.note


def test_print_door_carries_the_page_policy_and_never_downloads():
    profile = channels.resolve_channel(page_asset(), "print")

    assert profile.mime == channels.PAGE_MIME
    assert profile.framing == "iframe"
    assert profile.inline is True
    assert profile.headers["Content-Security-Policy"] == channels.PAGE_CSP
    assert profile.headers["X-Content-Type-Options"] == "nosniff"


def test_sealed_door_is_a_self_contained_download():
    profile = channels.resolve_channel(page_asset("abc123"), "sealed")

    assert profile.framing == "download"
    assert profile.disposition.startswith("attachment;")
    assert 'filename="cxj-abc123.html"' in profile.disposition
    assert profile.inline is False


def test_sealed_filename_keeps_the_hash_and_never_a_path():
    # a content hash is the id: it must survive verbatim, or two different
    # projections collide in the same download folder (slug lowercases and
    # truncates, which silently merges e808fe73... and e808fe74...)
    assert channels.sealed_filename(page_asset("e808fe73C0FFEE")) == (
        "cxj-e808fe73C0FFEE.html"
    )
    # a hostile id loses its separators and any "."/".." prefix
    name = channels.sealed_filename(page_asset("../../etc/passwd"))
    assert name == "cxj-etcpasswd.html"
    assert "/" not in name and "\\" not in name and not name.startswith(".")
    # an empty id still yields a usable filename
    assert channels.sealed_filename({"asset_id": ""}) == "cxj-report.html"


def test_data_door_is_json_and_only_for_assets_that_embed_a_script():
    page = channels.resolve_channel(page_asset(), "data")
    gif = channels.resolve_channel({"asset_id": "g1", "mime": "image/gif"}, "data")

    assert page.mime == "application/json"
    assert page.framing == "json"
    assert page.fallback is None
    # a gif has no script: the bytes are the data
    assert gif.fallback == "file"
    assert gif.disposition.startswith("attachment;")


def test_a_still_asset_is_its_own_poster():
    profile = channels.resolve_channel({"asset_id": "p1", "mime": "image/png"}, "poster")

    assert profile.asset_id == "p1"
    assert profile.note == "the asset is already a still"


def test_asset_kind_classifies_every_media_type():
    kinds = {
        "text/html; charset=utf-8": "page",
        "image/gif": "gif",
        "image/png": "image",
        "video/mp4": "video",
        "audio/mpeg": "audio",
        "application/json": "data",
        "application/octet-stream": "file",
    }

    for mime, expected in kinds.items():
        assert channels.asset_kind({"mime": mime}) == expected


def test_door_url_maps_the_file_door_to_the_asset_route():
    assert channels.door_url("a1", "print") == "/api/media/pages/a1/print"
    assert channels.door_url("a1", "file") == "/api/media/assets/a1"


def test_describe_channels_covers_every_door_in_order():
    doors = channels.describe_channels(page_asset(), poster=poster_asset())

    assert list(doors) == list(channels.DOORS)
    # the chat door describes the still but is addressed by the page
    assert doors["chat"]["kind"] == "image"
    assert doors["chat"]["asset_id"] == "abc123"
    assert doors["chat"]["url"] == "/api/media/pages/abc123/chat"
    assert doors["print"]["url"] == "/api/media/pages/abc123/print"
    assert doors["sealed"]["disposition"].startswith("attachment;")


def test_available_doors_skips_the_ones_that_need_a_fallback():
    doors = channels.available_doors(page_asset())

    assert "print" in doors
    assert "sealed" in doors
    assert "poster" not in doors


# ─────────────────────────────────────────────────────────────────────────────
# The http doors
# ─────────────────────────────────────────────────────────────────────────────


class _FakeSettings:
    def __init__(self, project_path: Path) -> None:
        self.abs_project_path = str(project_path)


class _FakeSession:
    """Minimal stand-in for CODXJuniorSession: only the settings path is used."""

    def __init__(self, project_path: Path) -> None:
        self.settings = _FakeSettings(project_path)


@pytest.fixture
def client(tmp_path):
    """TestClient of the media router with the project session overridden."""
    pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(media_api.router, prefix="/api")
    app.dependency_overrides[media_api.get_current_session] = lambda: _FakeSession(
        tmp_path
    )
    with TestClient(app) as test_client:
        test_client.project_dir = tmp_path
        yield test_client


@pytest.fixture
def page(client) -> Dict[str, Any]:
    """A stored page asset plus the doors the producer returned for it."""
    body = client.post("/api/media/pages", json=dict(PAGE_SCRIPT)).json()
    return body


def test_publishing_a_page_returns_every_door(client, page):
    doors = page["doors"]

    assert list(doors) == list(channels.DOORS)
    assert doors["print"]["url"] == f"/api/media/pages/{page['asset']['asset_id']}/print"
    assert doors["data"]["url"].endswith("/data")


def test_channels_endpoint_lists_the_doors(client):
    body = client.get("/api/media/channels").json()

    assert [door["door"] for door in body["doors"]] == list(channels.DOORS)
    assert body["doors"][0]["purpose"]


def test_print_door_serves_the_document_with_the_sandbox_policy(client, page):
    asset_id = page["asset"]["asset_id"]

    response = client.get(f"/api/media/pages/{asset_id}/print")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["x-cxj-door"] == "print"
    assert "sandbox" in response.headers["content-security-policy"]
    assert response.content.startswith(b"<!doctype html")


def test_sealed_door_is_an_attachment_named_after_the_asset(client, page):
    asset_id = page["asset"]["asset_id"]

    response = client.get(f"/api/media/pages/{asset_id}/sealed")

    assert response.status_code == 200
    assert response.headers["content-disposition"] == (
        f'attachment; filename="cxj-{asset_id}.html"'
    )


def test_chat_door_serves_the_poster_and_links_the_live_page(client, page):
    pytest.importorskip("PIL")
    asset_id = page["asset"]["asset_id"]

    response = client.get(f"/api/media/pages/{asset_id}/chat")

    assert response.status_code == 200
    assert response.headers["content-type"] == channels.POSTER_MIME
    assert response.headers["x-cxj-door"] == "chat"
    assert response.content.startswith(b"\x89PNG")
    assert f"</api/media/pages/{asset_id}>" in response.headers["link"]


def test_poster_door_is_deterministic_and_renders_from_the_script(client, page):
    pytest.importorskip("PIL")
    asset_id = page["asset"]["asset_id"]

    first = client.get(f"/api/media/pages/{asset_id}/poster")
    second = client.get(f"/api/media/pages/{asset_id}/poster")

    assert first.status_code == 200
    assert first.content == second.content
    assert first.content.startswith(b"\x89PNG")


def test_data_door_matches_the_script_alias(client, page):
    asset_id = page["asset"]["asset_id"]

    data = client.get(f"/api/media/pages/{asset_id}/data").json()
    alias = client.get(f"/api/media/pages/{asset_id}/script").json()

    assert data == alias
    assert data["title"] == PAGE_SCRIPT["title"]


def test_a_door_of_a_missing_asset_is_404(client):
    assert client.get("/api/media/pages/nope/print").status_code == 404
    assert client.get("/api/media/pages/nope/sealed").status_code == 404
