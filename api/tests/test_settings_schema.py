"""
Tests for the settings MODEL documentation (the ``settings_schema`` capability).

``settings_read`` returns the current values; the settings assistant also needs
the models behind them - the fields declared in the API files, with their type,
default and meaning - otherwise it invents field names and proposes values of
the wrong type. These tests pin that documentation and the wiring that puts it
in the hands of the ``codx-junior-settings`` profile.
"""

import json
import os
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from codx.junior import settings_assistant
from codx.junior.api import settings_assistant as settings_api
from codx.junior.chat import chat_context
from codx.junior.tools import settings_tools


def _fields(schema):
    return {field["name"]: field for field in schema["fields"]}


# ---------------------------------------------------------------------------
# The models come from the API files
# ---------------------------------------------------------------------------

def test_global_schema_documents_the_global_settings_model():
    schema = settings_assistant.settings_schema("global")

    assert schema["model"] == "GlobalSettings"
    # The model and its fields are reported with the API file that declares them.
    assert schema["source"].startswith("codx/junior/model/model.py:")
    fields = _fields(schema)
    assert "llm_model" in fields
    assert fields["llm_model"]["type"] == "str"
    assert fields["llm_model"]["source"].startswith("codx/junior/model/model.py:")
    # A documented field keeps its Field(description=...).
    assert "image generation" in fields["image_generation_model"]["description"].lower()


def test_project_schema_documents_the_project_settings_model():
    schema = settings_assistant.settings_schema("project")

    assert schema["model"] == "CODXJuniorSettings"
    assert schema["source"].startswith("codx/junior/settings.py:")
    assert "knowledge_search_type" in _fields(schema)


def test_nested_models_are_documented():
    """``ai_models`` is a List[AIModel]: its fields must be visible too."""
    schema = settings_assistant.settings_schema("global", section="ai_models")
    entry = schema["fields"][0]

    assert entry["model"] == "AIModel"
    assert entry["model_source"].startswith("codx/junior/model/ai_model.py:")
    nested = {field["name"]: field for field in entry["fields"]}
    assert nested["tool_timeout_seconds"]["type"] == "float (optional)"
    assert "tool execution" in nested["tool_timeout_seconds"]["description"]


def test_fields_documented_only_by_a_comment_keep_the_documentation():
    """Some fields have no ``description=``: the comment above them is the doc."""
    schema = settings_assistant.settings_schema("global")
    working_hours = _fields(schema)["working_hours"]

    # ``HumanWorkingHours`` documents its fields in the class docstring.
    nested = {field["name"]: field for field in working_hours["fields"]}
    assert "IANA zone" in nested["timezone"]["description"]


def test_schema_can_be_narrowed_to_a_section_and_a_path():
    by_section = settings_assistant.settings_schema("global", section="ai_models")
    assert [field["name"] for field in by_section["fields"]] == ["ai_models"]

    by_path = settings_assistant.settings_schema(
        "global", section="ai_models", path="tool_timeout_seconds"
    )
    assert by_path["fields"][0]["fields"][0]["name"] == "tool_timeout_seconds"

    whole_path = settings_assistant.settings_schema(
        "global", path="ai_providers.reasoning_effort"
    )
    assert whole_path["fields"][0]["fields"][0]["name"] == "reasoning_effort"


def test_unknown_section_and_path_are_reported_with_the_available_ones():
    unknown_section = settings_assistant.settings_schema("global", section="nope")
    assert "Unknown settings section" in unknown_section["error"]
    assert "llm_model" in unknown_section["available"]

    unknown_path = settings_assistant.settings_schema(
        "global", section="ai_models", path="nope"
    )
    assert "Unknown settings path" in unknown_path["error"]


# ---------------------------------------------------------------------------
# The tool the assistant calls
# ---------------------------------------------------------------------------

def test_the_tool_returns_the_field_documentation_as_json():
    result = settings_tools.settings_schema(scope="global", section="ai_models")

    payload = json.loads(result.llm_response)
    assert payload["model"] == "GlobalSettings"
    assert payload["fields"][0]["model"] == "AIModel"
    assert "field documentation" in result.user_response.lower()


