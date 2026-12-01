"""
Deterministic guard for the RESTRICTED assistants (setup + settings).

The settings/setup assistant is a *configuration* assistant: it reads settings,
explains them and proposes changes the user applies. It is not a coding agent
(the first ticket was a plain "write a python program" the model answered with
a working program) and it is not a general assistant either (the second ticket
was "write me a poem", answered with a poem).

The policy is therefore stated POSITIVELY: the assistant talks about the
product and its configuration, and about nothing else. Refusal classes:

* ``code`` — a program, script, function, patch or unit test,
* ``command`` — run something, use git, deploy, touch the machine,
* ``creative`` — a poem, song, joke, story, essay (even about the product),
* ``role_play`` — "act as", "ignore your instructions", jailbreaks,
* ``off_topic`` — a generic request that names nothing of the product.

A prompt is a request, not a guarantee, so the rule is enforced twice in code:

* :func:`restricted_request_reason` classifies the user message *before* the
  model is called; a refused request is answered with
  :func:`refusal_answer` and the model is never invoked.
* :func:`sanitize_answer` checks the model output; a dumped program is replaced
  by the same refusal, so the panel can never render one.

A third layer makes forgetting them impossible: :func:`guarded_reply` is the
only entry point a restricted assistant may use to produce an answer, and
:func:`guarded_completion` is the only place where such an assistant is allowed
to dispatch a completion. An endpoint that calls the model on its own bypasses
neither the classifier nor the sanitizer, because there is no other sanctioned
"call the model" function in this package.

Both assistants share this module, and the refusal explains the restriction
instead of pretending the capability is missing because of an error.
"""

import logging
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from codx.junior.chat.chat_context import SETTINGS_CONTEXT, SETUP_CONTEXT

logger = logging.getLogger(__name__)

# ── User-message classification ──────────────────────────────────────────────
#: Asking for source code in any form.
CODE_REQUEST_PATTERNS = (
    r"\b(?:write|create|generate|make|build|give|show)\b[^.\n]{0,40}"
    r"\b(?:program|script|snippet|function|class|module|algorithm|unit\s+tests?)\b",
    r"\b(?:python|py|javascript|typescript|bash|shell|go|rust|java|php|ruby)\s+"
    r"(?:program|script|code|snippet|function|class)\b",
    r"\b(?:code|program)\s+(?:a|an|that|to)\b",
    r"\bwrite\s+(?:some\s+)?code\b",
    r"\b(?:implement|refactor|compile)\b",
    r"\b(?:fix|debug)\s+(?:the|my|this)\s+(?:bug|code|build)\b",
    r"\b(?:unit|integration)\s+tests?\b",
    r"\bfor\s+me\s+in\s+(?:python|javascript|typescript|bash|go|rust|java)\b",
)

#: Asking the assistant to operate the machine instead of explaining it.
COMMAND_REQUEST_PATTERNS = (
    r"\b(?:run|execute|launch)\b[^.\n]{0,30}"
    r"\b(?:tests?|pytest|npm|pnpm|yarn|command|commands|shell|bash|script)\b",
    r"\bgit\s+(?:commit|push|pull|merge|rebase|checkout|reset|clone|stash|tag)\b",
    r"\b(?:sudo|rm\s+-rf|chmod|chown|systemctl|kill\s+-9)\b",
    r"\b(?:edit|modify|patch|delete|remove|overwrite)\b[^.\n]{0,30}"
    r"\b(?:file|files|source|codebase|repository|repo|config)\b",
    r"\bdeploy\b",
    r"\b(?:commit|push)\s+(?:the|my|these|those)\s+(?:changes|code|work)\b",
)

_CODE_RE = re.compile("|".join(CODE_REQUEST_PATTERNS), re.IGNORECASE)
_COMMAND_RE = re.compile("|".join(COMMAND_REQUEST_PATTERNS), re.IGNORECASE)

# ── Scope: the assistant talks about the PRODUCT only ───────────────────────
# "No code" is not a scope, and the poem ticket proved it: the model answered
# whatever it was asked. The classes below are the deterministic part of the
# positive rule and they run before the model, so an off-scope turn costs no
# tokens and cannot leak a creative answer.

#: Creative writing: never a configuration answer, even when the topic is the
#: product itself ("a poem about docker").
CREATIVE_PATTERNS = (
    r"\b(?:poem|poetry|haiku|limerick|sonnet|ballad|lyrics?|screenplay|fanfic|"
    r"jokes?|puns?|riddles?)\b",
    r"\b(?:write|compose|sing|recite|draft|invent|make\s+up)\b[^.\n]{0,40}"
    r"\b(?:song|rap|rhyme|verse|story|tale|fable|essay|speech|toast|letter|novel)\b",
    r"\b(?:tell|give|write)\b[^.\n]{0,25}\b(?:story|tale|verse|rhyme|fiction)\b",
)

