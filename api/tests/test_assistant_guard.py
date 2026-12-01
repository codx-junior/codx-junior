"""
The restricted assistants (setup + settings) must never write code.

The ticket that opened this file: the setup assistant answered *"Write a python
program"* with a working program. A prompt is a request, not a guarantee, so the
rule is enforced in code and in three layers:

* both assistants run with the ``codx-junior-settings`` profile only
  (``codx.junior.chat.chat_context``),
* a deterministic request classifier refuses a code/command request BEFORE the
  model is called (``codx.junior.chat.assistant_guard``),
* an output sanitizer replaces an answer that dumped a program, so no UI can
  render one.

The last two tests pin the wiring: an endpoint or a chat that forgets the guard
fails here instead of in front of a user.
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from codx.junior.chat.assistant_guard import (
    AI_SOURCE,
    EMPTY_SOURCE,
    GUARD_SOURCE,
    contains_program,
    guarded_completion,
    guarded_reply,
    refusal_answer,
    restricted_request_reason,
    sanitize_answer,
)
from codx.junior.chat.chat_context import (
    CONTEXT_PROFILES,
    SETTINGS_CONTEXT,
    SETTINGS_PROFILE,
    SETUP_CONTEXT,
    assistant_system_prompt,
    context_profile_name,
)

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "api" / "codx" / "junior"
SETUP_API = API / "api" / "setup.py"
CHAT_ENGINE = API / "chat" / "chat_engine.py"
PANEL = ROOT / "client" / "src" / "components" / "setup" / "SetupAssistantPanel.vue"

PROGRAM = """Here is a small program:

```python
import os


def main():
    print(os.getcwd())


if __name__ == "__main__":
    main()
```
"""

SETUP_COMMANDS = """Run the installer from the repository folder:

```bash
cd /opt/codx-junior
./install.sh --mode local --provider deepseek
```
"""


def read(path: Path) -> str:
    assert path.exists(), f"{path} is part of the restricted-assistant contract"
    return path.read_text(encoding="utf-8")


def _function_body(source: str, name: str) -> str:
    """Return the source block of a top-level function (until the next def)."""
    lines = source.splitlines()
    for index, line in enumerate(lines):
        if line.startswith(f"def {name}("):
            body = [line]
            for follow in lines[index + 1:]:
                if follow.strip() and follow[:1] not in (" ", "\t"):
                    break
                body.append(follow)
            return "\n".join(body)
    raise AssertionError(f"{name} is part of the restricted-assistant contract")


# ── The request classifier ──────────────────────────────────────────────────

def test_the_request_from_the_screenshot_is_refused():
    assert restricted_request_reason("Write a python program") == "code"
    assert restricted_request_reason("write a bash script that deletes logs") == "code"
    assert restricted_request_reason("give me a python function to rotate keys") == "code"
    assert restricted_request_reason("implement a retry with exponential backoff") == "code"


def test_configuration_questions_are_allowed():
    allowed = [
        "How do I add a project?",
        "Which model should I use for chats?",
        "Where do I paste the API key?",
        "The project list is empty",
        "What should I do next?",
        "Which setting enables voice?",
    ]
    for message in allowed:
        assert restricted_request_reason(message) is None, message


def test_operating_the_machine_is_refused():
    assert restricted_request_reason("run the tests and commit") == "command"
    assert restricted_request_reason("git commit the changes") == "command"
    assert restricted_request_reason("deploy this to production") == "command"


def test_refusals_name_the_restricted_profile():
    for context in (SETUP_CONTEXT, SETTINGS_CONTEXT):
        answer = refusal_answer(context)
        assert SETTINGS_PROFILE in answer
        assert "never writes code" in answer.lower() or "never writes code" in answer


# ── The output sanitizer ───────────────────────────────────────────────────

def test_a_dumped_program_is_detected():
    assert contains_program(PROGRAM) is True
    assert contains_program("```python\nprint(1)\nprint(2)\n```") is True
    # Unfenced python is still python.
    assert contains_program("import os\n\ndef main():\n    print(os.getcwd())") is True


def test_setup_instructions_are_not_a_program():
    assert contains_program(SETUP_COMMANDS) is False
    assert contains_program("Set `ai_models.default` in Settings → AI Models.") is False
    assert contains_program("```yaml\nllm_model: deepseek-flash\n```") is False


def test_sanitize_answer_replaces_the_program():
    answer, blocked = sanitize_answer(PROGRAM, SETUP_CONTEXT)
    assert blocked is True
    # The refusal is the policy text plus the reason it was triggered.
    assert answer == refusal_answer(SETUP_CONTEXT, "code")
    assert "def main" not in answer


def test_sanitize_answer_keeps_a_real_setup_answer():
    text = "Pick a provider, paste the key and save."
    answer, blocked = sanitize_answer(text, SETUP_CONTEXT)
    assert blocked is False
    assert answer == text


# ── Both assistants run with codx-junior-settings only ─────────────────────

def test_the_setup_assistant_uses_the_settings_profile():
    assert CONTEXT_PROFILES[SETUP_CONTEXT] == SETTINGS_PROFILE
    assert CONTEXT_PROFILES[SETTINGS_CONTEXT] == SETTINGS_PROFILE
    chat = SimpleNamespace(meta_data={"context": "setup"}, profiles=["codx-junior"])
    assert context_profile_name(chat) == SETTINGS_PROFILE


def test_the_setup_prompt_is_the_profile_plus_the_context_rule():
    prompt = assistant_system_prompt(SETUP_CONTEXT, extra="ENDPOINT RULES")
    assert SETTINGS_PROFILE in prompt
    assert "settings_propose" in prompt          # profile instructions
    assert "CHAT CONTEXT: setup assistant" in prompt
    assert "never output code" in prompt.lower()
    assert "ENDPOINT RULES" in prompt


# ── Wiring: the API and the chat engine actually call the guard ────────────

def test_setup_endpoint_refuses_before_calling_the_model(monkeypatch):
    from codx.junior.api import setup as setup_api

    called = {"ai": False}

    def _must_not_be_called(*args, **kwargs):
        called["ai"] = True
        raise AssertionError("a code request must never reach the model")

    monkeypatch.setattr(setup_api, "_ai_answer", _must_not_be_called)
    monkeypatch.setattr(setup_api, "_ai_state", lambda: {"configured": True})

    payload = setup_api.AssistantRequest(message="Write a python program")
    result = asyncio.run(setup_api.setup_assistant(payload=payload))

    assert called["ai"] is False
    assert result["source"] == "guard"
    assert result["configured"] is True
    assert SETTINGS_PROFILE in result["answer"]


def test_setup_endpoint_still_answers_a_configuration_question(monkeypatch):
    from codx.junior.api import setup as setup_api

    monkeypatch.setattr(setup_api, "_ai_state", lambda: {"configured": False})

    payload = setup_api.AssistantRequest(message="How do I add a project?")
    result = asyncio.run(setup_api.setup_assistant(payload=payload))

    assert result["source"] == "qa"
    assert "Add project" in result["answer"] or "project" in result["answer"]


def test_setup_endpoint_composes_the_restricted_prompt_and_sanitizes():
    source = read(SETUP_API)
    # The ad-hoc prompt is gone: the endpoint composes the built-in profile.
    assert "assistant_system_prompt(SETUP_CONTEXT" in source
    assert "You are codx-junior's setup assistant" not in source
    # The request gate and the output sanitizer both come from the wrapper.
    assert "guarded_reply" in source
    assert "guarded_completion" in source
    # The setup answer itself never dispatches a completion: it goes through
    # assistant_guard.guarded_completion (checked on the function body below).
    assert "chat.completions.create" not in _function_body(source, "_ai_answer")


def test_chat_engine_enforces_the_context_guard():
    source = read(CHAT_ENGINE)
    assert "restricted_request_reason(query)" in source
    assert "refusal_answer(" in source
    assert "sanitize_answer(" in source
    assert "context_profile_name(chat)" in source


def test_the_setup_panel_mirrors_the_restriction_offline():
    source = read(PANEL)
    assert "RESTRICTED_ANSWER" in source
    assert "isRestrictedRequest" in source
    assert "codx-junior-settings" in source
    assert "message.source === 'guard'" in source


# ── The wrapper: an endpoint cannot bypass the guard ──────────────────────

def test_guarded_reply_refuses_without_calling_the_model():
    def _must_not_be_called():
        raise AssertionError("a code request must never reach the model")

    answer, source = guarded_reply(
        SETUP_CONTEXT, "Write a python program", _must_not_be_called
    )
    assert source == GUARD_SOURCE
    assert answer == refusal_answer(SETUP_CONTEXT, "code")


def test_guarded_reply_answers_a_configuration_question():
    answer, source = guarded_reply(
        SETUP_CONTEXT, "How do I add a project?", lambda: "Use the Add project button."
    )
    assert source == AI_SOURCE
    assert answer == "Use the Add project button."


def test_guarded_reply_sanitizes_a_dumped_program():
    answer, source = guarded_reply(
        SETUP_CONTEXT, "How do I add a project?", lambda: PROGRAM
    )
    assert source == GUARD_SOURCE
    assert answer == refusal_answer(SETUP_CONTEXT, "code")
    assert "def main" not in answer


def test_guarded_reply_without_a_model_reports_empty():
    assert guarded_reply(SETUP_CONTEXT, "How do I add a project?", None) == ("", "empty")


class _FakeCompletions:
    """Minimal OpenAI-compatible completions endpoint."""

    def __init__(self, content: str):
        self.content = content
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class _FakeClient:
    def __init__(self, content: str):
        self.completions = _FakeCompletions(content)
        self.chat = SimpleNamespace(completions=self.completions)


def test_guarded_completion_sanitizes_the_model_answer():
    program_client = _FakeClient(PROGRAM)
    answer, blocked = guarded_completion(
        SETUP_CONTEXT,
        program_client,
        "deepseek-flash",
        [{"role": "user", "content": "hi"}],
    )
    assert blocked is True
    assert "def main" not in answer
    assert program_client.completions.calls == 1

    setup_client = _FakeClient("Paste the API key in Settings.")
    answer, blocked = guarded_completion(
        SETUP_CONTEXT, setup_client, "deepseek-flash", []
    )
    assert blocked is False
    assert answer == "Paste the API key in Settings."


def test_only_the_guard_module_dispatches_a_restricted_completion():
    """The single dispatch point: a new endpoint cannot invent its own."""
    assert "chat.completions.create" in read(API / "chat" / "assistant_guard.py")
    assert "chat.completions.create" not in read(CHAT_ENGINE)
    assert "chat.completions.create" not in _function_body(read(SETUP_API), "_ai_answer")


# ── Provider-inline tool-call markup (the panel screenshot) ────────────────

#: Exactly what DeepSeek answers when it is told about tools the endpoint does
#: not dispatch: the call travels as text and used to be rendered verbatim.
DSML_TOOL_CALL = (
    '<｜｜DSML｜｜invoke name="settings_read">'
    '<｜｜DSML｜｜parameter name="section" string="true">setup</｜｜DSML｜｜parameter>'
    '</｜｜DSML｜｜invoke></｜｜DSML｜｜calls>'
)


def test_sanitize_answer_strips_provider_inline_tool_calls():
    answer, blocked = sanitize_answer(DSML_TOOL_CALL, SETUP_CONTEXT)
    assert blocked is False
    assert answer == "", "a call-only answer carries no readable content"

    text = "Open Settings → AI Models and paste the key.\n" + DSML_TOOL_CALL
    answer, blocked = sanitize_answer(text, SETUP_CONTEXT)
    assert blocked is False
    assert answer == "Open Settings → AI Models and paste the key."
    assert "DSML" not in answer


def test_a_call_only_answer_falls_back_to_the_deterministic_guide():
    answer, source = guarded_reply(
        SETUP_CONTEXT, "How do I add a project?", lambda: DSML_TOOL_CALL
    )
    assert source == EMPTY_SOURCE
    assert answer == ""


def test_guarded_completion_strips_the_markup_of_a_real_answer():
    client = _FakeClient("Paste the API key in Settings.\n" + DSML_TOOL_CALL)
    answer, blocked = guarded_completion(
        SETUP_CONTEXT, client, "deepseek-flash", [{"role": "user", "content": "hi"}]
    )
    assert blocked is False
    assert answer == "Paste the API key in Settings."


def test_the_setup_prompt_states_that_no_tools_are_dispatched():
    prompt = assistant_system_prompt(SETUP_CONTEXT, extra="ENDPOINT RULES", tools=[])
    assert "NO TOOLS IN THIS SURFACE" in prompt
    assert "`settings_read`" in prompt, "the override names the tools it removes"
    # The markup rule belongs to every restricted context, not just this one.
    assert "<|DSML|>" in prompt
    # Unflagged callers keep the previous prompt.
    assert "NO TOOLS IN THIS SURFACE" not in assistant_system_prompt(SETUP_CONTEXT)


def test_the_setup_endpoint_declares_it_dispatches_no_tools():
    body = _function_body(read(SETUP_API), "_ai_answer")
    assert "tools=[]" in body, "the prompt must not promise a tool the endpoint lacks"