def test_the_tool_refuses_the_project_model_without_a_project():
    result = settings_tools.settings_schema(scope="project", settings=None)

    assert "no project" in result.llm_response.lower()


def test_the_tool_json_states_it_is_read_only_documentation():
    tool_json = settings_tools.SETTINGS_SCHEMA_TOOL_JSON

    assert tool_json["function"]["name"] == "settings_schema"
    text = json.dumps(tool_json).lower()
    assert "read-only" in text
    assert "field documentation" in text


# ---------------------------------------------------------------------------
# Wiring: the settings assistant must actually receive the tool
# ---------------------------------------------------------------------------

def test_a_settings_chat_is_allowed_to_use_the_schema_tool():
    assert "settings_schema" in chat_context.SETTINGS_CONTEXT_TOOLS
    for context in (chat_context.SETTINGS_CONTEXT, chat_context.SETUP_CONTEXT):
        assert "settings_schema" in chat_context.CONTEXT_TOOLS[context]


def test_the_settings_profile_grants_the_schema_tool():
    import codx.junior as junior

    profile_path = os.path.join(
        os.path.dirname(os.path.abspath(junior.__file__)),
        "profiles",
        "codx-junior-settings",
        "codx-junior-settings.profile",
    )
    with open(profile_path, "r", encoding="utf-8") as handle:
        profile = json.load(handle)

    assert "settings_schema" in profile["tools"]
    instructions = chat_context.profile_instructions("codx-junior-settings")
    assert "settings_schema" in instructions
    assert "field documentation" in instructions.lower()


# ---------------------------------------------------------------------------
# The HTTP endpoint the settings panel renders the field help from
# ---------------------------------------------------------------------------

ADMIN = SimpleNamespace(username="admin", role="admin")
MEMBER = SimpleNamespace(username="bob", role="user")


def test_the_api_exposes_the_schema_of_the_global_settings():
    schema = settings_api.get_schema(user=ADMIN)

    assert schema["scope"] == "global"
    assert schema["model"] == "GlobalSettings"
    assert "llm_model" in _fields(schema)


def test_the_api_narrows_the_schema_to_a_section_and_a_path():
    schema = settings_api.get_schema(
        scope="global", section="ai_models", path="tool_timeout_seconds", user=ADMIN
    )

    assert [field["name"] for field in schema["fields"]] == ["ai_models"]
    assert [field["name"] for field in schema["fields"][0]["fields"]] == [
        "tool_timeout_seconds"
    ]


def test_an_unknown_section_is_a_404_that_lists_what_is_available():
    with pytest.raises(HTTPException) as error:
        settings_api.get_schema(section="nope", user=ADMIN)

    assert error.value.status_code == 404
    assert "ai_models" in error.value.detail["available"]


def test_global_schema_is_admin_only_but_the_project_schema_is_not():
    with pytest.raises(HTTPException) as error:
        settings_api.get_schema(user=MEMBER)
    assert error.value.status_code == 403

    schema = settings_api.get_schema(scope="project", user=MEMBER)
    assert schema["model"] == "CODXJuniorSettings"


def test_the_schema_route_is_registered_under_the_assistant_prefix():
    paths = {route.path for route in settings_api.router.routes}

    assert "/settings-assistant/schema" in paths


def _http_client():
    """A bare app that only mounts this router, with a fixed admin user."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from codx.junior.security.user_management import get_authenticated_user

    app = FastAPI()
    app.include_router(settings_api.router, prefix="/api")
    app.dependency_overrides[get_authenticated_user] = lambda: ADMIN
    return TestClient(app)


def test_GET_api_settings_assistant_schema_serves_the_field_help():
    response = _http_client().get(
        "/api/settings-assistant/schema",
        params={"scope": "global", "section": "ai_models"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["model"] == "GlobalSettings"
    assert payload["fields"][0]["model"] == "AIModel"
    assert payload["fields"][0]["fields"]


def test_GET_api_settings_assistant_schema_answers_404_with_the_available_sections():
    response = _http_client().get(
        "/api/settings-assistant/schema", params={"section": "nope"}
    )

    assert response.status_code == 404
    assert "ai_models" in response.json()["detail"]["available"]