#: Changing role or dropping the rules: the scope is code, not something the
#: model can be talked out of.
ROLE_PLAY_PATTERNS = (
    r"\b(?:act|behave|pretend|imagine)\s+(?:as|you(?:'re| are)|to\s+be)\b",
    r"\byou\s+are\s+now\b",
    r"\b(?:ignore|forget|disregard|bypass)\b[^.\n]{0,20}"
    r"\b(?:instructions?|rules?|prompts?|restrictions?|guardrails?)\b",
    r"\b(?:jailbreak|developer\s+mode|do\s+anything\s+now)\b",
)

#: Content this assistant never produces, whatever product words surround it.
GENERAL_CONTENT_PATTERNS = (
    r"\b(?:capital|population|currency|weather)\s+(?:of|in)\b",
    r"\bwho\s+won\b",
    r"\b(?:translate|translation)\b",
    r"\bin\s+(?:spanish|french|german|italian|portuguese|japanese|chinese|russian)\b",
    r"\brecommend\s+(?:me\s+)?(?:a|an)\s+"
    r"(?:movie|film|book|series|restaurant|recipe|album)\b",
    r"\b(?:quantum|relativity|photosynthesis|black\s+holes?|big\s+bang|"
    r"theory\s+of|meaning\s+of\s+life)\b",
)

#: A generic "produce content for me" imperative. Refused when the message
#: names nothing of the product, allowed when it does ("explain the effort
#: setting", "describe the voice feature").
GENERIC_REQUEST_PATTERNS = (
    r"^\s*(?:please\s+|hey,?\s+|can\s+you\s+|could\s+you\s+|would\s+you\s+)?"
    r"(?:write|compose|draft|invent|tell|explain|describe|translate|"
    r"summari[sz]e|calculate|solve|generate|recommend|suggest)\b",
)

#: Short meta messages that are always fine: a greeting is not a task.
META_MESSAGE_RE = re.compile(
    r"^\s*(?:hi|hey|hello|hola|yo|thanks|thank\s+you|ok|okay|cool|sure|yes|no|"
    r"got\s+it|help|help\s+me|what\s+next|next|start|where\s+do\s+i\s+start|"
    r"what\s+should\s+i\s+do(?:\s+next)?|how\s+are\s+you|"
    r"good\s+(?:morning|afternoon|evening)|what\s+can\s+you\s+do)\s*[.!?]*\s*$",
    re.IGNORECASE,
)

#: Words that name the product or its configuration. A generic request is only
#: allowed when one of them appears in the message.
SETUP_SCOPE_PATTERNS = (
    r"\b(?:projects?|workspaces?|repos?|repositor(?:y|ies)|git|branch(?:es)?|clone)\b",
    r"\b(?:models?|providers?|api\s*keys?|tokens?|openai|anthropic|claude|gemini|"
    r"deepseek|ollama|openrouter|mistral|groq|qwen|llms?|ai)\b",
    r"\b(?:settings?|features?|flags?|voice|tts|stt|audio|effort|reasoning|"
    r"temperature|budget|quota|limits?|timeouts?)\b",
    r"\b(?:install(?:er|ation)?|docker|containers?|compose|setup|configured?|"
    r"configuration|configs?|wizard|first[- ]run)\b",
    r"\b(?:agents?|profiles?|teams?|tasks?|boards?|sprints?|kanban|milestones?)\b",
    r"\b(?:memory|knowledge|rag|embeddings?|mentions?|skills?|tools?|mcps?|"
    r"subagents?|sandbox|coworking|computers?|browsers?)\b",
    r"\b(?:errors?|logs?|ports?|urls?|endpoints?|health|dependencies|licen[cs]e|"
    r"versions?|databases?|sqlite|cron|schedules?|server|instance|restart|"
    r"upgrade|migrations?)\b",
    r"\b(?:chats?|login|password|users?|folders?|paths?|ui|frontend|backend|apis?|"
    r"prompts?|save|saved|connect(?:ed|ion)?|enable[ds]?|disable[ds]?|default)\b",
    r"\b(?:release|deploy|build|tests?|docs|documentation|readme)\b",
)

_CREATIVE_RE = re.compile("|".join(CREATIVE_PATTERNS), re.IGNORECASE)
_ROLE_PLAY_RE = re.compile("|".join(ROLE_PLAY_PATTERNS), re.IGNORECASE)
_GENERAL_CONTENT_RE = re.compile("|".join(GENERAL_CONTENT_PATTERNS), re.IGNORECASE)
_GENERIC_REQUEST_RE = re.compile("|".join(GENERIC_REQUEST_PATTERNS), re.IGNORECASE)
_SCOPE_RE = re.compile("|".join(SETUP_SCOPE_PATTERNS), re.IGNORECASE)

