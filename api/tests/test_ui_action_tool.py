"""Tests of the ``ui_action`` frontend-automation tool.

The tool never touches the DOM: it publishes ``codx-junior-ui-action`` on the
socket channel and the client applies it. These tests pin the contract the
client relies on — the event name, the payload shape, the destination
resolution and the "never claim it happened" reporting.
"""

from types import SimpleNamespace

import pytest

from codx.junior.tools import TOOLS
from codx.junior.tools.ui_tools import (
    UI_ACTION_EVENT,
    UI_ACTION_TOOL_JSON,
    resolve_destination,
    ui_action,
    ui_map,
)

def collector():
    """Return ``(payloads, emitter)``: the list the tool publishes into."""
    payloads = []
    return payloads, payloads.append


@pytest.fixture
def settings(tmp_path):
    return SimpleNamespace(codx_path=str(tmp_path / ".codx"))


def test_event_name_is_the_one_the_client_listens_to():
    # client/src/utils/uiAutomation.js -> UI_ACTION_EVENT
    assert UI_ACTION_EVENT == "codx-junior-ui-action"


def test_tool_json_is_registered_with_the_runtime():
    entry = next(
        tool for tool in TOOLS
        if tool["tool_json"]["function"]["name"] == "ui_action"
    )
    assert entry["tool_json"] is UI_ACTION_TOOL_JSON
    # An action must always reach the screen: a cached result would report an
    # action that was never dispatched.
    assert entry["settings"]["cache"] is False
    assert entry["settings"]["dual_response"] is True
    assert entry["settings"]["scope"] == "global"
    assert "ui" in entry["tags"]


def test_navigate_resolves_an_alias_and_publishes_the_app_key(settings):
    payloads, emitter = collector()
    result = ui_action(
        "navigate",
        target="File Browser",
        reason="Open the explorer",
        emitter=emitter,
        chat_id="chat-42",
        settings=settings,
    )
    assert payloads, "the action was not published"
    payload = payloads[0]
    assert payload["action"] == "navigate"
    assert payload["kind"] == "app"
    assert payload["target"] == "file-explorer"
    assert payload["chat_id"] == "chat-42"
    assert payload["codx_path"] == settings.codx_path
    assert payload["reason"] == "Open the explorer"
    assert "Opening File Explorer" in result.user_response


def test_highlight_keeps_the_anchor_name_untouched(settings):
    payloads, emitter = collector()
    ui_action(
        "highlight",
        target="project-folder-icon",
        reason="The cubes icon marks a project folder",
        emitter=emitter,
        settings=settings,
    )
    payload = payloads[0]
    assert payload["action"] == "highlight"
    assert payload["target"] == "project-folder-icon"
    assert payload.get("kind") is None


def test_map_returns_the_catalogue_without_touching_the_ui(settings):
    payloads, emitter = collector()
    result = ui_action("map", emitter=emitter, settings=settings)
    assert payloads == [], "action='map' must not publish anything"
    assert "file-explorer" in result.llm_response
    assert "anchor_rules" in ui_map()


def test_navigate_accepts_an_absolute_path(settings):
    payloads, emitter = collector()
    ui_action("navigate", target="/my-project/files", emitter=emitter, settings=settings)
    assert payloads[0]["kind"] == "path"
    assert payloads[0]["target"] == "/my-project/files"


def test_unknown_destination_is_reported_and_nothing_is_published(settings):
    payloads, emitter = collector()
    result = ui_action("navigate", target="the moon", emitter=emitter, settings=settings)
    assert payloads == []
    assert "unknown destination" in result.user_response
    assert "file-explorer" in result.user_response


def test_unknown_action_is_refused(settings):
    payloads, emitter = collector()
    result = ui_action("teleport", target="anything", emitter=emitter, settings=settings)
    assert payloads == []
    assert "Unknown ui_action" in result.user_response


def test_element_actions_require_a_target(settings):
    payloads, emitter = collector()
    result = ui_action("click", target="", emitter=emitter, settings=settings)
    assert payloads == []
    assert "needs a target" in result.user_response


@pytest.mark.parametrize(
    "target,expected",
    [
        ("file-explorer", "file-explorer"),
        ("files", "file-explorer"),
        ("File Explorer", "file-explorer"),
        ("board", "tasks"),
        ("Repository", "git-view"),
        # The way a user phrases it in chat: "open global settings" must land on
        # the app key, not be rejected as an unknown destination.
        ("global settings", "global-settings"),
        ("Global Settings", "global-settings"),
        ("global-settings", "global-settings"),
        ("nope", None),
    ],
)
def test_resolve_destination(target, expected):
    assert resolve_destination(target) == expected


# ── Frontend feedback: the browser answers ──────────────────────────────────
# The tool is one-way per call. After applying an action the client emits
# `codx-junior-ui-action-result` with the outcome, the screen and the anchors
# that screen declares; `ui_feedback` keeps it and `ui_state`/`ui_map` read it.
from codx.junior.tools.ui_feedback import (  # noqa: E402
    MAX_RESULTS,
    UI_ACTION_RESULT_EVENT,
    last_ui_action_result,
    last_ui_action_results,
    learned_anchors,
    record_ui_action_result,
    reset_ui_feedback,
)
from codx.junior.tools.ui_tools import UI_STATE_TOOL_JSON, ui_state  # noqa: E402


@pytest.fixture(autouse=True)
def clean_ui_feedback():
    """Every test starts and ends with an empty feedback registry."""
    reset_ui_feedback()
    yield
    reset_ui_feedback()


def report(**overrides):
    payload = {
        "action": "highlight",
        "target": "project-folder-icon",
        "ok": True,
        "chat_id": "chat-1",
        "codx_path": "/proj/.codx",
        "screen": {"path": "/proj/files", "title": "Files"},
        "anchors": [{"name": "project-folder-icon", "label": "cubes", "tag": "i"}],
    }
    payload.update(overrides)
    return payload


def test_result_event_name_is_the_one_the_client_emits():
    # client/src/utils/uiAutomation.js -> UI_ACTION_RESULT_EVENT
    assert UI_ACTION_RESULT_EVENT == "codx-junior-ui-action-result"


def test_a_report_is_stored_and_read_back_by_chat():
    stored = record_ui_action_result(report())
    assert stored["ok"] is True
    last = last_ui_action_result("chat-1")
    assert last["target"] == "project-folder-icon"
    assert last["screen"]["path"] == "/proj/files"
    assert last["anchors"][0]["name"] == "project-folder-icon"
    # The report belongs to the chat that asked for the action.
    assert last_ui_action_result("chat-2") is None


def test_a_missed_target_is_recorded_as_such():
    record_ui_action_result(
        report(ok=False, missing=True, message='I could not find "ghost" on this screen')
    )
    last = last_ui_action_result("chat-1")
    assert last["ok"] is False
    assert last["missing"] is True
    assert "ghost" in last["message"]


def test_reports_are_bounded():
    for index in range(MAX_RESULTS + 5):
        record_ui_action_result(report(target=f"target-{index}"))
    kept = last_ui_action_results("chat-1", limit=100)
    assert len(kept) == MAX_RESULTS
    assert kept[-1]["target"] == f"target-{MAX_RESULTS + 4}"


def test_anchors_are_learned_per_project_and_ranked_by_use():
    record_ui_action_result(
        report(anchors=["project-folder-icon", "search-field"])
    )
    record_ui_action_result(report(anchors=[{"name": "project-folder-icon"}]))
    names = [anchor["name"] for anchor in learned_anchors("/proj/.codx")]
    assert names == ["project-folder-icon", "search-field"]
    # Another spelling of the path still sees the catalogue instead of guessing.
    assert [a["name"] for a in learned_anchors("/other/.codx")] == names


def test_map_publishes_the_anchors_the_client_reported():
    record_ui_action_result(report())
    catalogue = ui_map("/proj/.codx")
    assert [anchor["name"] for anchor in catalogue["anchors"]] == ["project-folder-icon"]

    result = ui_action("map", settings=SimpleNamespace(codx_path="/proj/.codx"))
    assert "project-folder-icon" in result.llm_response
    assert "file-explorer" in result.llm_response, "the static catalogue is still there"


def test_ui_state_is_registered_with_the_runtime():
    entry = next(
        tool for tool in TOOLS
        if tool["tool_json"]["function"]["name"] == "ui_state"
    )
    assert entry["tool_json"] is UI_STATE_TOOL_JSON
    # The report is remote state: a cached answer would describe another screen.
    assert entry["settings"]["cache"] is False
    assert entry["settings"]["scope"] == "global"


def test_ui_state_explains_an_empty_report():
    result = ui_state(chat_id="chat-1", settings=SimpleNamespace(codx_path="/proj/.codx"))
    assert "has not reported any ui_action yet" in result.user_response
    assert '"reported": false' in result.llm_response


def test_ui_state_reads_the_outcome_and_the_anchors():
    record_ui_action_result(
        report(ok=False, missing=True, target="ghost", message="I could not find ghost")
    )
    result = ui_state(chat_id="chat-1", settings=SimpleNamespace(codx_path="/proj/.codx"))
    assert "'ghost'" in result.user_response
    assert "not found" in result.user_response
    assert "project-folder-icon" in result.user_response
    assert '"reported": true' in result.llm_response