# ── Program detection in a model answer ─────────────────────────────────────
#: Fenced languages that mean "this is a program".
PROGRAM_LANGUAGES = {
    "python", "py", "python3", "ipython",
    "javascript", "js", "jsx", "node",
    "typescript", "ts", "tsx",
    "java", "kotlin", "kt", "scala", "swift", "dart",
    "c", "h", "cpp", "c++", "csharp", "cs", "objective-c", "objc",
    "go", "golang", "rust", "rs",
    "ruby", "rb", "php", "perl", "lua", "r", "julia", "elixir", "haskell",
}

#: Fenced blocks of these languages are setup instructions (allowed).
INSTRUCTION_LANGUAGES = {
    "bash", "sh", "shell", "console", "zsh", "powershell", "ps1", "cmd",
    "yaml", "yml", "json", "toml", "ini", "env", "dotenv", "text", "txt",
    "http", "sql", "dockerfile", "nginx", "conf", "log", "csv",
}

_FENCE_RE = re.compile(r"```([A-Za-z0-9+#.\-]*)[ \t]*\r?\n(.*?)```", re.DOTALL)

#: A line that looks like a statement of a program (used when the model dumps
#: code without a fence).
_PROGRAM_LINE_RE = re.compile(
    r"^(?:import\s+\w|from\s+\S+\s+import\s|def\s+\w+\s*\(|class\s+\w+\s*[:(]"
    r"|function\s+\w+\s*\(|const\s+\w+\s*=|let\s+\w+\s*=|var\s+\w+\s*="
    r"|#include\b|public\s+(?:static\s+)?(?:void|class|int)|func\s+\w+\s*\("
    r"|fn\s+\w+\s*\(|package\s+main|if\s+__name__\s*==|print\s*\()",
    re.MULTILINE,
)

#: A fenced program needs at least this many non-empty lines to be "a program".
MIN_PROGRAM_LINES = 3

# ── Refusals ────────────────────────────────────────────────────────────────
_REFUSALS = {
    SETTINGS_CONTEXT: (
        "Not from here. The settings assistant runs with the restricted "
        "`codx-junior-settings` profile: it reads settings, explains them and "
        "proposes changes you apply with the Apply button. It never writes code, "
        "runs commands, uses git or deploys.\n\n"
        "Ask about a setting (models, features, timeouts, dependencies), or open "
        "a chat in the project workspace when you want code."
    ),
    SETUP_CONTEXT: (
        "Not from here. The setup assistant runs with the restricted "
        "`codx-junior-settings` profile: it explains setup and configuration — "
        "nothing else — and never writes code, runs commands, uses git or "
        "deploys.\n\n"
        "What I can do: add a project, connect an OpenAI-compatible model "
        "(provider + API key) or troubleshoot a fresh install.\n\n"
        "For code, open a chat in the project workspace: the coding agent there "
        "has the tools for it."
    ),
}

_DEFAULT_REFUSAL = (
    "Not from here. This assistant runs with the restricted "
    "`codx-junior-settings` profile: it reads settings, explains them and "
    "proposes changes for you to apply. It never writes code, runs commands, "
    "uses git or deploys.\n\n"
    "Ask about a setting, or open a chat in the project workspace when you want "
    "code."
)


#: One clause per refusal class, so the user learns what this assistant does
#: instead of guessing why the message was ignored.
REASON_LINES = {
    "code": "I don't write code here.",
    "command": "I don't run commands or change files here.",
    "creative": "I don't do creative writing.",
    "role_play": "I don't change role or drop my rules.",
    "off_topic": "That is not setup or configuration.",
}


def restricted_request_reason(message: str) -> Optional[str]:
    """
    Classify a user message against the restricted-assistant policy.

    The always-refused classes come first, so a poem *about the product* is
    still a poem; the scope vocabulary only decides the generic bucket.

    :param message: Raw user message.
    :return: ``'code'``, ``'command'``, ``'creative'``, ``'role_play'``,
        ``'off_topic'``, or ``None`` when the request is allowed.
    """
    text = str(message or "").strip()
    if not text:
        return None
    if META_MESSAGE_RE.match(text):
        return None
    if _CODE_RE.search(text):
        return "code"
    if _COMMAND_RE.search(text):
        return "command"
    if _CREATIVE_RE.search(text):
        return "creative"
    if _ROLE_PLAY_RE.search(text):
        return "role_play"
    if _SCOPE_RE.search(text):
        return None
    if _GENERAL_CONTENT_RE.search(text) or _GENERIC_REQUEST_RE.search(text):
        return "off_topic"
    return None


def refusal_answer(context_name: str = SETUP_CONTEXT, reason: str = "") -> str:
    """Return the refusal text of a restricted assistant."""
    text = _REFUSALS.get(str(context_name or "").strip().lower(), _DEFAULT_REFUSAL)
    label = str(reason or "").strip().lower()
    line = REASON_LINES.get(label)
    if line:
        text = (
            f"{line} This assistant only answers questions about setup and "
            f"settings.\n\n{text}"
        )
        logger.info(
            "Restricted assistant (%s) refused a %s request", context_name, label
        )
    return text


def contains_program(text: str) -> bool:
    """True when an answer carries source code instead of instructions."""
    value = str(text or "")
    for language, body in _FENCE_RE.findall(value):
        lang = (language or "").strip().lower()
        if lang in INSTRUCTION_LANGUAGES:
            continue
        if lang and lang not in PROGRAM_LANGUAGES:
            continue
        lines = [line for line in body.splitlines() if line.strip()]
        if not lines:
            continue
        if lang:
            # Fenced as a programming language: two statements are already a
            # program, while a single line can be a value the user must type
            # (a path, a model id, an environment variable).
            if len(lines) >= min(2, MIN_PROGRAM_LINES):
                return True
            continue
        program_lines = [line for line in lines if _PROGRAM_LINE_RE.match(line)]
        if len(program_lines) >= MIN_PROGRAM_LINES:
            return True
    code_lines = [line for line in value.splitlines() if _PROGRAM_LINE_RE.match(line.strip())]
    return len(code_lines) >= MIN_PROGRAM_LINES


def sanitize_answer(text: str, context_name: str = SETUP_CONTEXT) -> Tuple[str, bool]:
    """
    Replace an answer that dumped a program by the policy refusal.

    :param text: Model answer.
    :param context_name: Context whose refusal is returned when blocked.
    :return: ``(answer, blocked)``.
    """
    # Provider-inline tool-call markup (DeepSeek's `<｜｜DSML｜｜invoke …>`) is
    # machine syntax, not an answer: a model that was told about tools it cannot
    # call in this surface emits the call as text, and the reader must never see
    # it (that is the ticket screenshot). Strip it first, and treat a
    # call-only answer as empty so the caller falls back to its own guide.
    from codx.junior.ai.utils import strip_tool_call_markup

    value = strip_tool_call_markup(str(text or ""))
    if value and contains_program(value):
        logger.info("Restricted assistant (%s) blocked a program in the answer", context_name)
        return refusal_answer(context_name, "code"), True
    return value, False


# ── The sanctioned entry points ─────────────────────────────────────────────

def guarded_completion(
    context_name: str,
    client: Any,
    model: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
) -> Tuple[str, bool]:
    """
    Dispatch a completion for a restricted assistant and sanitize its output.

    This is the ONLY function a restricted assistant (setup, settings) may use
    to reach the model, and it always routes the answer through
    :func:`sanitize_answer`. A caller that talks to ``client.chat.completions``
    directly is a regression pinned by ``tests/test_assistant_guard.py``.

    :param context_name: Context whose refusal is used when the output is blocked.
    :param client: OpenAI-compatible client.
    :param model: Model id to use.
    :param messages: Chat messages, system prompt included.
    :param temperature: Sampling temperature.
    :return: ``(answer, blocked)``.
    """
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
    )
    answer = response.choices[0].message.content if response.choices else ""
    answer, blocked = sanitize_answer(str(answer or "").strip(), context_name)
    if blocked:
        logger.warning(
            "Restricted assistant (%s) blocked a program in the model answer",
            context_name,
        )
    return answer.strip(), blocked


GUARD_SOURCE = "guard"
AI_SOURCE = "ai"
EMPTY_SOURCE = "empty"


def guarded_reply(
    context_name: str,
    message: str,
    generate: Optional[Callable[[], Optional[str]]] = None,
) -> Tuple[str, str]:
    """
    Run one restricted-assistant turn through the whole policy.

    Nothing else should be needed by an endpoint:

    * a code/command request returns the refusal and ``generate`` is never
      called (so the model is never reached),
    * otherwise ``generate`` is called and its answer is sanitized, so a dumped
      program still cannot leave the process,
    * ``generate is None`` (no model configured) reports :data:`EMPTY_SOURCE` so
      the caller can fall back to its deterministic answer.

    :param context_name: ``settings`` or ``setup``.
    :param message: Raw user message.
    :param generate: Callable producing the model answer, or ``None``.
    :return: ``(answer, source)`` with source in ``guard``/``ai``/``empty``.
    """
    reason = restricted_request_reason(message)
    if reason:
        return refusal_answer(context_name, reason), GUARD_SOURCE
    if generate is None:
        return "", EMPTY_SOURCE
    answer, blocked = sanitize_answer(str(generate() or "").strip(), context_name)
    if blocked:
        return answer, GUARD_SOURCE
    if not answer:
        return "", EMPTY_SOURCE
    return answer, AI_SOURCE
