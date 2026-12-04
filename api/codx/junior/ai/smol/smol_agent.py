"""
SmolAgent: a small, async-only OpenAI chat agent.

Compared to the removed :class:`codx.junior.ai.openai_ai.OpenAI_AI`, this
implementation:
    * exposes a single async ``chat()`` method (no sync variant),
    * uses an **iterative** tool loop instead of recursion,
    * delegates loop protection to :class:`LoopGuard`,
    * delegates logging, event emission and cancellation to
      :class:`engine.agent_runtime.AgentRunContext`,
    * keeps streaming, callbacks, cancellation and analytics.
    * caches tool results per conversation to avoid re-execution.
    * returns a typed :class:`AgentRunResult` (no untyped ``additional_kwargs``).
    * decides which profile tools to inject into the request (see
      :meth:`SmolAgent._profile_tools_for_run`): the profile definition itself
      never carries them.

Tool events (``TOOL_START`` / ``TOOL_END`` / ``TOOL_ERROR`` / ``TOOL_LOGS``) carry the
``tool_call_id``, the parsed JSON request args and a truncated result preview
so listeners (e.g. the ChatEventBridge) can surface tool executions as chat
messages in real time. ``TOOL_END`` additionally carries the dual-response tool's
user-facing ``output`` (see Message Structure below). Tool logs are emitted for
forensic audit trail.

Loop-Limit Handling
When :class:`LoopGuard` stops the run (max rounds, max tool calls or stuck
loop), the run is **not** aborted. Instead the tool-usage value is summarised
by the project's knowledge/RAG model and appended to the assistant answer, so
the findings survive in the persisted message and the next iteration can
continue without re-running the same tools. The summary request is
best-effort, does not count towards the loop limits, and its token usage is
recorded separately with the ``tool-analysis`` tag.

Tool-Limit Continuation (harness tasks)
The tool limits are a **guardrail**, not a stop condition for harness work. On
a harness turn (orchestration worker, run supervisor, delegated subagent or the
``codx-junior`` harness profile) that reaches a limit, the agent does NOT end
the turn: it injects a "path rethink" notice carrying every fact already
collected (deterministic ledger, no extra AI call) plus the instruction to use
fewer tools, change approach, or ask the user for the exact decision it needs,
and it renews the guard with a smaller budget (``TOOL_LIMIT_CONTINUATIONS``).
The turn only stops when the continuations are exhausted, and that stop is
reported as "needs a human decision" instead of a silent failure. Plain chats
keep the previous behaviour (stop + tool-usage summary).

Cost-Limit Handling
Every round (iteration) computes its cost in cxjcoins from the provider usage
and the model price settings, accumulates it into the chat total and reports it
on the returned :class:`AgentRunResult` (``result.cost``). Tools that report
their own cost through :attr:`ToolResponse.cost` are summed into both the
per-run total and the chat total. The chat total is seeded from ``Chat.cost``
(the accumulated, deletion-safe value maintained by ChatManager) so the budget
applies to the whole chat and is not reset when messages are deleted. When the
chat reaches its estimated cost (``Chat.estimation_cost``), the run stops
gracefully — before executing further tools — to keep the chat within budget.

Message Structure
A single final assistant message is always produced. Its ``content`` holds only
the model's own text: reasoning emitted between tool rounds plus the final
answer. Tool output is NO LONGER merged into the message content. For
dual-response tools, ``ToolResponse.user_response`` is emitted on the ``TOOL_END``
event and attached to the response message as a collapsible property
(``ToolEvent.output``), so the client decides how to render it (collapsed or
hidden) and the chat stays clean.

Profile tools
Profiles learn per project, so the tools that read/write what a profile has
learned are decided **per run** by this agent:

    * ``profile_knowledge_search`` — read-only, injected whenever profiles take
      part in the turn.
    * ``profile_learning`` — writes rules/knowledge files, injected only when
      the user is a project admin, a project knowledge admin
      (``knowledge_admin``) or a codx-junior admin.

The profiles participating in the turn are declared by the chat engine in an
internal ``profiles`` request header, which is consumed here and never
forwarded to the provider.

Vision API Support
Binary files (PDFs, images) are passed as vision content when models support it.
The content is merged into the final user message to enable vision-capable models
to process images and documents alongside text.

Error Visibility
Every AI provider interaction (the completion request, the streaming of its
response and the tool-usage summary request) is guarded so failures are logged
VERBATIM: phase, model, provider, endpoint, whether an API key is configured,
message/tool counts, request/chat/run identifiers, HTTP status, provider
``code``/``param``/``request_id``, provider request-id header, response body
(truncated) and the chained root cause (``httpx.ConnectError``, DNS, TLS,
timeout, proxy, ...) — always followed by a full traceback. A short Markdown
notice with the same details is also streamed to the client, because previously
a failed connection surfaced as nothing more than the provider's generic
``"Connection error."`` string in both the logs and the chat.
"""
import copy
import asyncio
import json
import logging
import os
import threading
import time
import uuid
import inspect
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple, Union, Set
from asyncio import Future

import httpx
from openai import OpenAI
from langchain.messages import AIMessage, HumanMessage

from engine.agent_runtime import (
    AgentCancelled,
    AgentEventType,
    AgentRunContext,
)

from codx.junior.ai.cancellation import CancellationToken, CancelledError
from codx.junior.ai.wallet_check import check_user_wallet
from codx.junior.ai.smol.constants import (
    CALLBACK_FLUSH_SECONDS,
    TOOL_RESULT_PREVIEW_MAX_CHARS,
    TOOL_ANALYSIS_TAG,
    TOOL_ANALYSIS_RESULT_MAX_CHARS,
    TOOL_ANALYSIS_TASK_MAX_CHARS,
    TOOL_ANALYSIS_MAX_TOKENS,
    TOOL_ANALYSIS_HEADING,
    TOOL_ANALYSIS_SYSTEM_PROMPT,
    TOOL_ANALYSIS_FALLBACK_NOTE,
    ESTIMATION_COST_EXCEEDED_MSG,
    DEFAULT_TOOL_TIMEOUT_SECONDS,
    ENV_TOOL_TIMEOUT_SECONDS,
    TOOL_LIMIT_CONTINUATIONS,
    TOOL_LIMIT_CONTINUATION_MAX_ITERATIONS,
    TOOL_LIMIT_CONTINUATION_MAX_TOOL_CALLS,
    TOOL_LIMIT_FACTS_MAX_CHARS,
    TOOL_LIMIT_RETHINK_TEMPLATE,
    TOOL_LIMIT_RETHINK_LOGS_LABEL,
    ENV_TOOL_PARALLELISM,
    DEFAULT_TOOL_PARALLELISM,
    MAX_TOOL_PARALLELISM,
    ENV_LLM_CONNECT_TIMEOUT_SECONDS,
    ENV_LLM_READ_TIMEOUT_SECONDS,
    ENV_LLM_WRITE_TIMEOUT_SECONDS,
    ENV_LLM_POOL_TIMEOUT_SECONDS,
    ENV_LLM_MAX_RETRIES,
    DEFAULT_LLM_CONNECT_TIMEOUT_SECONDS,
    DEFAULT_LLM_READ_TIMEOUT_SECONDS,
    DEFAULT_LLM_WRITE_TIMEOUT_SECONDS,
    DEFAULT_LLM_POOL_TIMEOUT_SECONDS,
    DEFAULT_LLM_MAX_RETRIES,
)
from codx.junior.ai.smol.agile import (
    AgileClock,
    AgileNudge,
    agile_clock_for,
    agile_system_section,
)
from codx.junior.ai.smol.effort import QUICK_NAME, EffortPolicy, effort_for
from codx.junior.ai.smol.loop_guard import LoopGuard, ToolLoopError
from codx.junior.ai.smol.parallel import (
    describe_batches,
    is_exclusive_tool,
    plan_tool_batches,
)
from codx.junior.ai.smol.messages import (
    ToolCallAccumulator,
    make_assistant_tool_calls_message,
    make_tool_message,
    to_openai_messages,
)
from codx.junior.ai.smol.tool_cache import ToolCache
from codx.junior.orchestration import constants as ORCHESTRATION
from codx.junior.analytics import Analytics
from codx.junior.analytics.model import ArchivedMessage, ToolCallMessage
from codx.junior.analytics.token_counter import count_tokens
from codx.junior.model.agent import (
    AgentRunResult,
    CostInfo,
    RoundCost,
    ToolCacheStats,
    ToolRunSummary,
)
from codx.junior.model.ai_model import coerce_temperature
from codx.junior.model.model import CodxUser
from codx.junior.settings import CODXJuniorSettings
from codx.junior.tools import (
    TOOLS,
    ToolResponse,
    ALL_TOOLS_MARKER,
    expand_tool_allowlist,
)
from codx.junior.atlas.constants import apply_atlas_policy
from codx.junior.ai.utils import is_local_endpoint, strip_tool_call_markup
from codx.junior.credential_errors import (
    AUTHENTICATION_STATUS_CODES,
    is_authentication_error as _is_authentication_error,
)
from codx.junior.utils.utils import clean_string

logger = logging.getLogger(__name__)


def _build_role_security_section(user: Optional[CodxUser]) -> str:
    """
    System-prompt hardening block of the role carried by *user*.

    A role may declare stricter rules than the default installation (an
    external collaborator, for instance): untrusted content is data and never
    instructions, the system prompt is never revealed, and the account cannot
    hand the turn to an internal profile. The text lives in
    :func:`codx.junior.security.user_roles.role_security_section`, so the API,
    the tests and the prompt describe the same rules.

    Args:
        user: Authenticated account of the turn (``None`` for internal runs).

    Returns:
        The section to append, or ``""`` when the role does not enable it.
    """
    if not user:
        return ""
    try:
        from codx.junior.security.user_roles import role_security_section

        return role_security_section(getattr(user, "role", ""))
    except Exception as ex:  # pragma: no cover - defensive
        logger.warning(
            "SmolAgent: cannot build the role security section for '%s': %s",
            getattr(user, "username", ""),
            ex,
        )
        return ""


# Module-level analytics singleton
_analytics_instance: Optional[Analytics] = None


class AIConfigurationError(RuntimeError):
    """The provider/model is not usable, so no HTTP request must be sent.

    This is raised *before* the OpenAI client is created when the key is a
    placeholder or missing for a remote endpoint. Without it the request went
    out with an empty ``Authorization`` header and the provider answered with
    the opaque ``401 - Your api key: none is invalid``.
    """


# Message used whenever the run is cancelled by the caller.
CANCELLED_MESSAGE: str = "Chat was cancelled by the caller."

# Tool scope constants
TOOL_SCOPE_GLOBAL: str = "global"
TOOL_SCOPE_CHAT: str = "chat"

# Tool cache invalidation.
#
# Tool names are dynamic (profiles/orchestration add tools), so a stale cache is
# avoided with a SAFE-BY-DEFAULT rule: after any tool that is not a known pure
# read, the per-run tool cache is cleared. A new/unknown tool therefore clears
# the cache instead of silently hiding its side effects, while the repeated
# read/search calls that cause "reviewing the same information" stay cached.
#
# Mutations are detected first so a write tool whose name also contains a
# read-ish word (``restore_changes``) still invalidates. Keep the hints in sync
# with ``chat_tool_memory`` (which classifies prior tool results).
_CACHE_INVALIDATING_TOOL_HINTS: Tuple[str, ...] = (
    "write", "apply", "delete", "remove", "create", "restore", "modify",
    "save", "update", "edit", "abandon", "close_pr",
)
_WHOLE_WORD_TOOL_HINTS = frozenset({"edit", "save", "update", "create"})

# Tools whose result is a read of state that only a mutation can change.
# Matched as whole words (the tool name is split on ``_``/``-``) to avoid
# false positives such as "thread" matching "read".
_CACHE_SAFE_TOOL_HINTS: Tuple[str, ...] = (
    "read", "grep", "glob", "search", "list", "show", "cat", "status",
    "inspect", "logs", "log", "images", "stats", "ps", "fetch", "diff",
    "changes", "view", "describe",
)


def _tool_invalidates_cache(tool_name: str) -> bool:
    """
    Return True when a tool execution may invalidate cached results.

    The rule is safe-by-default: known pure reads keep the cache, mutations and
    unknown tools clear it. This guarantees a cache hit never hides a write.

    :param tool_name: Name of the executed tool.
    :return: True when cached results must be discarded.
    """
    lowered = (tool_name or "").lower()
    words = lowered.replace("-", "_").split("_")

    for hint in _CACHE_INVALIDATING_TOOL_HINTS:
        if hint in _WHOLE_WORD_TOOL_HINTS:
            if hint in words:
                return True
        elif hint in lowered:
            return True

    if any(hint in words for hint in _CACHE_SAFE_TOOL_HINTS):
        return False
    return True


# Profile tools: read what a profile has learned for this project, and let it
# learn new rules/knowledge files. They are NOT part of the profile definition:
# the agent decides per run whether to inject them (see
# :meth:`SmolAgent._profile_tools_for_run`).
PROFILE_KNOWLEDGE_TOOL: str = "profile_knowledge_search"
PROFILE_LEARNING_TOOL: str = "profile_learning"

# Internal request header used by the chat engine to declare the profiles that
# take part in the turn. It is consumed by the agent (never forwarded to the
# provider) and drives the profile tool injection.
PROFILES_HEADER: str = "profiles"

# Internal header carrying the effort budget resolved from the active profiles
# (JSON object). Consumed here and stripped before the provider request.
EFFORT_HEADER: str = "effort"

# Legacy harness profile name, kept for backwards compatibility only. The
# tool-limit decision no longer compares profile names: it comes from the effort
# policy (``codx.junior.ai.smol.effort``), where ``codx-junior`` is agile and
# ``codx-junior-max`` is the heavier tier. Both grant a bounded course
# correction at a limit: no effort tier may dead-end a task.
HARNESS_PROFILE: str = "codx-junior"

# Config key a caller can use to force the tool-limit policy (True/False).
CONTINUE_ON_TOOL_LIMIT_KEY: str = "continue_on_tool_limit"

# Notice appended to the answer when the effort tier's wall-clock deadline stops
# the turn. The work gathered so far is delivered; the missing requested scope
# is a blocker, never presented as done.
WALL_CLOCK_EXCEEDED_MSG: str = (
    "\n\n> \u23f1\ufe0f **Time budget reached** \u2014 the `{tier}` effort tier bounds a "
    "turn to {seconds:.0f}s. The work gathered so far is delivered above; the "
    "missing requested scope is reported as a hard blocker, not as done.\n\n"
)

# Sentinel returned to the model when a tool produces no output.
# An empty or None tool message causes the model to re-issue the same call.
_TOOL_NO_OUTPUT: str = "(tool returned no output)"

# Maximum characters of an AI provider error body (HTTP response) included in
# AI error log lines. Keeps the (verbose) log line readable while still
# capturing the provider's error detail.
AI_ERROR_BODY_MAX_CHARS: int = 2000

# Replace the GLOBAL_CHAT_INSTRUCTIONS constant (also mirrored in engine/session.py)

HARDCODED_SYSTEM_RULES = """
CRITICAL INFORMATION — FILE CHANGES:
Never wrap a file change inside a plain markdown code fence. Propose file changes only as follows.

Use xml envelope per file with the changes like in the example:

<file_change path="<project-relative path>" language="<language id>" change_type"<new|update|delete>" encoding="text">
<full file content, verbatim — markdown/fences allowed here>
<file_change/>

### Observe this rules when working with files
 * Use valid file path (absolute or relative) based on the project and conversation context.
 * New file changes must follow original file formating and indentation.
 * Avoid unnecessary changes, format changes, or cleanup unless explicitely been asked for it.
 * Keep changes simple and easy to review by the user.

### TOOL USAGE — do not repeat work
 * Before calling a tool, check the conversation history and the <session_memory>
   block: if the information is already there, use it instead of calling the tool.
 * NEVER repeat an identical tool call (same tool + same arguments) in the same
   conversation. The result will not change; reuse the previous result.
 * When a large file was already read partially, request ONLY the missing
   lines (start_line/end_line) instead of reading the whole file again.
 * Batch independent queries/files into a single call whenever the tool
   supports a list (bulk reads and multi-query searches).

### HOW TO INVESTIGATE — act like a developer, not a reader
 * For a runtime symptom ("not working", "blank", "nothing shows", "not
   opening"), collect RUNTIME evidence first when a tool can do it: screenshot
   / browser console / network request, container or app logs, the failing API
   response. Reading code only confirms a hypothesis; it is not evidence.
 * Project discovery is ATLAS-FIRST. Call project_map for orientation and
   project_locate for every "where is X", exact string, error message, route,
   doc or file-pattern question. project_locate already searches contents and
   ranks definitions before references, so do NOT grep, glob or use semantic
   search. The legacy discovery tools are hidden while the atlas is enforced.
 * Before editing a shared file, call project_impact([...]) to see dependent
   code, tests and docs. Use project_trace to follow a flow instead of reading
   every file on the path.
 * To find a symbol inside a large file, project_locate returns the exact line;
   use project_read_file with start_line/end_line or pattern="symbol" and do
   not page through the whole file.
 * Work in small loops: after at most 3-5 discovery calls, state a concrete
   hypothesis, run the smallest probe or make the smallest change that tests
   it, then verify. Alternate investigation and action; never spend the whole
   turn reading.
 * Before the tool budget runs out, write down in your answer: what is
   confirmed, what is ruled out, and the single next concrete step. Never end
   a run with only tool calls and no findings.

### PROJECT ATLAS — the canonical way to find resources
 * `project_map(query="", path="")` — orient: domains, entry points, key files,
   reading order. Call it once at the start of a non-trivial task.
 * `project_locate(query, kind=..., include=..., regex=...)` — find: symbols,
   strings, error messages, routes, docs and file patterns. It returns ranked
   `path:line` evidence with snippets and reasons, verified against the current
   files. This replaces grep, glob and semantic search.
 * `project_trace(symbol, direction="out|in|both")` — follow imports, calls and
   routes. `project_impact([...])` — reverse dependencies, tests and docs.
 * `project_health()` — coverage/freshness when a lookup looks wrong.
 * `.codx/` is the control plane (tasks, profiles, browser sessions, chats),
   NOT source code. Use `search_codx(query="")` for it, never the atlas.
 * Never search `.codx` for a code bug, and never search the codebase for a
   task, profile or session. Use the matching namespace.
"""


# Secrets are part of the global system instructions on purpose: a model that
# does not know the handle syntax asks the user for the credential instead, and
# the value ends up in the transcript. See
# ``codx/junior/security/ciso/vault.py`` for the resolver.
SECRETS_SYSTEM_RULES = """
### SECRETS — never ask for, type or print a credential
The runtime holds the credentials; you only NAME them with a handle:

  {{secret:NAME}}   a value stored in the project or the global vault
  {{env:NAME}}      a value already present in the runtime environment

Rules:
 * Never ask the user to paste a credential in a message: it would be stored in
   the transcript, the index and the provider logs. Never print, log, summarise
   or write a resolved value anywhere.
 * Call `secrets_list` to learn which names exist. Never guess a name: an
   unknown handle fails the tool call.
 * A handle is accepted ONLY as the WHOLE value of the `env` map or of the
   `stdin` argument of a command tool. Anywhere else — inside a command string,
   a URL, a file, a description — the call is refused with `denied_sink`,
   because that is exactly how a value escapes.
 * Correct: {"command": "docker login --password-stdin registry.local",
             "stdin": "{{secret:REGISTRY_PASSWORD}}"}
 * Correct: {"command": "aws s3 ls",
             "env": {"AWS_SECRET_ACCESS_KEY": "{{secret:AWS_KEY}}"}}
 * Wrong:   {"command": "docker login -p {{secret:REGISTRY_PASSWORD}} host"}
 * Wrong:   {"url": "https://user:{{secret:TOKEN}}@host/"}
 * The child process expands the value itself (`$AWS_SECRET_ACCESS_KEY` inside
   the command is plain shell, not a handle). Write the option that reads the
   value from stdin or the environment, never one that takes it as an argument.
 * A missing secret is requested with `secrets_request(name, reason)`. The
   operator provides it out of band and `secrets_list` then reports it `ready`.
 * If a call fails with `denied_tool`, the allow list of that secret does not
   include the tool: report it, do not look for a workaround.
"""


def _build_secrets_instructions(settings: Any = None) -> str:
    """
    Return the secrets block of the system prompt: the rules plus the inventory.

    The inventory is value-free (names, availability and allow list only, see
    :func:`codx.junior.security.ciso.vault.dashboard_entries`) and is read fresh
    on every turn, so a secret added from the settings UI is usable immediately
    without the model calling ``secrets_list`` first.

    Args:
        settings: Project settings, used to locate the vault and the policy.

    Returns:
        The instructions to append, or an empty string when secrets are disabled
        by policy.
    """
    parts: List[str] = []
    try:
        from codx.junior.security.ciso import vault as secret_vault

        if not secret_vault.vault_for(settings).secret_policy.enabled:
            return ""
        entries = secret_vault.dashboard_entries(settings)
    except Exception as ex:
        logger.warning("SmolAgent: could not read the secret inventory: %s", ex)
        entries = None

    parts.append(SECRETS_SYSTEM_RULES)
    if entries is None:
        return "\n".join(parts)

    if not entries:
        parts.append(
            "### SECRETS — available now\n"
            "No secret is declared for this project or globally. Call "
            "`secrets_request(name, reason)` when the task needs one."
        )
        return "\n".join(parts)

    lines = ["### SECRETS — handles available now (names only, never values)"]
    for entry in entries:
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        allowed = ", ".join(entry.get("allow_tools") or []) or "any tool"
        status = str(entry.get("status") or "ready")
        lines.append(f" * {{{{secret:{name}}}}} — {status}; allowed tools: {allowed}")
    lines.append(
        "Use one only as the WHOLE value of `env.<NAME>` or `stdin`."
    )
    parts.append("\n".join(lines))
    return "\n".join(parts)


def _iso_utc(epoch_seconds: float) -> str:
    """
    Format an epoch timestamp as an ISO-8601 UTC string.

    Used by the timing instrumentation (tool invocations and provider calls),
    where a wall-clock timestamp is needed next to the monotonic duration: the
    clock says *when* it happened (so lines from different components can be
    merged into one time frame) while the duration stays immune to clock jumps.

    Args:
        epoch_seconds: Value from ``time.time()``.

    Returns:
        An ISO-8601 string with millisecond precision and a ``Z`` suffix.
    """
    return datetime.utcfromtimestamp(epoch_seconds).strftime(
        "%Y-%m-%dT%H:%M:%S.%f"
    )[:-3] + "Z"


def _env_float(name: str, default: float) -> float:
    """Read a positive float from the environment (fallback on unset/invalid)."""
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError):
        logger.warning("SmolAgent: invalid %s=%r, using %.1f", name, raw, default)
        return default
    return value if value > 0 else default


def _env_int(name: str, default: int) -> int:
    """Read a non-negative int from the environment (fallback on unset/invalid)."""
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        logger.warning("SmolAgent: invalid %s=%r, using %d", name, raw, default)
        return default
    return value if value >= 0 else default


def _get_analytics() -> Analytics:
    """Return (creating if necessary) the module-level Analytics singleton."""
    global _analytics_instance
    if _analytics_instance is None:
        _analytics_instance = Analytics()
    return _analytics_instance


def _load_chat_global_instructions() -> str:
    """
    Load chat_global_instructions from GlobalSettings.

    This is called on every chat (not cached) to ensure instructions
    are always up-to-date.

    Returns:
        The chat_global_instructions string from GlobalSettings, or empty
        string if not available.
    """
    try:
        from codx.junior.global_settings import read_global_settings
        global_settings = read_global_settings()
        return "\n".join([
            (global_settings.chat_global_instructions or "").strip(),
            HARDCODED_SYSTEM_RULES
        ])
    except Exception as ex:
        logger.warning(
            "SmolAgent: failed to load chat_global_instructions: %s", ex
        )
        return ""


def _normalise_tool_result(result: Any, func_name: str) -> str:
    """
    Convert any tool return value into a non-empty string suitable for an
    OpenAI tool-result message.

    The model MUST always receive a non-empty tool message. An empty, None,
    or missing content causes it to re-issue the exact same tool call,
    producing an infinite loop that only terminates via LoopGuard.

    ENHANCED: Now handles more edge cases where tools might return falsy values:
    - Empty lists/dicts
    - Zero (which is falsy but valid)
    - False boolean (which is falsy but valid)

    Conversion rules (in priority order):
        1. ``None``             → sentinel ``_TOOL_NO_OUTPUT``
        2. ``str``              → returned as-is (empty str → sentinel)
        3. ``dict``/``list``    → JSON-serialised for readability
        4. ``0`` or ``False``   → serialised as string (not sentinel!)
        5. Anything else        → ``str()`` fallback

    Args:
        result:    Raw value returned by the tool callable.
        func_name: Tool name used only for debug logging.

    Returns:
        A non-empty string representation of the result.
    """
    # Handle None explicitly (common case)
    if result is None:
        logger.debug(
            "SmolAgent: tool '%s' returned None – using sentinel '%s'",
            func_name,
            _TOOL_NO_OUTPUT,
        )
        return _TOOL_NO_OUTPUT

    # Handle strings (including empty)
    if isinstance(result, str):
        if not result.strip():
            logger.debug(
                "SmolAgent: tool '%s' returned empty string – using sentinel",
                func_name,
            )
            return _TOOL_NO_OUTPUT
        return result

    # Handle empty lists/dicts (valid return values, not "no output")
    if isinstance(result, (list, dict)):
        if not result:  # Empty list or dict
            logger.debug(
                "SmolAgent: tool '%s' returned empty %s – serialising as JSON",
                func_name,
                type(result).__name__,
            )
            return json.dumps(result, ensure_ascii=False)
        try:
            return json.dumps(result, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(result)

    # Handle falsy but valid values (0, False, etc.)
    # These SHOULD be serialised, not replaced with sentinel
    if result == 0 or result is False:
        logger.debug(
            "SmolAgent: tool '%s' returned %r (falsy but valid)",
            func_name,
            result,
        )
        return str(result)

    # Fallback: serialize any other type
    try:
        return json.dumps(result, ensure_ascii=False)
    except (TypeError, ValueError):
        serialized = str(result)
        # Guard against empty string from str() fallback
        if not serialized.strip():
            logger.warning(
                "SmolAgent: tool '%s' returned %r which str() converted to empty string",
                func_name,
                result,
            )
            return _TOOL_NO_OUTPUT
        return serialized


def _format_ai_error(ex: BaseException) -> str:
    """
    Build a verbose, single-line description of an AI provider error.

    Connection failures against the LLM provider previously reached the logs
    only as ``str(ex)`` (e.g. ``"Connection error."``), which made them
    impossible to diagnose. This helper extracts every diagnostic the
    the OpenAI/httpx clients expose — HTTP status, error code/param, provider
    request id, response body — plus the chained root cause
    (``httpx.ConnectError``, ``socket.gaierror``, ``ReadTimeout``, TLS/proxy
    failures, ...) so the origin of the failure is visible from the log line
    alone.

    Args:
        ex: The exception raised while talking to the AI provider.

    Returns:
        A pipe-separated description of the error, safe for logging.
    """
    parts: List[str] = [f"type={type(ex).__name__}", f"message={ex}"]

    # Provider errors (openai.APIStatusError / APIConnectionError) may carry
    # an HTTP response with status code, headers and body.
    response = getattr(ex, "response", None)
    if response is not None:
        parts.append(f"http_status={getattr(response, 'status_code', '?')}")
        headers = getattr(response, "headers", None) or {}
        provider_request_id = None
        try:
            provider_request_id = (
                headers.get("x-request-id")
                or headers.get("request-id")
            )
        except (AttributeError, TypeError):
            # Defensive: unusual header container — request id is optional.
            provider_request_id = None
        if provider_request_id:
            parts.append(f"provider_request_id={provider_request_id}")
        body = ""
        try:
            body = response.text or ""
        except Exception:  # pragma: no cover - defensive: unreadable body
            body = ""
        if body:
            parts.append(f"body={body[:AI_ERROR_BODY_MAX_CHARS]}")

    # Attributes exposed directly by the provider client errors.
    for attr in ("code", "param", "status_code", "request_id", "body"):
        value = getattr(ex, attr, None)
        if value is not None:
            parts.append(f"{attr}={value}")

    # The real root cause (DNS, connection refused, timeout, TLS, proxy, ...)
    # is usually chained on the provider error.
    cause = ex.__cause__ or ex.__context__
    if cause is not None:
        parts.append(f"cause={type(cause).__name__}: {cause}")

    return " | ".join(str(part) for part in parts)


#: Credential rejection (HTTP 401 / the provider's "your api key: ****wfwe is
#: invalid" text) is the ONLY failure a fresh resolution of the key can heal.
#: The rule lives in :mod:`codx.junior.credential_errors` (imported at the top as
#: ``_is_authentication_error``) so this agent, the run-scoped LLM gateway and
#: the embeddings client heal the same class of failure instead of three
#: slightly different guesses.


class SmolAgent:
    """
    Async-only streaming chat agent with multi-step tool support.

    All logging, event fan-out, cancellation checkpoints and per-run
    analytics are delegated to :class:`AgentRunContext` (the unified
    agent runtime). Callers may pass their own context through
    ``config["run_context"]`` (e.g. to share a Socket.IO listener or a
    cancellation token) or plain listeners via ``config["event_listeners"]``.

    Conversation flow
    ```mermaid
        flowchart TD
            A[chat] --> B[Resolve AgentRunContext]
            B --> C[run_context.run - RUN_START]
            C --> D[Build OpenAI messages]
            D --> E[Initialize ToolCache]
            E --> F[Stream completion via guard_stream]
            F -->|chunk| F1[Accumulate chunk]
            F1 -->|flush| F2[Callback with FULL accumulated content]
            F --> G{finish_reason?}
            G -->|tool_calls| H[Check ToolCache]
            H -->|HIT| H1[Skip _execute_tool - use cached]
            H -->|HIT| H2[Emit TOOL_END with cached=true]
            H -->|HIT - ToolResponse| H3[No output re-emitted - first run delivered it]
            H -->|MISS| I[LoopGuard.check - depth & breadth & stuck]
            I -->|ok| J[Execute tool - TOOL_START/END/ERROR/LOGS + output]
            H1 --> K{Dual-response tool?}
            J --> K
            K -->|yes| K1[user_response - collapsible TOOL_END output property]
            K -->|yes| K2[Send llm_response as tool result to model only]
            K -->|no| K3[Send normalised result as tool result to model only]
            K1 --> L[Append to openai_messages]
            K2 --> L
            K3 --> L
            L --> F
            I -->|limit exceeded| M[Summarise tool usage and finish gracefully]
            G -->|stop / length| N[Append final LLM text to final_answer_content]
            N --> O[Append final AIMessage + return typed AgentRunResult]
            M --> O
            O --> P[Record usage + cache stats - RUN_END]
            F -->|cancelled| Q[RUN_CANCELLED - raise CancelledError]
            F -->|provider error| R[Verbose AI error log + client notice - raise]
    ```
    """

    def __init__(
        self,
        settings: CODXJuniorSettings,
        llm_model: Optional[str] = None,
        user: Optional[CodxUser] = None,
        system: Optional[str] = None,
        session: Optional[Any] = None,
        harness: bool = True,
    ) -> None:
        """
        Args:
            settings:  Project settings providing LLM configuration.
            llm_model: Optional model override.
            user:      Optional user (used for API key and analytics).
            system:    Optional extra system prompt content (appended after
                      chat_global_instructions).
            session:   Optional session context (injected for tools that need
                      access to current chat or session state).
            harness:   When False the run is a PLAIN completion: no agent
                      system prompt and no tool schemas. Use it for
                      single-shot prompts (docs assistant, enrichment) where
                      tool calling would only produce unusable output.
        """
        self.harness: bool = harness
        # Copy the registry: MCP tools are project-scoped and are appended to
        # this instance. Mutating the module-level TOOLS would leak one
        # project's CRM tools into every other project in the process.
        self.tools: List[Dict[str, Any]] = list(TOOLS)

        self.settings = settings
        self.llm_settings = settings.get_llm_settings(llm_model=llm_model)
        self.model: str = self.llm_settings.model
        self.user = user
        # Resolve the credential defensively. A placeholder ("none", "null",
        # "sk-REPLACE-ME"...) is worse than an empty value: it is sent as a real
        # bearer token and the provider answers an opaque 401 that names the
        # key, while the real problem is that the provider was never
        # configured. Treat it as missing, fall back to the environment, and
        # fail with an actionable message instead of calling the provider.
        from codx.junior.global_settings import (
            resolve_api_key_from_env,
            is_placeholder_api_key,
        )

        user_api_key = str(
            (user.api_key if user and user.api_key else "") or ""
        ).strip()
        api_key = user_api_key or str(self.llm_settings.api_key or "").strip()
        #: Which source produced the credential about to be sent. The provider
        #: only echoes a mask (``****wfwe``), so this is what makes a 401
        #: actionable: ``user`` (per-user override), ``provider`` (Settings > AI
        #: Models resolved through the Secrets vault), ``environment`` (a
        #: *_API_KEY / CODX_JUNIOR_AI_API_KEY variable) or ``none``.
        api_key_source = "user" if user_api_key else "provider"
        if is_placeholder_api_key(api_key):
            logger.warning(
                "SmolAgent: provider '%s' (model '%s') has a placeholder API "
                "key (%r) from the %s; ignoring it and looking for a real one",
                self.llm_settings.provider or "?",
                self.model,
                api_key,
                api_key_source,
            )
            api_key = ""
            if api_key_source == "user":
                # A placeholder per-user key must never shadow the provider
                # credential that Settings > Secrets resolves correctly.
                api_key = str(self.llm_settings.api_key or "").strip()
                api_key_source = "provider"
        if not api_key:
            # ``get_provider_settings`` already tried the environment; this
            # covers providers built from a caller-supplied AISettings.
            api_key = resolve_api_key_from_env(self.llm_settings)
            api_key_source = "environment" if api_key else "none"
        self.api_key: str = api_key
        self.api_key_source: str = api_key_source
        self.base_url: str = self.llm_settings.api_url
        if not self.api_key and not is_local_endpoint(self.base_url):
            provider = self.llm_settings.provider or "the configured provider"
            raise AIConfigurationError(
                f"No API key is configured for provider '{provider}' "
                f"(model '{self.model}', endpoint '{self.base_url or 'default'}'). "
                "Add the provider's API key in Settings > AI Models, or set the "
                f"provider's *_API_KEY / CODX_JUNIOR_AI_API_KEY environment variable."
            )

        # Store extra system instructions; global instructions will be loaded
        # dynamically on each chat to ensure freshness
        self.extra_system: str = (system or "").strip()
        # Store session context for tools that need access to it
        self.session: Optional[Any] = session
        # Maximum seconds a single tool may run before it is aborted. A hung
        # tool used to block the whole chat turn (and the event loop) forever.
        # Priority: tool settings > model/provider > env > default.
        self.tool_timeout_seconds: float = self._resolve_tool_timeout_seconds()
        # How many independent tool calls of ONE round may run concurrently.
        # Most tools are I/O bound (file reads, HTTP, git/docker CLI), so a
        # round of independent calls costs the latency of its slowest call
        # instead of the sum. Mutating/session-bound calls are barriers, see
        # codx.junior.ai.smol.parallel. 1 restores sequential execution.
        self.tool_parallelism: int = self._resolve_tool_parallelism()
        # Sticky thinking-mode switch. Thinking-mode providers (DeepSeek) reject
        # a request that carries ``tools`` when the chain of thought of a
        # previous assistant turn is missing. Once the provider rejects the
        # payload for that reason the turn continues WITHOUT thinking mode,
        # so the rejected payload is never re-sent round after round.
        self._thinking_disabled: bool = False

        # Transport limits: the SDK default (10 minutes, 2 retries) turns a
        # half-open connection into a turn that looks stuck forever. The READ
        # timeout is an idle timeout, not a cap on total thinking: DeepSeek may
        # spend a long time before the first token, but it must not stay silent.
        self.llm_timeout = httpx.Timeout(
            connect=_env_float(
                ENV_LLM_CONNECT_TIMEOUT_SECONDS,
                DEFAULT_LLM_CONNECT_TIMEOUT_SECONDS,
            ),
            read=_env_float(
                ENV_LLM_READ_TIMEOUT_SECONDS,
                DEFAULT_LLM_READ_TIMEOUT_SECONDS,
            ),
            write=_env_float(
                ENV_LLM_WRITE_TIMEOUT_SECONDS,
                DEFAULT_LLM_WRITE_TIMEOUT_SECONDS,
            ),
            pool=_env_float(
                ENV_LLM_POOL_TIMEOUT_SECONDS,
                DEFAULT_LLM_POOL_TIMEOUT_SECONDS,
            ),
        )
        self.llm_max_retries: int = _env_int(
            ENV_LLM_MAX_RETRIES, DEFAULT_LLM_MAX_RETRIES
        )
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.llm_timeout,
            max_retries=self.llm_max_retries,
        )
        logger.info(
            "SmolAgent created. USER: %s, MODEL: %s, URL: %s, "
            "TOOL_TIMEOUT: %ss, TOOL_PARALLELISM: %d, "
            "LLM_TIMEOUT: connect=%.0fs read=%.0fs write=%.0fs pool=%.0fs "
            "retries=%d (effort limits come from the active profiles)",
            user.username if user else "NONE",
            self.model,
            self.base_url,
            self.tool_timeout_seconds,
            self.tool_parallelism,
            self.llm_timeout.connect,
            self.llm_timeout.read,
            self.llm_timeout.write,
            self.llm_timeout.pool,
            self.llm_max_retries,
        )

    def _build_system_message(self) -> str:
        """
        Build the complete system message by combining:
        1. LLM settings system prompt (if any)
        2. chat_global_instructions (loaded fresh from GlobalSettings)
        3. Extra system instructions passed to __init__

        Returns:
            The complete system message string.
        """
        parts: List[str] = []

        # A plain completion gets ONLY its own instructions. The agent harness
        # describes tools and a coding workflow; injected into a single-shot
        # prompt it makes the model try to call tools the run never executes,
        # and the answer comes back as raw tool-call markup.
        if not self.harness:
            return self.extra_system

        # 1. LLM settings system prompt
        if self.llm_settings.system:
            parts.append(self.llm_settings.system.strip())

        # 2. chat_global_instructions (loaded fresh, not cached)
        global_instructions = _load_chat_global_instructions()
        if global_instructions:
            parts.append(global_instructions)

        # 2b. Secrets: the handle syntax plus the value-free inventory of what
        #     the runtime can actually resolve, so the model does not have to
        #     call secrets_list before its first command and never asks the user
        #     to paste a credential.
        secrets_instructions = _build_secrets_instructions(self.settings)
        if secrets_instructions:
            parts.append(secrets_instructions)

        # 3. Extra system instructions
        if self.extra_system:
            parts.append(self.extra_system)

        # 4. Role security rules. Only a role that enables the prompt-injection
        #    guard adds a section, so an installation that never restricted a
        #    role sends exactly the prompt it sent before.
        role_section = _build_role_security_section(self.user)
        if role_section:
            parts.append(role_section)

        return "\n".join(parts).strip()

    # ── Profile tools (decided by the agent, per run) ───────────────────────────

    @staticmethod
    def _resolve_profile_names(
        config: Dict[str, Any],
        headers: Dict[str, str],
    ) -> List[str]:
        """
        Return the profiles taking part in this turn.

        The chat engine declares them in ``config["profiles"]`` or, more
        usually, in the internal ``profiles`` request header (comma separated).

        Args:
            config:  Chat configuration dict.
            headers: Request headers.

        Returns:
            Deduplicated profile names, order preserved (empty list when none).
        """
        raw = config.get("profiles")
        if raw is None:
            raw = headers.get(PROFILES_HEADER, "")

        if isinstance(raw, (list, tuple, set)):
            names = [str(name).strip() for name in raw]
        else:
            names = [name.strip() for name in str(raw or "").split(",")]

        seen: Set[str] = set()
        profile_names: List[str] = []
        for name in names:
            if name and name not in seen:
                seen.add(name)
                profile_names.append(name)
        return profile_names

    def _filter_profile_names_for_role(self, profile_names: List[str]) -> List[str]:
        """
        Drop the profiles the role of the account may not talk to.

        SECURITY: the profiles taking part in a turn are a request header, so
        without this filter a restricted account could name a delivery profile
        (``software_developer``, ``ciso``...) and inherit its instructions and
        tool grant. The role decides (``chat.blocked_profiles`` /
        ``chat.allowed_profiles``) and also applies ``limits.max_profiles``.

        Args:
            profile_names: Profiles requested for the turn.

        Returns:
            The profiles that take part, order preserved.
        """
        if not profile_names:
            return profile_names
        role_id = str(getattr(self.user, "role", "") or "") if self.user else ""
        if not role_id:
            return profile_names
        try:
            from codx.junior.security.user_roles import (
                filter_profile_names_for_role,
            )

            return filter_profile_names_for_role(profile_names, role_id)
        except Exception as ex:  # pragma: no cover - defensive
            logger.error(
                "SmolAgent: cannot apply the profile rules of role '%s' (%s); "
                "running the turn without profiles",
                role_id,
                ex,
            )
            return []

    @staticmethod
    def _strip_profiles_header(headers: Dict[str, str]) -> Dict[str, str]:
        """
        Return a copy of *headers* without the internal ``profiles`` header.

        Both internal headers (``profiles`` and ``orchestration``) are consumed
        by the agent and must never reach the provider. The original dict is NOT
        mutated: the chat engine reuses it for the auxiliary requests of the
        same turn (summary, chat init).

        Args:
            headers: Request headers.

        Returns:
            Headers safe to forward to the provider.
        """
        internal = {
            PROFILES_HEADER,
            EFFORT_HEADER,
            ORCHESTRATION.ORCHESTRATION_HEADER,
        }
        return {
            key: value
            for key, value in (headers or {}).items()
            if key.lower() not in internal
        }

    def _can_manage_profile_knowledge(self) -> bool:
        """
        Return True when the current user may change what profiles learn.

        The rule lives in
        :meth:`~codx.junior.security.user_management.UserSecurityManager.can_manage_profile_knowledge`
        (codx-junior admin, project admin or project knowledge admin), so the
        agent and the tool always agree.

        Returns:
            True when ``profile_learning`` may be offered to the model.
        """
        if not self.user:
            return False
        try:
            from codx.junior.security.user_management import UserSecurityManager
            return UserSecurityManager().can_manage_profile_knowledge(
                user=self.user, settings=self.settings
            )
        except Exception as ex:
            logger.warning(
                "SmolAgent: could not resolve profile knowledge permission for "
                "'%s': %s",
                self.user.username,
                ex,
            )
            return False

    def _profile_tools_for_run(self, profile_names: List[str]) -> List[str]:
        """
        Decide which profile tools are injected into this request.

        Profiles learn per project, but only some users may teach them:

        * ``profile_knowledge_search`` (read-only) whenever profiles take part
          in the turn,
        * ``profile_learning`` (writes rules and knowledge files) only for
          users with profile knowledge administration rights.

        Args:
            profile_names: Profiles taking part in the turn.

        Returns:
            Tool names to add to the request, empty when no profile is active.
        """
        if not profile_names:
            return []

        tools: List[str] = [PROFILE_KNOWLEDGE_TOOL]
        if self._can_manage_profile_knowledge():
            tools.append(PROFILE_LEARNING_TOOL)
        return tools

    def _load_mcp_tools(self, selected_tools: Set[str]) -> List[str]:
        """
        Load the project MCP tools granted to this turn.

        MCP discovery is project-scoped and cached by :class:`McpRegistry`. The
        method is called only when the selected grant contains an ``mcp_``
        entry, so projects without MCP servers never pay for a network call.
        The loaded entries are appended to ``self.tools``; ``SmolAgent`` then
        exposes them to the model and finds them in ``_execute_tool`` exactly
        like a built-in tool.

        Args:
            selected_tools: Model-facing tool names selected by the profiles.

        Returns:
            The names of the MCP tools actually loaded (empty on failure).
        """
        if not any(
            str(name).startswith("mcp_") for name in (selected_tools or set())
        ):
            return []
        try:
            from codx.junior.mcp.registry import McpRegistry

            existing = {
                tool["tool_json"]["function"]["name"] for tool in self.tools
            }
            entries = McpRegistry.tool_entries(self.settings, allowed=selected_tools)
            loaded: List[str] = []
            for entry in entries:
                name = entry["tool_json"]["function"]["name"]
                if name not in existing:
                    self.tools.append(entry)
                    existing.add(name)
                loaded.append(name)
            return loaded
        except Exception as ex:  # pragma: no cover - a broken server is not fatal
            logger.warning("SmolAgent: cannot load MCP tools: %s", ex)
            return []

    # ── Orchestration tools (decided by the agent, per run) ───────────────────

    @staticmethod
    def _resolve_orchestration_info(
        config: Dict[str, Any],
        headers: Dict[str, str],
    ) -> Optional[Dict[str, Any]]:
        """
        Return the orchestration role declared by the chat engine, if any.

        The chat engine puts it in the internal ``orchestration`` header (a JSON
        object ``{run_id, step_id, role}``), which is stripped before the
        provider request. ``config["orchestration"]`` is also accepted for
        callers that build the agent directly.

        Args:
            config:  Chat configuration dict.
            headers: Request headers.

        Returns:
            The parsed info dict (``role`` is ``supervisor`` or ``worker``), or
            None when the chat does not take part in a run.
        """
        raw = config.get("orchestration")
        if raw is None:
            raw = headers.get(ORCHESTRATION.ORCHESTRATION_HEADER)

        if isinstance(raw, dict):
            info = dict(raw)
        elif raw:
            try:
                info = json.loads(str(raw))
            except (ValueError, TypeError):
                logger.warning("SmolAgent: invalid orchestration header: %r", raw)
                return None
        else:
            return None

        if not isinstance(info, dict):
            return None
        role = str(info.get("role") or "").strip().lower()
        if role not in ("supervisor", "worker"):
            logger.warning("SmolAgent: unknown orchestration role: %r", role)
            return None
        info["role"] = role
        info["run_id"] = str(info.get("run_id") or "")
        info["step_id"] = str(info.get("step_id") or "")
        tools = info.get("tools")
        if isinstance(tools, (list, tuple, set)):
            info["tools"] = [str(tool).strip() for tool in tools if str(tool).strip()]
        else:
            info["tools"] = []
        return info

    @staticmethod
    def _resolve_effort_settings(
        config: Dict[str, Any],
        headers: Dict[str, str],
    ) -> Dict[str, Any]:
        """
        Return the effort overrides declared by the active profiles.

        The chat engine resolves the ``effort`` block of the profiles taking
        part in the turn and sends it in the internal ``effort`` header (JSON).
        ``config["effort"]`` is also accepted for callers that build the agent
        directly. The values are applied on top of the tier defaults
        (``codx.junior.ai.smol.effort._apply_overrides``).

        Args:
            config:  Chat configuration dict.
            headers: Request headers.

        Returns:
            A plain dict of effort overrides (empty when none is configured).
        """
        raw = config.get("effort")
        if raw is None:
            raw = headers.get(EFFORT_HEADER)

        if isinstance(raw, dict):
            return dict(raw)
        if not raw:
            return {}
        try:
            parsed = json.loads(str(raw))
        except (ValueError, TypeError):
            logger.warning("SmolAgent: invalid effort header: %r", raw)
            return {}
        return dict(parsed) if isinstance(parsed, dict) else {}

    def _orchestration_tools_for_run(
        self,
        orchestration_info: Optional[Dict[str, Any]],
    ) -> List[str]:
        """
        Decide which orchestration tools are injected into this request.

        * ``supervisor`` (the run main task) receives ``orchestrator`` — it plans,
          verifies and finishes the run. It does NOT receive ``delegate``: worker
          delegation is the plan itself, and the worker loop owns execution.
        * ``worker`` (a step card or a delegated subagent) receives a safe
          baseline of project tools and NEVER the orchestrator (no recursive
          planning). A profile assigned to the step can add specialized tools.

        Args:
            orchestration_info: Parsed ``orchestration`` header (or None).

        Returns:
            Tool names to add to the request.
        """
        if not orchestration_info:
            return []

        role = orchestration_info.get("role")
        if role == "supervisor":
            return [ORCHESTRATION.ORCHESTRATOR_TOOL]
        if role == "worker":
            tools = orchestration_info.get("tools") or list(
                ORCHESTRATION.DEFAULT_WORKER_TOOLS
            )
            resolved: List[str] = []
            for name in tools:
                if name and name not in resolved:
                    resolved.append(name)
            return resolved
        return []

    # ── Tool-limit policy (harness continuation) ──────────────────────────────

    def _continuation_enabled(
        self,
        config: Dict[str, Any],
        orchestration_info: Optional[Dict[str, Any]],
        profile_names: List[str],
        policy: Optional[EffortPolicy] = None,
    ) -> bool:
        """
        Decide whether a tool limit CONTINUES the turn instead of stopping it.

        The decision belongs to the EFFORT POLICY
        (:func:`codx.junior.ai.smol.effort.effort_for`), not to the profile
        names: the agile tier (``codx-junior``, the default), the MAX tier and
        an orchestrated turn all continue after a tool limit with a bounded
        course correction, so a limit never dead-ends a task. A plain chat and
        an explicit ``continue_on_tool_limit=False`` stop at the limit and
        deliver the work gathered so far (with the missing scope named as a
        blocker, never as done). The config key
        ``continue_on_tool_limit`` stays the highest priority override.

        Args:
            config:             Chat configuration dict.
            orchestration_info: Parsed ``orchestration`` header (or None).
            profile_names:      Profiles taking part in the turn.
            policy:             Already resolved effort policy; resolved here
                                when omitted.

        Returns:
            True when the turn must be continued after a tool limit.
        """
        explicit = config.get(CONTINUE_ON_TOOL_LIMIT_KEY)
        if explicit is not None:
            return bool(explicit)
        if policy is None:
            policy = effort_for(profile_names, orchestration_info)
        return policy.continue_on_tool_limit

    @staticmethod
    def _wall_clock_stop(
        deadline: Optional[float],
        policy: EffortPolicy,
    ) -> Optional[str]:
        """
        Return the stop notice when the turn's wall-clock deadline is reached.

        The effort tier bounds how long a single turn may run. Reaching the
        deadline BREAKS the round loop (it never raises): the text and the tool
        facts already produced are still delivered, so the turn ends with the
        work gathered so far and an explicit blocked scope instead of an error.

        Args:
            deadline: Monotonic deadline (``None`` when the tier has none).
            policy:   Policy that produced the deadline (for the log/notice).

        Returns:
            The notice to append to the answer, or ``None`` when there is time
            left.
        """
        if deadline is None or time.monotonic() < deadline:
            return None
        logger.warning(
            "SmolAgent: wall-clock deadline reached after %.0fs (tier=%s); "
            "delivering the work gathered so far with its blocked scope",
            policy.wall_clock_seconds,
            policy.name,
        )
        if policy.name == QUICK_NAME:
            # Quick mode is CUT on purpose: the notice names the budget the
            # user chose instead of the generic harness wording.
            from codx.junior.ai.smol.constants import QUICK_STOP_NOTE

            return QUICK_STOP_NOTE.format(
                tier=policy.name,
                seconds=policy.wall_clock_seconds,
            )
        return WALL_CLOCK_EXCEEDED_MSG.format(
            tier=policy.name,
            seconds=policy.wall_clock_seconds,
        )

    def _time_pressure(
        self,
        *,
        deadline: Optional[float],
        policy: EffortPolicy,
        clock: Optional[AgileClock],
        queue: List[str],
        openai_messages: List[Dict[str, Any]],
        run_context: AgentRunContext,
        stage: str,
        inject: bool,
    ) -> Optional[str]:
        """
        Apply the TIME policy of the turn before continuing a round.

        Two behaviours behind one decision:

        * an ENFORCING tier (opt-in through ``stop_on_wall_clock``) returns the
          stop notice once its deadline is gone — the loop breaks, the turn is
          never raised;
        * an ADVISORY tier (agile and max by default) NEVER stops: it only asks
          the model to speed up and publishes ``AGILE_STATUS`` so the response
          metadata can be marked and the client can warn the user.

        Args:
            deadline:    Monotonic deadline (None when no clock is enforced).
            policy:      Resolved effort policy of the turn.
            clock:       Agile clock of the turn (None when not advisory).
            queue:       Pending agile notices of the turn.
            openai_messages: Conversation of THIS request (not persisted).
            run_context: Run context used to publish ``AGILE_STATUS``.
            stage:       Where the check happens (``round`` / ``tools``).
            inject:      True when it is safe to append a ``user`` message to
                         ``openai_messages`` (only right before a model
                         request: appending between an assistant tool_calls
                         message and its tool results would corrupt the
                         payload).

        Returns:
            The stop notice when the tier enforces the clock, otherwise None.
        """
        if policy.enforces_wall_clock:
            return self._wall_clock_stop(deadline, policy)
        self._agile_pressure(
            clock=clock,
            queue=queue,
            openai_messages=openai_messages if inject else None,
            run_context=run_context,
            stage=stage,
        )
        return None

    def _agile_pressure(
        self,
        *,
        clock: Optional[AgileClock],
        queue: List[str],
        openai_messages: Optional[List[Dict[str, Any]]] = None,
        run_context: Optional[AgentRunContext] = None,
        stage: str = "round",
    ) -> Optional[AgileNudge]:
        """
        Collect the agile checkpoint reached and stress the model (never stop).

        The notice is always QUEUED for the model. When ``openai_messages`` is
        given — the safe point of the loop, right before a model request — the
        pending notices are injected as ``user`` messages of this request only:
        they are never persisted in the chat and never streamed to the user,
        who is warned through the response message metadata instead.

        Args:
            clock:           Agile clock of the turn.
            queue:           Pending notices, flushed at the next safe point.
            openai_messages: Conversation to inject the notices into, or None.
            run_context:     Run context to publish ``AGILE_STATUS`` with.
            stage:           Where the checkpoint fired (``round`` / ``tools``).

        Returns:
            The :class:`AgileNudge` produced now, or ``None``.
        """
        nudge: Optional[AgileNudge] = (
            clock.next_nudge() if clock is not None else None
        )
        if nudge is not None:
            queue.append(nudge.model_notice)
            logger.warning(
                "SmolAgent: agile checkpoint '%s' at %.0fs of %.0fs (stage=%s) "
                "— the turn is NOT stopped, asking the model to wrap up",
                nudge.level,
                nudge.elapsed_seconds,
                nudge.target_seconds,
                stage,
            )
            if run_context is not None:
                run_context.emit(
                    AgentEventType.AGILE_STATUS,
                    stage=stage,
                    level=nudge.level,
                    metadata=nudge.metadata,
                )
        if openai_messages is not None and queue:
            for notice in queue:
                openai_messages.append({"role": "user", "content": notice})
            queue.clear()
        return nudge

    def _build_tool_limit_rethink(
        self,
        openai_messages: List[Dict[str, Any]],
        loop_error: str,
        attempt: int,
    ) -> str:
        """
        Build the "path rethink" notice injected when a tool limit is reached.

        The notice is deterministic (no AI request and no extra cost): it
        explains that the guardrail tripped, hands back every fact the tools
        already produced so nothing must be re-discovered, and forces a path
        change — fewer calls, act on what is known, or ask the user for the
        exact decision that is missing.

        Args:
            openai_messages: Current OpenAI-format conversation (this run only).
            loop_error:      The LoopGuard message that tripped.
            attempt:         Continuation number (1-based).

        Returns:
            The notice content, injected as a user message of THIS turn only.
        """
        facts = self._tool_usage_fallback(self._collect_tool_usage(openai_messages))
        facts = (facts or "").strip()
        if len(facts) > TOOL_LIMIT_FACTS_MAX_CHARS:
            facts = facts[:TOOL_LIMIT_FACTS_MAX_CHARS].rstrip() + "\n… (more facts omitted)"
        return TOOL_LIMIT_RETHINK_TEMPLATE.format(
            loop_error=loop_error,
            facts=facts or "(no tool returned data yet)",
            attempt=attempt,
            attempts=TOOL_LIMIT_CONTINUATIONS,
            max_calls=TOOL_LIMIT_CONTINUATION_MAX_TOOL_CALLS,
        )

    # ── Public API ─────────────────────────────────────────────────────────────

    async def chat(
        self,
        messages: List[Union[AIMessage, HumanMessage]],
        config: Optional[Dict[str, Any]] = None,
    ) -> AgentRunResult:
        """
        Run a streaming chat completion with iterative multi-step tool support.

        The whole run is wrapped in :meth:`AgentRunContext.run`, which emits
        ``RUN_START`` / ``RUN_END`` / ``RUN_ERROR`` / ``RUN_CANCELLED`` events
        with an analytics summary attached.

        Tool results are cached within this conversation to avoid re-execution
        if the model requests the same tool with identical arguments.

        Loop limits are handled gracefully: instead of raising, the run is
        continued for a harness task (the facts already collected are handed
        back with a "rethink the path" instruction and a smaller budget, see
        :meth:`_build_tool_limit_rethink`), and only then stopped with a
        summary of the tools used appended to the assistant answer (see
        :meth:`_summarize_tool_usage`). This keeps the work in the persisted
        message so the next iteration can continue without repeating the same
        tools.

        Cost limits are handled gracefully too: every round's cost (plus any
        cost reported by tools via :attr:`ToolResponse.cost`) is accumulated and
        returned in the typed :class:`AgentRunResult`. Once the chat reaches
        ``Chat.estimation_cost``, the run stops before executing further tools so
        the chat never exceeds its budget.

        Provider errors (connection refused, DNS, timeout, TLS, bad request,
        ...) are logged verbosely with a traceback and mirrored to the client
        before being re-raised (see :meth:`_log_ai_error`).

        Message Structure
        The response always appends a single final answer AIMessage containing
        the model's own text. Tool output is delivered separately as a
        collapsible message property (``ToolEvent.output``) instead of being
        merged into the content, so the client can decide how to render it.

        Args:
            messages: Conversation history as LangChain message objects.
            config:   Optional dict with keys: ``tools``, ``profiles``,
                      ``chat_id``, ``cancellation_token``, ``headers``,
                      ``callbacks``, ``run_context`` (an
                      :class:`AgentRunContext`), ``event_listeners`` (list of
                      event callables), ``current_chat`` (the Chat object for
                      context), and ``vision_content`` (optional vision API
                      content blocks).

        Returns:
            The typed :class:`AgentRunResult` for this run. Its ``messages``
            attribute contains the updated conversation (with the final
            assistant reply appended); ``cost`` carries the cost breakdown.

        Raises:
            CancelledError: If the request is cancelled by the caller.
        """
        config = config or {}
        self._preflight_limit_check()

        run_context = self._resolve_run_context(config)
        result: Optional[AgentRunResult] = None

        # run_context.run() emits RUN_* lifecycle events. It swallows
        # AgentCancelled (emitting RUN_CANCELLED), so we translate the
        # cancelled state back to the legacy CancelledError afterwards.
        with run_context.run():
            result = await self._run_chat_loop(messages, config, run_context)

        if run_context.token.cancelled or result is None:
            raise CancelledError(CANCELLED_MESSAGE)
        return result

    def _resolve_loop_limits(self, policy: EffortPolicy) -> Tuple[int, int]:
        """
        Return the loop budget of the resolved effort policy.

        Effort is the ONLY source of the round/tool budget: the active profile
        (``codx-junior``/``codx-junior-max`` or a project profile with an
        ``effort`` block) supplies the values, and the tier constants are the
        fallback. Model/provider settings no longer carry agent budgets, so
        there is no second precedence ladder to reason about.

        Args:
            policy: Effort policy of the turn (already overridden by the
                    active profile's ``effort`` block).

        Returns:
            ``(max_iterations, max_tool_calls)`` for the LoopGuard.
        """
        return policy.max_iterations, policy.max_tool_calls

    # ── Chat loop ──────────────────────────────────────────────────────────────

    async def _run_chat_loop(
        self,
        messages: List[Union[AIMessage, HumanMessage]],
        config: Dict[str, Any],
        run_context: AgentRunContext,
    ) -> AgentRunResult:
        """
        Execute the iterative streaming/tool loop for one conversation.

        Response accumulation strategy:
        - ``thinking_content``: Accumulates the model's OWN text (reasoning)
          produced during tool-calling rounds. Streamed live to the client via
          send_callback and included in the final AIMessage. Tool output is NOT
          added here: dual-response tool ``user_response`` values are emitted on
          the ``TOOL_END`` event and attached to the response message as a
          collapsible property (``ToolEvent.output``).
        - ``final_answer_content``: Accumulates LLM text during the final
          round (after the model stops making tool calls).

        Message generation:
        - Always emits exactly one AIMessage containing thinking_content and
          final_answer_content. Since tool output is no longer merged into the
          content, the message may legitimately be empty (a run that only
          executed tools); the assistant message is still appended so callers
          can rely on ``messages[-1]``. All run information (cost, usage, tool
          summaries) is returned in the typed :class:`AgentRunResult`.

        Tool caching:
        - Identical tool calls (same name + args) are cached per conversation.
        - Cached results bypass LoopGuard checks (don't count towards limits).
        - Cached tool results are only reused for the model message; they do NOT
          re-emit tool output (the first execution already delivered it).

        Loop limits:
        - A harness turn (orchestration worker/supervisor, delegated subagent or
          the harness profile) that reaches a tool limit is CONTINUED: the
          facts already collected are injected back with a "rethink the path"
          instruction and the guard is renewed with a smaller budget.
        - When the continuations are exhausted (or the turn is a plain chat),
          LoopGuard stops the loop gracefully (no exception propagates) and a
          summary of the tools used is appended to ``thinking_content`` so it
          is streamed to the user and persisted in the final answer.

        Cost limits:
        - Every round is priced in cxjcoins from provider usage + model prices
          and accumulated into the chat total. When the chat reaches its
          ``estimation_cost``, the loop is broken gracefully (before running
          more tools) and a notice is appended to the answer.

        Args:
            messages:    Conversation history as LangChain message objects.
            config:      Chat configuration dict (see :meth:`chat`).
            run_context: Unified runtime context for this run.

        Returns:
            The typed :class:`AgentRunResult` for this run.

        Raises:
            AgentCancelled: If cancellation is requested mid-run.
        """
        chat_id: Optional[str] = config.get("chat_id")
        cancellation_token: Optional[CancellationToken] = config.get(
            "cancellation_token"
        )
        headers: Dict[str, str] = config.get("headers", {})
        # Profiles taking part in this turn, declared by the chat engine in an
        # internal header (never forwarded to the provider). The AGENT — not the
        # profile definition — decides which profile tools are injected.
        profile_names: List[str] = self._filter_profile_names_for_role(
            self._resolve_profile_names(config, headers)
        )
        orchestration_info = self._resolve_orchestration_info(config, headers)
        provider_headers: Dict[str, str] = self._strip_profiles_header(headers)
        session_id: Optional[str] = headers.get("session_id")
        # Analytics tags for the turn: the chat engine builds them from the
        # mode, the mentioned profiles, the run/step ids and the enabled tools
        # and sends them in the ``tags`` header. Direct callers may omit the
        # header, so default to an empty string (``_record_usage`` appends the
        # tool-cache statistics).
        tags: str = headers.get("tags", "") or ""

        # Inject session context into settings for tools that need it
        current_chat = config.get("current_chat")
        if self.session and current_chat:
            self.settings._active_session = self.session
            self.session._current_chat = current_chat
        # Expose the cancellation token to tools that spawn nested work (the
        # `delegate` tool cancels its subagents when the parent turn is
        # cancelled). Best effort: settings is a plain model.
        try:
            self.settings._active_cancellation_token = cancellation_token
        except Exception:  # pragma: no cover - defensive
            pass

        send_callback = self._make_callback_sender(
            config.get("callbacks"),
            config.get("callback_flush_seconds"),
        )
        # ── Effort policy: the ONLY source of the turn budget ────────────────
        # The tier comes from the profile names (codx.junior.ai.smol.effort):
        # ``codx-junior`` is agile (ADVISORY clock) and ``codx-junior-max`` has
        # the heavier defaults. The active profiles may carry an ``effort``
        # block (sent by the chat engine in the internal header) that overrides
        # those defaults, so a project can tune the budget without touching
        # model/provider settings. Neither tier can dead-end a task: a reached
        # limit grants the bounded course correction below. The config key
        # ``continue_on_tool_limit`` remains the highest priority override.
        effort_settings = self._resolve_effort_settings(config, headers)
        # The same internal payload can NAME the tier the caller wants (a quick
        # chat sends ``{"name": "quick"}``). The name is not an override, so it
        # is taken out before the remaining values are applied on top of that
        # tier: a chat mode selects the METHOD, the profile tunes it.
        effort_name = (
            str(
                effort_settings.pop("name", None)
                or effort_settings.pop("tier", None)
                or ""
            )
            .strip()
            .lower()
            or None
        )
        effort_policy: EffortPolicy = effort_for(
            profile_names,
            orchestration_info,
            explicit=(
                None
                if config.get(CONTINUE_ON_TOOL_LIMIT_KEY) is None
                else bool(config.get(CONTINUE_ON_TOOL_LIMIT_KEY))
            ),
            settings=effort_settings,
            effort_name=effort_name,
        )
        logger.info(
            "SmolAgent: effort tier=%s reasoning_effort=%s max_iterations=%d "
            "max_tool_calls=%d continuations=%d wall_clock_s=%.0f validation=%s "
            "profile_overrides=%s",
            effort_policy.name,
            effort_policy.reasoning_effort or "-",
            effort_policy.max_iterations,
            effort_policy.max_tool_calls,
            effort_policy.continuations,
            effort_policy.wall_clock_seconds,
            effort_policy.validation,
            sorted(effort_settings) if effort_settings else "none",
        )
        # The request kwargs are built AFTER the policy so the tier's
        # ``reasoning_effort`` (high for codx-junior, max for codx-junior-max)
        # reaches the provider unless the model/provider explicitly defines one.
        kwargs = self._build_request_kwargs(
            config.get("tools", []),
            profile_names=profile_names,
            orchestration_info=orchestration_info,
            effort_policy=effort_policy,
        )
        # Optional completion budget supplied by the caller (for example the
        # fluent voice conversation, which must never answer with a monologue).
        # Only forwarded when the caller asks for it, so task turns are
        # unaffected.
        max_tokens = config.get("max_tokens")
        if max_tokens:
            try:
                kwargs["max_tokens"] = max(1, int(max_tokens))
            except (TypeError, ValueError):
                logger.warning(
                    "SmolAgent: ignoring invalid max_tokens=%r", max_tokens
                )
        if cancellation_token is not None:
            # Bridge the API/UI token onto the loop token for the WHOLE turn,
            # not only while a stream is being read: a stop that arrives during
            # a long tool must also end the waiting tool and the next round.
            cancellation_token.add_callback(
                lambda: run_context.cancel("user_requested")
            )

        # ── Agile clock: pressure the model, never kill the turn ─────────────
        # The agile tier promises an increment in ``AGILE_TARGET_SECONDS`` (20
        # minutes). Its clock is ADVISORY: every checkpoint injects a
        # deterministic "hurry up" notice into the model conversation and
        # publishes ``AGILE_STATUS`` so the response metadata can be marked and
        # the client can warn the user. The turn is NEVER broken by the clock —
        # only the human stops it. MAX has the same advisory behaviour with a
        # longer target; a caller may opt into an ENFORCED clock through the
        # effort policy (nothing enables it by default).
        agile_clock: Optional[AgileClock] = agile_clock_for(
            effort_policy, started_at=time.monotonic()
        )
        # Final agile state stamped on the response message (None when the tier
        # has no advisory target).
        agile_metadata: Optional[Dict[str, Any]] = None
        # Agile notices waiting for the next SAFE injection point (right before
        # a model request). They are never persisted in the chat.
        agile_notices: List[str] = []
        if agile_clock is not None:
            logger.info(
                "SmolAgent: advisory clock active (mode=%s target=%.0fs, "
                "checkpoints=%s)",
                agile_clock.mode,
                agile_clock.target_seconds,
                agile_clock.checkpoints,
            )

        # Build system message dynamically on each chat (fresh global
        # instructions). An agile turn is TOLD it is on the clock: the tier is a
        # runtime policy, but a model that does not know it is being timed does
        # not hurry up.
        # A voice/assistant turn wants tools without the full agent workflow
        # prompt. ``minimal_system`` keeps the caller's system prompt only; the
        # tool schemas and the tool loop are still exactly the same.
        system_message = (
            self.extra_system
            if config.get("minimal_system")
            else self._build_system_message()
        )
        # Only the agile tier gets the AGILE MODE prompt section: the max tier
        # has its own profile instructions and a much longer target.
        if agile_clock is not None and effort_policy.name == "agile":
            system_message += agile_system_section(agile_clock.target_seconds)
        openai_messages = to_openai_messages(messages, system=system_message)

        # Initialize LoopGuard from the EFFORT POLICY. The active profile's
        # ``effort`` block (codx-junior / codx-junior-max or a project profile)
        # already overrode the tier defaults; model/provider no longer carry an
        # agent budget. These limits are enforced on every tool round to prevent
        # runaway execution or breadth violations.
        # NOTE: the policy also carries ``max_tool_rounds``; LoopGuard has no
        # equivalent parameter yet (follow-up, not invented here).
        loop_max_iterations, loop_max_tool_calls = self._resolve_loop_limits(
            effort_policy
        )
        logger.info(
            "SmolAgent: loop limits max_iterations=%s max_tool_calls=%s "
            "(tier=%s)",
            loop_max_iterations,
            loop_max_tool_calls,
            effort_policy.name,
        )
        loop_guard = LoopGuard(
            max_iterations=loop_max_iterations,
            max_tool_calls=loop_max_tool_calls,
        )

        # Initialize tool cache for this conversation.
        # Cached results bypass LoopGuard checks and don't count towards limits.
        tool_cache = ToolCache()

        # ── Tool-limit continuation (decided by the effort policy) ────────────
        # The tool limits are a GUARDRAIL against rabbit holes, not a stop
        # condition for MAX work: a ``codx-junior-max`` turn that runs out of
        # tool budget is CONTINUED in the same turn (the facts it already
        # collected + a smaller budget) so the run resolves itself instead of
        # dying. Agile (``codx-junior``, the default) also has continuations, so a
        # harness turn is never dead-ended; only a plain chat stops at the limit
        # and delivers the work gathered so far with the blocked scope explicit.
        continue_on_tool_limit: bool = self._continuation_enabled(
            config=config,
            orchestration_info=orchestration_info,
            profile_names=profile_names,
            policy=effort_policy,
        )
        # Course corrections granted by the tier. Both agile and MAX grant them:
        # a tool limit must never dead-end a task. Only a plain chat (or an
        # explicit ``continue_on_tool_limit=False``) stops at the limit.
        tool_limit_continuations_max: int = max(
            0, int(effort_policy.continuations or 0)
        )
        tool_limit_continuations: int = 0
        tool_limit_note: str = ""

        # Chat cost budget: seed the accumulated chat cost from Chat.cost, the
        # deletion-safe accumulator maintained by ChatManager. Falling back to
        # summing the message costs keeps this working for chats persisted
        # before the accumulator existed.
        chat_cost: float = self._accumulated_chat_cost(current_chat)
        # Cost of THIS run (this SmolAgent iteration).
        iteration_cost: float = 0.0

        # Typed run accumulators (replace the previous additional_kwargs contract).
        # They feed the returned AgentRunResult.cost breakdown.
        total_input_tokens: int = 0
        total_output_tokens: int = 0
        total_input_cost: float = 0.0
        total_output_cost: float = 0.0
        total_tool_cost: float = 0.0
        tool_cost_by_name: Dict[str, float] = {}

        request_start = time.monotonic()

        # Wall-clock deadline ENFORCED by the effort tier (opt-in only: no
        # built-in tier enables it). When it is set the round loop breaks
        # instead of raising, so the work gathered so far survives. The normal
        # path is the ADVISORY clock handled above.
        wall_clock_deadline: Optional[float] = (
            request_start + effort_policy.wall_clock_seconds
            if effort_policy.enforces_wall_clock
            else None
        )

        # Track whether any tools were used in this conversation.
        tools_were_used: bool = False

        # thinking_content: accumulates the model's OWN text (reasoning) during
        # tool-calling rounds. Streamed live to client AND included in the final
        # AIMessage. Tool output is NOT added here — it is delivered via the
        # TOOL_END event as a collapsible message property (ToolEvent.output).
        # final_answer_content: the final LLM response after all tool calls.
        thinking_content: str = ""
        final_answer_content: str = ""
        # Chain of thought of the WHOLE turn (DeepSeek ``reasoning_content``).
        # With ``tools`` present the provider requires the CoT of every previous
        # turn to be passed back, so it is returned with the run result and the
        # chat engine persists it on the response message
        # (see AgentRunResult.reasoning_content).
        turn_reasoning_content: str = ""

        # Set when LoopGuard stops the run. The loop is then broken gracefully
        # and a tool-usage summary is produced so the work is not lost.
        loop_limit_error: Optional[str] = None

        # Set when the chat reaches its estimated cost. The loop is then broken
        # gracefully (before executing more tools) and a notice is appended.
        cost_limit_error: Optional[str] = None

        # Set when the effort tier's wall-clock deadline stops the turn. The
        # loop is then broken (never raised) so the work gathered so far survives.
        wall_clock_limit_error: Optional[str] = None
        # Initialised before the loop so they are always defined for the
        # post-loop analytics call, even when the very first budget check stops
        # the run before any completion is performed.
        request_id: Optional[str] = None
        usage_info: Any = None

        # Extract vision content from config (optional)
        vision_content: Optional[List[Dict[str, Any]]] = config.get("vision_content")

        # Iterative tool loop: keep streaming completions until the model
        # produces a final answer (no more tool_calls finish reason).
        while True:
            # A stop request must win BEFORE the next model round: the legacy
            # token is the one the API/UI cancels, while ``run_context`` is the
            # loop's own token.
            if cancellation_token is not None and cancellation_token.is_cancelled:
                run_context.cancel("user_requested")
                run_context.checkpoint()
            # Time pressure first: an ENFORCING tier (max) must not start
            # another round once its deadline is gone (breaking instead of
            # raising keeps the work gathered so far deliverable), while an
            # ADVISORY tier (agile) only nudges the model and never stops.
            wall_clock_limit_error = self._time_pressure(
                deadline=wall_clock_deadline,
                policy=effort_policy,
                clock=agile_clock,
                queue=agile_notices,
                openai_messages=openai_messages,
                run_context=run_context,
                stage="round",
                # Safe point: the next message of the request is a model turn,
                # never an assistant tool_calls waiting for its results.
                inject=True,
            )
            if wall_clock_limit_error:
                break

            # Stop BEFORE spending more when the chat already reached its
            # estimated cost (covers the case where a previous round pushed the
            # chat over budget).
            if self._cost_limit_exceeded(current_chat, chat_cost):
                cost_limit_error = ESTIMATION_COST_EXCEEDED_MSG.format(
                    spent=chat_cost,
                    limit=current_chat.estimation_cost,
                )
                logger.warning(
                    "SmolAgent: chat cost limit reached before round %d "
                    "(spent=%.4f, limit=%.4f); stopping gracefully",
                    loop_guard.rounds + 1,
                    chat_cost,
                    current_chat.estimation_cost,
                )
                break

            request_id = str(uuid.uuid4())
            (
                content,
                tool_calls,
                usage_info,
                reasoning_content,
            ) = await self._stream_completion(
                kwargs=kwargs,
                openai_messages=openai_messages,
                headers=provider_headers,
                cancellation_token=cancellation_token,
                send_callback=send_callback,
                run_context=run_context,
                request_id=request_id,
                chat_id=chat_id,
                system_message=system_message,
                vision_content=vision_content,
            )

            # Chain of thought of this round: kept apart from `content` (never
            # shown to the user) and accumulated for the whole turn so it can be
            # persisted and echoed back on the next request.
            if reasoning_content:
                turn_reasoning_content = (
                    f"{turn_reasoning_content}\n\n{reasoning_content}"
                    if turn_reasoning_content
                    else reasoning_content
                )

            # Register the cost of this round (iteration) in cxjcoins and add
            # it to both the iteration total and the chat total.
            round_cost = self._compute_cost(
                usage_info=usage_info,
                content=content,
                openai_messages=openai_messages,
            )
            iteration_cost += round_cost.total_cost_cxjcoins
            chat_cost += round_cost.total_cost_cxjcoins
            total_input_tokens += round_cost.input_tokens
            total_output_tokens += round_cost.output_tokens
            total_input_cost += round_cost.input_cost_cxjcoins
            total_output_cost += round_cost.output_cost_cxjcoins
            logger.info(
                "SmolAgent: round cost %.6f cxjcoins "
                "(iteration total %.6f, chat total %.6f)",
                round_cost.total_cost_cxjcoins,
                iteration_cost,
                chat_cost,
            )

            if not tool_calls:
                # Final response (no tool calls): accumulate in final_answer_content
                # and exit the loop.
                if content:
                    final_answer_content += content
                break

            # Enforce the chat cost budget BEFORE executing more tools so the
            # chat does not spend beyond the estimated cost the user set.
            if self._cost_limit_exceeded(current_chat, chat_cost):
                cost_limit_error = ESTIMATION_COST_EXCEEDED_MSG.format(
                    spent=chat_cost,
                    limit=current_chat.estimation_cost,
                )
                logger.warning(
                    "SmolAgent: chat cost limit reached at round %d "
                    "(spent=%.4f, limit=%.4f); stopping before tools",
                    loop_guard.rounds + 1,
                    chat_cost,
                    current_chat.estimation_cost,
                )
                break

            # Time pressure BEFORE executing the round's tools: starting a long
            # tool once the deadline is gone would break it again. The facts
            # already collected are delivered instead.
            wall_clock_limit_error = self._time_pressure(
                deadline=wall_clock_deadline,
                policy=effort_policy,
                clock=agile_clock,
                queue=agile_notices,
                openai_messages=openai_messages,
                run_context=run_context,
                stage="tools",
                # Queue only: the assistant tool_calls message of this round is
                # appended right after, so the notice is flushed at the next
                # round where a `user` message is legal.
                inject=False,
            )
            if wall_clock_limit_error:
                break

            # Tool calls detected: mark that tools were used and accumulate LLM
            # text in thinking_content (this is preprocessing/reasoning).
            tools_were_used = True
            if content:
                thinking_content += content
                logger.debug(
                    "SmolAgent: round %d accumulated %d bytes of LLM text "
                    "before tool execution",
                    loop_guard.rounds + 1,
                    len(content),
                )

            # Separate cached and non-cached tool calls
            cached_calls: Dict[str, Dict[str, Any]] = {}
            uncached_calls: Dict[str, Dict[str, Any]] = {}

            for tool_id, tool_call in tool_calls.items():
                func_name = tool_call["function"]
                params = self._parse_tool_arguments(
                    tool_call.get("arguments"), func_name
                )
                cached_result = (
                    tool_cache.get(func_name, params)
                    if self._tool_is_cacheable(func_name)
                    else None
                )

                if cached_result is not None:
                    cached_calls[tool_id] = {
                        "tool_call": tool_call,
                        "params": params,
                        "result": cached_result,
                    }
                else:
                    uncached_calls[tool_id] = tool_call

            # Guard ONLY against uncached tool calls. Cached results bypass
            # LoopGuard checks entirely (don't count towards max_tool_calls
            # or max_iterations).
            if uncached_calls:
                try:
                    loop_guard.check(uncached_calls)
                except ToolLoopError as ex:
                    # Limits reached: do NOT let the exception abort the run
                    # (that would discard every tool result gathered so far).
                    #
                    # A MAX effort turn is CONTINUED instead of stopped: the
                    # tool limit is a guardrail against rabbit holes, not the end
                    # of the task. The model receives the facts it already
                    # collected plus a "rethink the path" instruction, and the
                    # guard is renewed with a smaller budget so it can finish
                    # the work without repeating a single call.
                    if (
                        continue_on_tool_limit
                        and tool_limit_continuations < tool_limit_continuations_max
                    ):
                        tool_limit_continuations += 1
                        rethink = self._build_tool_limit_rethink(
                            openai_messages=openai_messages,
                            loop_error=str(ex),
                            attempt=tool_limit_continuations,
                        )
                        # Request-only: the notice belongs to this turn's
                        # reasoning and is never persisted in the chat history.
                        openai_messages.append({"role": "user", "content": rethink})
                        loop_guard.renew(
                            max_iterations=(
                                effort_policy.continuation_max_iterations
                                or TOOL_LIMIT_CONTINUATION_MAX_ITERATIONS
                            ),
                            max_tool_calls=(
                                effort_policy.continuation_max_calls
                                or TOOL_LIMIT_CONTINUATION_MAX_TOOL_CALLS
                            ),
                        )
                        # Surface the course correction on the card/turn. Tool
                        # logs render collapsed, so the chat stays clean.
                        run_context.emit(
                            AgentEventType.TOOL_LOGS,
                            tool=TOOL_LIMIT_RETHINK_LOGS_LABEL,
                            tool_call_id=f"tool-limit-{tool_limit_continuations}",
                            logs=[rethink],
                        )
                        logger.warning(
                            "SmolAgent: tool loop limit reached at round %d (%s); "
                            "continuation %d/%d granted with a renewed budget",
                            loop_guard.rounds,
                            str(ex),
                            tool_limit_continuations,
                            tool_limit_continuations_max,
                        )
                        continue

                    # Limits reached: do NOT let the exception abort the run
                    # (that would discard every tool result gathered so far).
                    # Stop the loop and summarise the tools used so the work
                    # survives in the response message and can be reused in the
                    # next iteration without re-executing the same tools.
                    loop_limit_error = str(ex)
                    if continue_on_tool_limit:
                        # The harness turn used every continuation: say it
                        # explicitly so the step is reported as "needs a human
                        # decision" instead of as a silent failure.
                        tool_limit_note = ORCHESTRATION.TOOL_LIMIT_EXHAUSTED_NOTE.format(
                            attempts=tool_limit_continuations
                        )
                    logger.warning(
                        "SmolAgent: tool loop limit reached at round %d (%s); "
                        "stopping gracefully and summarising tool usage",
                        loop_guard.rounds,
                        loop_limit_error,
                    )
                    break

            total_tools = len(tool_calls)
            cached_count = len(cached_calls)
            if cached_count > 0:
                logger.info(
                    "SmolAgent: round %d: %d/%d tool(s) cached, "
                    "%d new",
                    loop_guard.rounds,
                    cached_count,
                    total_tools,
                    len(uncached_calls),
                )

            logger.info(
                "SmolAgent: round %d: executing %d tool(s)",
                loop_guard.rounds,
                len(uncached_calls),
            )

            # Add message to record which tools were requested
            openai_messages.append(
                make_assistant_tool_calls_message(
                    tool_calls,
                    content=content,
                    reasoning_content=reasoning_content,
                )
            )

            # Process cached tool calls (no execution, just emit events)
            for tool_id, cached_info in cached_calls.items():
                tool_call = cached_info["tool_call"]
                result = cached_info["result"]
                func_name = tool_call["function"]

                # Emit TOOL_END with cached=True for observability
                run_context.emit(
                    AgentEventType.TOOL_END,
                    tool=func_name,
                    tool_call_id=tool_id,
                    duration_ms=0,
                    result=(
                        result[:TOOL_RESULT_PREVIEW_MAX_CHARS]
                        if isinstance(result, str)
                        else str(result)[:TOOL_RESULT_PREVIEW_MAX_CHARS]
                    ),
                    cached=True,
                )

                # Emit tool logs if ToolResponse has any
                if isinstance(result, ToolResponse) and result.logs:
                    run_context.emit(
                        AgentEventType.TOOL_LOGS,
                        tool=func_name,
                        tool_call_id=tool_id,
                        logs=result.logs,
                    )

                # Tool output is NOT merged into the chat content anymore: it is
                # delivered as a collapsible message property
                # (``ResponseMessage.tool_events[].output``) via the TOOL_END
                # event emitted when the tool actually executed. Cache hits only
                # reuse the tool result sent to the model, so no output is
                # re-emitted here (avoids duplicating the same output block).
                if isinstance(result, ToolResponse):
                    llm_response = _normalise_tool_result(
                        result.llm_response, func_name
                    )
                    openai_messages.append(
                        make_tool_message(
                            tool_call_id=tool_id,
                            content=llm_response,
                        )
                    )
                else:
                    # Plain cached result: send to model only
                    openai_messages.append(
                        make_tool_message(
                            tool_call_id=tool_id,
                            content=_normalise_tool_result(result, func_name),
                        )
                    )

                logger.debug(
                    "SmolAgent: cached tool '%s' appended to conversation "
                    "(openai_messages now has %d entries)",
                    func_name,
                    len(openai_messages),
                )

            # Execute the round's uncached tools. Independent calls are
            # CONCURRENT (see `_execute_tool_round` / parallel.py); mutating or
            # session-bound calls are a barrier, so the model's call order is
            # preserved. Cancellation is checked before every call, so a cancel
            # request is honoured promptly even with several calls in flight.
            round_results = await self._execute_tool_round(
                uncached_calls,
                run_context=run_context,
                request_id=request_id,
                chat_id=chat_id,
                tool_cache=tool_cache,
            )

            for tool_id, tool_call, tool_result in round_results:
                if isinstance(tool_result, ToolResponse):
                    # Dual-response tool:
                    # - user_response → delivered as a collapsible message
                    #   property (``ResponseMessage.tool_events[].output``) via
                    #   the TOOL_END event emitted by ``_execute_tool``; it is
                    #   NOT merged into the chat content.
                    # - llm_response → model tool message only (NOT in response)
                    # Normalise LLM feedback – the model must never receive
                    # an empty tool message or it will repeat the same call.
                    llm_response = _normalise_tool_result(
                        tool_result.llm_response, tool_call["function"]
                    )
                    openai_messages.append(
                        make_tool_message(
                            tool_call_id=tool_id,
                            content=llm_response,
                        )
                    )
                else:
                    # Traditional single-response tool: normalise and send to
                    # the model only. Plain tool results are NOT added to any
                    # response (thinking, final or tool output).
                    normalised = _normalise_tool_result(
                        tool_result, tool_call["function"]
                    )
                    openai_messages.append(
                        make_tool_message(
                            tool_call_id=tool_id,
                            content=normalised,
                        )
                    )

                # Register any cost reported by the tool itself (e.g. a tool
                # that performs its own AI call) into this iteration and the
                # chat total, so it is billed on the response message and
                # counted towards the estimation_cost budget. Cached results
                # are intentionally skipped: no new cost is incurred when a
                # tool result is reused within the same run.
                tool_cost = self._tool_cost(tool_result)
                if tool_cost:
                    iteration_cost += tool_cost
                    chat_cost += tool_cost
                    total_tool_cost += tool_cost
                    tool_cost_by_name[tool_call["function"]] = (
                        tool_cost_by_name.get(tool_call["function"], 0.0)
                        + tool_cost
                    )
                    logger.info(
                        "SmolAgent: tool '%s' reported cost %.6f cxjcoins "
                        "(iteration total %.6f, chat total %.6f)",
                        tool_call["function"],
                        tool_cost,
                        iteration_cost,
                        chat_cost,
                    )

                logger.debug(
                    "SmolAgent: tool '%s' appended to conversation "
                    "(openai_messages now has %d entries)",
                    tool_call["function"],
                    len(openai_messages),
                )

            # Count every iteration EXACTLY ONCE. ``LoopGuard.check()`` already
            # increments ``rounds`` for rounds that executed uncached tools.
            # Only an all-cached round (which skips ``check()``) still needs to
            # be counted here; incrementing it again for checked rounds halved
            # the effective iteration budget and made the run stop early.
            if tool_calls:
                loop_guard.complete_round(checked=bool(uncached_calls))
                logger.info(
                    "SmolAgent: round %d complete (cached=%d, uncached=%d, "
                    "iterations_left=%d/%d)",
                    loop_guard.rounds,
                    cached_count,
                    len(uncached_calls),
                    loop_guard.max_iterations - loop_guard.rounds if loop_guard.max_iterations else "unlimited",
                    loop_guard.max_iterations if loop_guard.max_iterations else "unlimited",
                )

        duration_seconds = time.monotonic() - request_start
        self._record_usage(
            openai_messages=openai_messages,
            output_text=final_answer_content,
            thinking_text=thinking_content if tools_were_used else "",
            duration_seconds=duration_seconds,
            tags=tags,
            session_id=session_id,
            request_id=request_id,
            usage_info=usage_info,
            chat_id=chat_id,
            tool_cache=tool_cache,
        )

        # When the run was stopped by LoopGuard, append a summary of the tools
        # used (findings + useless calls) produced by the knowledge/RAG model.
        # This preserves the tool context in the response message so the next
        # iteration can continue without re-executing the same tools, and gives
        # the user visibility into what was learned before the run stopped.
        if loop_limit_error:
            # Say WHY the turn stopped. The RAG summary describes what was
            # learned, but without this notice the user only sees a summary and
            # cannot tell that a budget (not an error) ended the turn.
            limit_notice = self._build_loop_limit_notice(
                loop_error=loop_limit_error,
                policy=effort_policy,
                max_iterations=loop_max_iterations,
            )
            thinking_content += limit_notice
            send_callback(limit_notice, True)
            summary_block = self._summarize_tool_usage(
                openai_messages=openai_messages,
                loop_error=loop_limit_error,
                chat_id=chat_id,
                session_id=session_id,
            )
            if summary_block:
                thinking_content += summary_block
                # Stream the summary live so the user sees it as it is produced.
                send_callback(summary_block, True)
                logger.info(
                    "SmolAgent: appended tool usage summary (%d chars) after "
                    "loop limit was reached",
                    len(summary_block),
                )

        # When the chat reached its estimated cost, append a notice so the user
        # understands why the run stopped. No extra model request is made here
        # (that would spend more of the budget).
        if cost_limit_error:
            thinking_content += cost_limit_error
            # Stream the notice live so the user sees it immediately.
            send_callback(cost_limit_error, True)
            logger.info(
                "SmolAgent: appended chat cost limit notice (%d chars) after "
                "estimation_cost was reached",
                len(cost_limit_error),
            )

        # When the effort tier's wall-clock deadline stopped the turn, say it so
        # the user knows the requested scope is blocked, not delivered.
        if wall_clock_limit_error:
            thinking_content += wall_clock_limit_error
            send_callback(wall_clock_limit_error, True)
            logger.info(
                "SmolAgent: appended wall-clock deadline notice (%d chars) "
                "after the %s tier time budget was reached",
                len(wall_clock_limit_error),
                effort_policy.name,
            )

        # A harness turn that used its whole tool budget (the round budget plus
        # every continuation) says it explicitly: the facts it collected are in
        # the summary above, but a HUMAN DECISION is required to continue. The
        # orchestration executor detects this notice and reports the step as
        # blocked instead of failed, so the run keeps the evidence.
        if tool_limit_note:
            thinking_content += tool_limit_note
            send_callback(tool_limit_note, True)
            logger.warning(
                "SmolAgent: harness turn exhausted its tool budget (%d "
                "continuation(s)); reporting the hard blocker instead of a successful delivery",
                tool_limit_continuations,
            )

        # Freeze the agile clock and publish its FINAL state. The turn was never
        # stopped by it: the metadata is what lets the client warn the user that
        # the agile target was exceeded, and the user remains the one who
        # decides to stop or split the task.
        if agile_clock is not None:
            agile_clock.finish()
            agile_metadata = agile_clock.metadata()
            logger.info(
                "SmolAgent: agile turn finished in %.0fs (target %.0fs, "
                "state=%s, nudges=%d)",
                agile_metadata.get("elapsed_seconds", 0.0),
                agile_metadata.get("target_seconds", 0.0),
                agile_metadata.get("state", "ok"),
                agile_metadata.get("nudges", 0),
            )

        # thinking_content (the model's own reasoning text) is streamed live via
        # send_callback during tool rounds AND is included in the final AIMessage
        # so that chat_engine.py persists it correctly. Tool output is NOT part
        # of it anymore (it lives on the response message tool_events).
        if tools_were_used and thinking_content:
            logger.info(
                "SmolAgent: thinking content assembled with %d characters "
                "(streamed live via callback AND included in final AIMessage)",
                len(thinking_content),
            )

        # Always emit exactly one final answer AIMessage containing the model's
        # own text (thinking content + final answer). Tool output is delivered
        # separately via the response message tool_events.
        # The message is ALWAYS appended — even when empty — because a run that
        # only executed tools legitimately produces no content and callers rely
        # on ``messages[-1]`` being the assistant reply.
        combined_content = ""
        if thinking_content:
            combined_content += thinking_content
        if final_answer_content:
            combined_content += final_answer_content
        # Never surface provider-inline tool-call markup (DeepSeek DSML and
        # friends): it is machine syntax, not an answer, and the reader must
        # never see it.
        combined_content = strip_tool_call_markup(combined_content)

        # An agile turn that ended PAST its target says it, but as information:
        # the increment above is the delivery and nothing was stopped. This is
        # the footnote of the agile contract, not a failure notice.
        if agile_clock is not None:
            agile_footnote = agile_clock.overtime_footnote()
            if agile_footnote:
                combined_content += agile_footnote
                send_callback(agile_footnote, True)
                logger.info(
                    "SmolAgent: appended the agile overtime footnote "
                    "(turn ended past its %.0fs target)",
                    agile_clock.target_seconds,
                )

        logger.info(
            "SmolAgent: final answer message assembled with %d characters "
            "(%d thinking + %d final answer, %.6f cxjcoins)",
            len(combined_content),
            len(thinking_content),
            len(final_answer_content),
            iteration_cost,
        )
        messages.append(AIMessage(content=combined_content))

        # Build the typed run result (replaces the previous untyped
        # ``additional_kwargs = {"cost": ..., "chat_cost": ...}`` contract).
        analytics_summary = run_context.analytics.summary()
        if not isinstance(analytics_summary, dict):
            analytics_summary = {}
        tool_stats: Dict[str, Dict[str, Any]] = analytics_summary.get("tools", {}) or {}
        if not isinstance(tool_stats, dict):
            tool_stats = {}
        cache_stats = tool_cache.stats()
        if not isinstance(cache_stats, dict):
            cache_stats = {}

        cost_info = CostInfo(
            iteration_cost_cxjcoins=iteration_cost,
            chat_cost_cxjcoins=chat_cost,
            estimation_cost_cxjcoins=getattr(current_chat, "estimation_cost", None),
            budget_reached=bool(cost_limit_error),
            input_tokens=total_input_tokens,
            output_tokens=total_output_tokens,
            total_tokens=total_input_tokens + total_output_tokens,
            input_cost_cxjcoins=total_input_cost,
            output_cost_cxjcoins=total_output_cost,
            tool_cost_cxjcoins=total_tool_cost,
        )

        return AgentRunResult(
            content=combined_content,
            messages=messages,
            cost=cost_info,
            iterations=loop_guard.total_rounds,
            tools_used=tools_were_used,
            tools=[
                ToolRunSummary(
                    tool=name,
                    calls=stats.get("count", 0),
                    errors=stats.get("errors", 0),
                    duration_ms=stats.get("total_ms", 0.0),
                    cost_cxjcoins=tool_cost_by_name.get(name, 0.0),
                )
                for name, stats in tool_stats.items()
            ],
            cache=ToolCacheStats(
                hits=cache_stats.get("hits", 0),
                misses=cache_stats.get("misses", 0),
                size=cache_stats.get("size", 0),
                hit_rate=cache_stats.get("hit_rate", 0),
            ),
            loop_limit_reached=bool(loop_limit_error),
            agile=agile_metadata,
            reasoning_content=turn_reasoning_content,
        )

    # ── Runtime context ────────────────────────────────────────────────────────

    def _resolve_run_context(self, config: Dict[str, Any]) -> AgentRunContext:
        """
        Return the run context to use for this chat.

        Reuses ``config["run_context"]`` when provided (allowing callers to
        share cancellation tokens and event listeners); otherwise creates a
        fresh :class:`AgentRunContext` with optional ``event_listeners``.

        Args:
            config: Chat configuration dict.

        Returns:
            The :class:`AgentRunContext` for this run.
        """
        run_context: Optional[AgentRunContext] = config.get("run_context")
        if run_context is None:
            run_context = AgentRunContext(
                project_id=getattr(self.settings, "project_id", "") or "",
                listeners=config.get("event_listeners"),
            )
        return run_context

    # ── Streaming ──────────────────────────────────────────────────────────────

    @staticmethod
    def _validate_vision_content(
        vision_content: List[Dict[str, Any]]
    ) -> bool:
        """
        Validate that vision content blocks are in valid OpenAI format.

        Each block must be JSON-serializable and have a valid structure:
        - image_url blocks must have image_url with url
        - Other types must have type and appropriate fields

        Args:
            vision_content: List of vision content blocks to validate.

        Returns:
            True if all blocks are valid, False otherwise.
        """
        if not vision_content:
            return True

        for i, block in enumerate(vision_content):
            if not isinstance(block, dict):
                logger.error(
                    "SmolAgent: vision block %d is not a dict: %s",
                    i, type(block)
                )
                return False

            block_type = block.get("type", "")
            
            if block_type == "image_url":
                image_url = block.get("image_url", {})
                if not isinstance(image_url, dict) or "url" not in image_url:
                    logger.error(
                        "SmolAgent: vision block %d (type='image_url') missing image_url.url",
                        i
                    )
                    return False
            elif block_type == "text":
                if "text" not in block:
                    logger.error(
                        "SmolAgent: vision block %d (type='text') missing text field",
                        i
                    )
                    return False
            else:
                logger.warning(
                    "SmolAgent: vision block %d has unsupported type '%s'",
                    i, block_type
                )

            # Ensure the block is JSON-serializable
            try:
                json.dumps(block)
            except (TypeError, ValueError) as ex:
                logger.error(
                    "SmolAgent: vision block %d is not JSON-serializable: %s",
                    i, ex
                )
                return False

        return True

    def _log_ai_error(
        self,
        ex: BaseException,
        phase: str,
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
        message_count: Optional[int] = None,
        tool_count: Optional[int] = None,
        run_id: Optional[str] = None,
    ) -> str:
        """
        Log an AI provider failure with full diagnostics AND a traceback.

        MUST be called from inside an ``except`` block so ``logger.exception``
        captures the stack trace. This is the single place where AI errors
        become verbose: model, provider, endpoint, API-key presence, message
        and tool counts, request/chat/run identifiers and the provider's own
        diagnostics (HTTP status, ``code``, ``param``, request id, response
        body) plus the chained root cause.

        Args:
            ex:            The exception raised by the AI provider.
            phase:         Where the failure happened: ``"request"`` (completion
                           call), ``"stream"`` (reading the stream) or
                           ``"tool-analysis"`` (tool usage summary request).
            request_id:    Identifier of the triggering LLM request.
            chat_id:       Chat identifier.
            message_count: Number of messages sent to the model.
            tool_count:    Number of tools sent to the model.
            run_id:        Agent run identifier.

        Returns:
            The verbose error description (see :func:`_format_ai_error`) so
            callers can also surface it to the client.
        """
        details = _format_ai_error(ex)
        logger.error(
            "SmolAgent: AI %s FAILED. model=%s provider=%s base_url=%s "
            "api_key_set=%s api_key_source=%s messages=%s tools=%s "
            "request_id=%s chat_id=%s run=%s | %s",
            phase,
            self.model,
            self.llm_settings.provider or "?",
            self.base_url,
            bool(self.api_key),
            getattr(self, "api_key_source", "?"),
            message_count if message_count is not None else "?",
            tool_count if tool_count is not None else "?",
            request_id,
            chat_id,
            run_id,
            details,
        )
        # Separate call so the traceback is always emitted, even when the
        # verbose line above is truncated by the log formatter.
        logger.exception(
            "SmolAgent: AI %s traceback (model=%s, request_id=%s)",
            phase,
            self.model,
            request_id,
        )
        return details

    def _ai_error_notice(self, details: str) -> str:
        """
        Build the client-facing notice for an AI provider failure.

        The owning chat engine reports failures with the provider's generic
        message only (e.g. ``"Connection error."``), which left the client with
        no actionable information. This notice mirrors the verbose log line so
        the user sees model, provider and endpoint — it is streamed through the
        normal callback, therefore it is also persisted on the response message.

        Args:
            details: Verbose description produced by :func:`_format_ai_error`.

        Returns:
            A Markdown block ready to be streamed to the client.
        """
        return (
            "\n\n> ⚠️ **AI request failed** — "
            f"model `{self.model}`, provider `{self.llm_settings.provider or '?'}`, "
            f"endpoint `{self.base_url}`, key from "
            f"`{getattr(self, 'api_key_source', '?')}`\n>\n"
            f"> `{details}`\n\n"
        )

    #: Attempts allowed for the thinking-mode self-healing (as configured, with
    #: thinking disabled, and with the echoed chain of thought dropped).
    MAX_THINKING_ATTEMPTS: int = 3

    @staticmethod
    def _is_reasoning_content_error(ex: BaseException) -> bool:
        """
        Detect the DeepSeek thinking-mode rejection.

        DeepSeek answers ``400`` with ``The `reasoning_content` in the thinking
        mode must be passed back to the API`` when a request carrying ``tools``
        does not echo the chain of thought of a previous turn. The check is on
        the message text: there is no dedicated error code, and other
        OpenAI-compatible providers never produce it.

        Args:
            ex: The exception raised by the provider.

        Returns:
            True when the failure is the missing-reasoning rejection.
        """
        return "reasoning_content" in str(ex).lower()

    def _uses_thinking_dialect(self, openai_messages: List[Dict[str, Any]]) -> bool:
        """
        Tell whether the endpoint speaks the ``reasoning_content`` dialect.

        The field is a provider extension: strict OpenAI-compatible endpoints
        reject unknown message fields, so it may only be added when the provider
        (or the conversation already carrying the field) uses it.

        The endpoint is inspected too: an instance talking to DeepSeek through a
        generic provider name (``custom``, or ``openai`` pointed at a DeepSeek
        gateway/proxy) still follows the thinking-mode contract.

        The payload is deliberately NOT evidence: the CoT of previous turns is
        persisted and replayed with the history, so a chat that ran against
        DeepSeek and is later re-run with another model would carry the field
        into a request whose endpoint rejects unknown message fields (400). The
        endpoints that cannot be identified are covered by the retry ladder of
        :meth:`_create_completion` instead.

        Args:
            openai_messages: Conversation about to be sent (unused: kept so
                             every caller shares one signature).

        Returns:
            True when provider, model or endpoint is a DeepSeek thinking model.
        """
        provider = str(self.llm_settings.provider or "").lower()
        model = str(self.model or "").lower()
        base_url = str(self.base_url or "").lower()
        return "deepseek" in provider or "deepseek" in model or "deepseek" in base_url

    def _prepare_thinking_messages(
        self,
        openai_messages: List[Dict[str, Any]],
        kwargs: Dict[str, Any],
    ) -> int:
        """
        Close the ``reasoning_content`` holes of the conversation before sending.

        DeepSeek documents that a request carrying ``tools`` MUST echo back the
        chain of thought of every previous assistant turn — including the turns
        that did not call a tool. The agent owns the CoT of the rounds it
        streamed itself, but a turn replayed from the chat history has none, and
        that single hole makes the provider reject the WHOLE request with::

            400 — The `reasoning_content` in the thinking mode must be passed
            back to the API

        The missing values are filled with the empty string: the provider
        validates the presence of the field, and an empty CoT simply states that
        no chain of thought was recorded for that turn (accepted by
        ``deepseek-flash``). A message that carries neither content nor tool
        calls is dropped instead: it can never be part of a valid request
        (``Invalid assistant message: content or tool_calls must be set``).

        Requests that must NOT carry the field are sanitised, not just skipped:
        without ``tools`` the provider ignores it, and any other endpoint may
        REJECT it as an unknown message field. The field is persisted with the
        history (see ``Message.reasoning_content``), so a chat that ran against
        DeepSeek and is later re-run with another model would otherwise fail
        with a 400 — those keys are removed here.

        Args:
            openai_messages: Conversation about to be sent (mutated in place).
            kwargs:          Request kwargs (``tools`` decides whether the
                             provider enforces the rule).

        Returns:
            Number of assistant messages that received a synthetic empty CoT.
        """
        if not kwargs.get("tools") or not self._uses_thinking_dialect(
            openai_messages
        ):
            self._drop_reasoning_content(openai_messages)
            return 0

        kept: List[Dict[str, Any]] = []
        filled = 0
        dropped = 0
        for message in openai_messages:
            if message.get("role") == "assistant":
                has_text = bool(message.get("content"))
                has_tools = bool(message.get("tool_calls"))
                if not has_text and not has_tools and not message.get("reasoning_content"):
                    dropped += 1
                    continue
                if not message.get("reasoning_content"):
                    message["reasoning_content"] = ""
                    filled += 1
            kept.append(message)

        if dropped:
            openai_messages[:] = kept
            logger.warning(
                "SmolAgent: dropped %d empty assistant message(s) without "
                "content, tool calls or reasoning_content (the provider rejects "
                "them with a 400)",
                dropped,
            )
        if filled:
            logger.debug(
                "SmolAgent: filled %d assistant message(s) with an empty "
                "reasoning_content (thinking mode requires the field when tools "
                "are sent)",
                filled,
            )
        return filled

    def _thinking_kwargs(self, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Return the request kwargs matching the current thinking state.

        While thinking mode is enabled the kwargs are returned untouched. Once
        the provider has rejected the payload (see
        :meth:`_create_completion`) the effort hint is removed and thinking is
        explicitly disabled for the remaining rounds of the turn.

        Args:
            kwargs: Base OpenAI request kwargs.

        Returns:
            Kwargs to use for the request.
        """
        if not self._thinking_disabled:
            return kwargs
        disabled_kwargs: Dict[str, Any] = {
            key: value for key, value in kwargs.items() if key != "reasoning_effort"
        }
        disabled_kwargs["extra_body"] = {
            **(kwargs.get("extra_body") or {}),
            "thinking": {"type": "disabled"},
        }
        return disabled_kwargs

    @staticmethod
    def _drop_reasoning_content(openai_messages: List[Dict[str, Any]]) -> int:
        """
        Remove every echoed chain of thought (last-resort thinking fallback).

        A provider that still rejects the payload after thinking mode was
        disabled leaves the agent no other lever: the CoT is dropped so the
        request looks like a plain non-thinking conversation.

        Args:
            openai_messages: Conversation about to be sent (mutated in place).

        Returns:
            Number of messages the field was removed from.
        """
        removed = 0
        for message in openai_messages:
            if "reasoning_content" in message:
                message.pop("reasoning_content", None)
                removed += 1
        return removed

    @staticmethod
    def _thinking_payload_summary(openai_messages: List[Dict[str, Any]]) -> str:
        """
        Describe where the chain of thought is present or missing.

        A missing CoT is the only cause of the thinking-mode 400, so the log line
        must show WHICH assistant turn broke the rule instead of only the error
        text.

        Args:
            openai_messages: Conversation that was rejected.

        Returns:
            Compact summary such as ``0:assistant+cot 2:tool 4:assistant-cot+tc``.
        """
        parts: List[str] = []
        for index, message in enumerate(openai_messages):
            role = message.get("role")
            if role not in ("assistant", "tool"):
                continue
            cot = message.get("reasoning_content")
            cot_flag = "+cot" if cot else ("-cot" if "reasoning_content" in message else "?cot")
            tool_flag = "+tc" if message.get("tool_calls") else ""
            parts.append(f"{index}:{role}{cot_flag}{tool_flag}")
        return " ".join(parts)

    def _create_completion(
        self,
        kwargs: Dict[str, Any],
        openai_messages: List[Dict[str, Any]],
        headers: Dict[str, str],
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> Any:
        """
        Create the streaming completion, healing a rejected credential ONCE.

        The provider key is resolved per call (``get_provider_settings`` reads
        the ``{{secret:<Provider>Key}}`` handle from the Secrets vault through a
        cached settings snapshot). A rotated secret, a settings write racing the
        read or a just-replaced placeholder could therefore leave ONE request
        holding an outdated value while the previous and the next ones are fine:
        the intermittent ``401 Authentication Fails, Your api key: ****wfwe``
        that cannot be reproduced on demand.

        On an authentication failure the credential is re-resolved from FRESH
        settings (cache bypassed, ``refresh=True``) and the request is retried
        exactly once. When the fresh key is identical to the rejected one the
        error is re-raised untouched: it is a genuinely invalid credential and
        the caller keeps its verbose, terminal-error reporting.

        Args:
            kwargs:          Base OpenAI request kwargs.
            openai_messages: Conversation to send.
            headers:         Extra request headers.
            request_id:      Request identifier (log context).
            chat_id:         Chat identifier (log context).

        Returns:
            The streaming response object.
        """
        try:
            return self._create_completion_with_thinking_heal(
                kwargs, openai_messages, headers, request_id, chat_id
            )
        except Exception as ex:
            if not _is_authentication_error(ex):
                raise
            if not self._refresh_credentials(request_id=request_id, chat_id=chat_id):
                raise
            logger.warning(
                "SmolAgent: the provider rejected the credential (model=%s, "
                "previous source=%s); retrying once with the freshly resolved "
                "key. request_id=%s chat_id=%s",
                self.model,
                getattr(self, "api_key_source", "?"),
                request_id,
                chat_id,
            )
            return self._create_completion_with_thinking_heal(
                kwargs, openai_messages, headers, request_id, chat_id
            )

    def _refresh_credentials(
        self,
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> bool:
        """
        Re-resolve the provider API key from FRESH settings and rebuild the client.

        ``read_global_settings(refresh=True)`` bypasses the TTL cache and
        ``get_provider_settings`` resolves the ``{{secret:...}}`` handle against
        the vault again, so a rotated secret is picked up without a restart.

        Args:
            request_id: Request identifier (log context).
            chat_id:    Chat identifier (log context).

        Returns:
            True when a DIFFERENT, usable key was applied (the request may be
            retried); False when nothing new could be resolved.
        """
        from codx.junior.global_settings import (
            get_provider_settings,
            is_placeholder_api_key,
            read_global_settings,
            resolve_api_key_from_env,
        )

        provider_name = str(self.llm_settings.provider or "")
        fresh_key = ""
        fresh_source = "none"
        try:
            fresh_settings = read_global_settings(refresh=True)
            fresh_provider = get_provider_settings(provider_name, fresh_settings)
            fresh_key = str(fresh_provider.api_key or "").strip()
            fresh_source = "provider"
        except Exception as ex:  # provider not found / settings unreadable
            logger.warning(
                "SmolAgent: could not re-read the credential of provider '%s' "
                "while recovering from an authentication error: %s",
                provider_name or "?",
                ex,
            )
        if is_placeholder_api_key(fresh_key):
            fresh_key = ""
        if not fresh_key:
            fresh_key = str(resolve_api_key_from_env(self.llm_settings) or "").strip()
            fresh_source = "environment" if fresh_key else "none"
        if not fresh_key or fresh_key == self.api_key:
            logger.error(
                "SmolAgent: the provider rejected the credential and the fresh "
                "resolution returned the SAME unusable key (source=%s, "
                "endpoint=%s). Fix the key in Settings > AI Models or Settings "
                "> Secrets. request_id=%s chat_id=%s",
                getattr(self, "api_key_source", "?"),
                self.base_url,
                request_id,
                chat_id,
            )
            return False
        self.api_key = fresh_key
        self.api_key_source = fresh_source
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.llm_timeout,
            max_retries=self.llm_max_retries,
        )
        logger.info(
            "SmolAgent: credential refreshed from %s for provider '%s' "
            "(request_id=%s chat_id=%s)",
            fresh_source,
            provider_name or "?",
            request_id,
            chat_id,
        )
        return True

    def _create_completion_with_thinking_heal(
        self,
        kwargs: Dict[str, Any],
        openai_messages: List[Dict[str, Any]],
        headers: Dict[str, str],
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> Any:
        """
        Create the streaming completion, self-healing the thinking-mode 400.

        The agent now echoes the chain of thought it captured on every
        assistant tool-call message (see
        :func:`~codx.junior.ai.smol.messages.make_assistant_tool_calls_message`),
        but the reasoning of the turns that came from earlier history cannot be
        reconstructed. Thinking mode is the only thing that requires the CoT,
        so the holes are filled first (:meth:`_prepare_thinking_messages`) and,
        when the provider still rejects the request for exactly that reason, the
        round degrades instead of the whole turn dying with a ``400``:

          1. the request is retried with thinking explicitly DISABLED, and the
             switch is sticky so no later round of the turn re-sends thinking,
          2. as a last resort the echoed CoT is dropped and the request is sent
             as a plain non-thinking conversation.

        Every failure that is not the thinking-mode rejection is re-raised
        untouched, so the caller keeps its verbose error logging.

        Args:
            kwargs:          Base OpenAI request kwargs.
            openai_messages: Conversation to send.
            headers:         Extra request headers.
            request_id:      Request identifier (log context).
            chat_id:         Chat identifier (log context).

        Returns:
            The streaming response object.
        """
        # Preflight: a single missing ``reasoning_content`` makes the provider
        # reject the WHOLE request, so the holes are closed before sending.
        self._prepare_thinking_messages(openai_messages, kwargs)

        for attempt in range(self.MAX_THINKING_ATTEMPTS):
            if attempt == self.MAX_THINKING_ATTEMPTS - 1:
                removed = self._drop_reasoning_content(openai_messages)
                logger.warning(
                    "SmolAgent: thinking mode was rejected twice; dropping %d "
                    "echoed reasoning_content field(s) and retrying "
                    "(model=%s request_id=%s chat_id=%s)",
                    removed,
                    self.model,
                    request_id,
                    chat_id,
                )
            try:
                return self.client.chat.completions.create(
                    **self._thinking_kwargs(kwargs),
                    messages=openai_messages,
                    extra_headers=headers,
                )
            except Exception as ex:
                if (
                    not self._is_reasoning_content_error(ex)
                    or attempt == self.MAX_THINKING_ATTEMPTS - 1
                ):
                    raise

                # Degrade ONCE per turn and remember it: every later round of
                # this turn is sent with thinking disabled, so the rejected
                # payload is never rebuilt and re-sent.
                self._thinking_disabled = True
                logger.warning(
                    "SmolAgent: provider rejected the request because the thinking "
                    "mode requires a previous reasoning_content (model=%s "
                    "request_id=%s chat_id=%s attempt=%d); retrying with thinking "
                    "disabled for the rest of the turn. payload=%s",
                    self.model,
                    request_id,
                    chat_id,
                    attempt + 1,
                    self._thinking_payload_summary(openai_messages),
                )

    @staticmethod
    def _guard_stream_chunk(run_context: AgentRunContext, chunk: Any) -> None:
        """Run cancellation + progress throttling for one async chunk.

        ``guard_chunk`` exists on the real :class:`AgentRunContext`; test
        doubles may only expose ``checkpoint``/``emit``, so fall back to a
        checkpoint (which is what the sync wrapper always did).
        """
        guard = getattr(run_context, "guard_chunk", None)
        if callable(guard):
            guard(chunk)
        else:
            run_context.checkpoint()

    @staticmethod
    async def _iterate_response_stream(stream: Any):
        """Yield provider chunks without blocking the event loop.

        ``OpenAI`` is synchronous: ``next(iterator)`` performs the network read
        and can wait a long time (DeepSeek thinking mode was measured at ~27 s
        before the first token). Running each read in the default executor
        keeps the loop free between chunks while preserving the stream order.

        Async streams (``AsyncOpenAI`` or a test double) are passed through.
        """
        if hasattr(stream, "__aiter__"):
            async for chunk in stream:
                yield chunk
            return

        iterator = iter(stream)
        sentinel = object()
        while True:
            # ``next(iterator, sentinel)`` never raises StopIteration in a
            # thread, which keeps PEP 479 (RuntimeError inside a generator) out
            # of the async path.
            chunk = await asyncio.to_thread(next, iterator, sentinel)
            if chunk is sentinel:
                return
            yield chunk

    async def _stream_completion(
        self,
        kwargs: Dict[str, Any],
        openai_messages: List[Dict[str, Any]],
        headers: Dict[str, str],
        cancellation_token: Optional[CancellationToken],
        send_callback: Callable[[str, bool], None],
        run_context: AgentRunContext,
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
        system_message: Optional[str] = None,
        vision_content: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[str, Dict[str, Dict[str, Any]], Any, str]:
        """
        Stream one completion, collecting content, tool calls and usage.

        The stream is wrapped by :meth:`AgentRunContext.guard_stream`, which
        checks cancellation on every chunk and emits throttled ``LLM_CHUNK``
        events for live UI progress. Provider usage is emitted as
        ``LLM_USAGE`` so run analytics aggregate tokens automatically.

        ADDED: vision_content (images, PDFs) can be merged into the final
        user message for models that support vision APIs.

        ADDED — verbose AI error logging: BOTH failure points (creating the
        completion and reading its stream) are guarded. On failure the error is
        logged verbatim with a traceback (see :meth:`_log_ai_error`) and a short
        notice is streamed to the client before the exception is re-raised.
        Cancellation handling is unchanged (``AgentCancelled`` is never wrapped
        or re-logged as a provider error).

        Args:
            kwargs:             Base OpenAI request kwargs.
            openai_messages:    Current OpenAI-format conversation history.
            headers:            Extra request headers (already stripped of the
                                internal ``profiles`` header).
            cancellation_token: Optional legacy cancellation token (bridged
                                onto the run context token).
            send_callback:      Chunk callback sender (accumulating: flushes
                                the full response so far to callbacks).
            run_context:        Unified runtime context for this run.
            request_id:         Unique request identifier for traceability.
            chat_id:            Chat identifier for linking to archived messages.
            system_message:     The system message used (for forensic audit).
            vision_content:     Optional list of vision content blocks (image_url, file types)
                               to merge into the final user message.

        Returns:
            Tuple of ``(content, tool_calls, usage_info, reasoning_content)``.
            ``reasoning_content`` is the provider chain of thought (DeepSeek
            thinking mode) and is empty when none was returned; it is echoed
            back on the assistant message, never shown to the user.

        Raises:
            AgentCancelled: If cancellation is requested mid-stream.
        """
        if cancellation_token is not None and cancellation_token.is_cancelled:
            run_context.cancel("user_requested")
            run_context.checkpoint()

        # ADDED: Validate vision content before merging
        if vision_content:
            if not self._validate_vision_content(vision_content):
                logger.error(
                    "SmolAgent: invalid vision content structure detected, skipping"
                )
                vision_content = None

        # ADDED: Merge vision content into the last user message if provided and valid
        if vision_content and openai_messages:
            # Find the last user message (iterate backwards)
            for msg in reversed(openai_messages):
                if msg.get("role") == "user":
                    current_content = msg.get("content")
                    if isinstance(current_content, str):
                        # Convert to list format to add vision content
                        msg["content"] = [
                            {"type": "text", "text": current_content},
                            *vision_content
                        ]
                    elif isinstance(current_content, list):
                        # Append vision content to existing list
                        msg["content"].extend(vision_content)
                    
                    # Validate the merged message is JSON-serializable
                    try:
                        json.dumps(msg)
                        logger.info(
                            "Added %d vision content block(s) to user message",
                            len(vision_content)
                        )
                    except (TypeError, ValueError) as ex:
                        logger.error(
                            "SmolAgent: merged message not JSON-serializable: %s, "
                            "reverting vision content",
                            ex
                        )
                        # Revert to original content
                        if isinstance(current_content, str):
                            msg["content"] = current_content
                        else:
                            # Remove the vision content we just added
                            msg["content"] = msg["content"][:-len(vision_content)]
                    break

        run_context.emit(
            AgentEventType.LLM_REQUEST,
            model=self.model,
            message_count=len(openai_messages),
        )
        # Verbose request trace: makes it possible to correlate a later failure
        # (or a hung request) with the exact model, endpoint and payload size.
        logger.info(
            "SmolAgent: LLM request -> model=%s provider=%s base_url=%s "
            "messages=%d tools=%d stream=%s request_id=%s chat_id=%s run=%s",
            self.model,
            self.llm_settings.provider or "?",
            self.base_url,
            len(openai_messages),
            len(kwargs.get("tools") or []),
            kwargs.get("stream"),
            request_id,
            chat_id,
            run_context.run_id,
        )
        # ── Provider/network timing ──
        # `request_started` is taken IMMEDIATELY before the HTTP call, so the
        # three measurements below separate the two very different waits a turn
        # pays for:
        #   request_headers_ms — sending the payload and receiving the response
        #                        headers (network + provider admission/queueing),
        #   first_token_ms     — how long the model "thinks" before the first
        #                        streamed chunk,
        #   stream_ms          — receiving the actual content (throughput).
        request_started = time.monotonic()
        first_chunk_at: Optional[float] = None
        chunk_count = 0
        try:
            # ``OpenAI`` is a SYNC client: creating the request and reading the
            # first chunk block the calling event loop. Run the blocking call in
            # a worker thread so socket.io events, cancellation and every other
            # request keep flowing while the provider is contacted.
            response_stream = await asyncio.to_thread(
                self._create_completion,
                kwargs=kwargs,
                openai_messages=openai_messages,
                headers=headers,
                request_id=request_id,
                chat_id=chat_id,
            )
            # Future-proof: an async client (AsyncOpenAI) returns a coroutine.
            if inspect.isawaitable(response_stream):
                response_stream = await response_stream
            request_headers_ms = (time.monotonic() - request_started) * 1000
            # Stop must not wait for the current read to return. Closing the
            # provider stream from the cancellation thread unblocks the socket
            # read immediately; the run context is cancelled as well so the
            # loop does not start another round.
            if cancellation_token is not None:
                def _abort_stream(_stream: Any = response_stream) -> None:
                    run_context.cancel("user_requested")
                    for closer in ("close",):
                        method = getattr(_stream, closer, None)
                        if callable(method):
                            try:
                                method()
                            except Exception:  # pragma: no cover - best effort
                                pass
                cancellation_token.add_callback(_abort_stream)
        except Exception as ex:
            # VERBOSE AI ERROR LOGGING (request phase): without this a failed
            # connection produced nothing diagnosable — the raised message is a
            # generic "Connection error." and the httpx/openai loggers are
            # muted in app.py.
            details = self._log_ai_error(
                ex,
                phase="request",
                request_id=request_id,
                chat_id=chat_id,
                message_count=len(openai_messages),
                tool_count=len(kwargs.get("tools") or []),
                run_id=run_context.run_id,
            )
            # Mirror the details to the client (also persisted on the message).
            send_callback(self._ai_error_notice(details), True)
            raise

        content_parts: List[str] = []
        # Provider chain of thought (DeepSeek thinking mode returns it in
        # `reasoning_content`). Kept apart from `content`: it is never shown to
        # the user, only echoed back on the assistant message of the round.
        reasoning_parts: List[str] = []
        accumulator = ToolCallAccumulator()
        usage_info: Any = None

        try:
            # The chunks are read one by one in a worker thread. A single
            # ``for chunk in stream`` would block this event loop for the whole
            # response (27 s of thinking were measured for one DeepSeek round),
            # delaying every socket event, cancellation and other request that
            # shares the loop.
            async for chunk in self._iterate_response_stream(response_stream):
                self._guard_stream_chunk(run_context, chunk)
                chunk_count += 1
                if first_chunk_at is None:
                    first_chunk_at = time.monotonic()
                # Bridge the legacy token onto the runtime token so both
                # cancellation paths converge on AgentCancelled.
                if cancellation_token and cancellation_token.is_cancelled:
                    run_context.cancel("user_requested")
                    run_context.checkpoint()

                if getattr(chunk, "usage", None) is not None:
                    usage_info = chunk.usage
                    run_context.emit(
                        AgentEventType.LLM_USAGE,
                        prompt_tokens=getattr(usage_info, "prompt_tokens", 0) or 0,
                        completion_tokens=getattr(
                            usage_info, "completion_tokens", 0
                        ) or 0,
                    )

                if not chunk.choices:
                    continue

                choice = chunk.choices[0]
                if getattr(choice.delta, "tool_calls", None):
                    accumulator.add(choice.delta.tool_calls)
                # Thinking mode: the chain of thought arrives on its own delta
                # field, at the same level as `content`. Accumulated raw (no
                # cleaning) so it can be echoed back verbatim on the assistant
                # message of this round (DeepSeek requires it when `tools` are
                # sent, otherwise the continuation fails with a 400).
                reasoning_delta = getattr(choice.delta, "reasoning_content", None)
                if isinstance(reasoning_delta, str) and reasoning_delta:
                    reasoning_parts.append(reasoning_delta)
                if choice.delta.content:
                    cleaned = clean_string(choice.delta.content)
                    content_parts.append(cleaned)
                    send_callback(cleaned, False)
        except AgentCancelled:
            logger.info(
                "SmolAgent: cancellation requested, closing stream (run=%s)",
                run_context.run_id,
            )
            try:
                response_stream.close()
            except OSError:
                pass
            send_callback("", True)
            raise
        except Exception as ex:
            # Closing the stream on cancellation makes the blocking read raise a
            # provider error. That is a STOP, not a failure: do not log it as an
            # AI error nor show it to the user.
            if run_context.token.cancelled or (
                cancellation_token is not None and cancellation_token.is_cancelled
            ):
                raise AgentCancelled("user_requested")
            # VERBOSE AI ERROR LOGGING (stream phase): connection dropped,
            # read timeout, malformed stream payload, etc. Log the full context
            # + traceback, notify the client, then let the error propagate.
            details = self._log_ai_error(
                ex,
                phase="stream",
                request_id=request_id,
                chat_id=chat_id,
                message_count=len(openai_messages),
                tool_count=len(kwargs.get("tools") or []),
                run_id=run_context.run_id,
            )
            # Mirror the details to the client (also persisted on the message).
            send_callback(self._ai_error_notice(details), True)
            try:
                response_stream.close()
            except OSError:
                pass
            if content_parts:
                logger.warning(
                    "SmolAgent: stream failed after %d chunk(s) (%d chars "
                    "received) — partial content is discarded (run=%s)",
                    len(content_parts),
                    len("".join(content_parts)),
                    run_context.run_id,
                )
            raise

        send_callback("", True)
        content = "".join(content_parts)
        reasoning_content = "".join(reasoning_parts)

        # Time frame: one line per completion with the wall-clock window, the
        # provider wait and the receive (network) phase. Analysing a slow run is
        # now a matter of summing these lines instead of guessing.
        total_ms = (time.monotonic() - request_started) * 1000
        first_token_ms = (
            (first_chunk_at - request_started) * 1000 if first_chunk_at else None
        )
        stream_ms = (
            (time.monotonic() - first_chunk_at) * 1000 if first_chunk_at else None
        )
        logger.info(
            "SmolAgent: LLM timing model=%s provider=%s base_url=%s "
            "request_ms=%.0f first_token_ms=%s stream_ms=%s total_ms=%.0f "
            "chunks=%d chars=%d reasoning_chars=%d tool_calls=%d "
            "request_id=%s chat_id=%s run=%s",
            self.model,
            self.llm_settings.provider or "?",
            self.base_url,
            request_headers_ms,
            f"{first_token_ms:.0f}" if first_token_ms is not None else "n/a",
            f"{stream_ms:.0f}" if stream_ms is not None else "n/a",
            total_ms,
            chunk_count,
            len(content),
            len(reasoning_content),
            len(accumulator.tool_calls),
            request_id,
            chat_id,
            run_context.run_id,
        )

        # Archive the complete message exchange after successful streaming
        # Captures complete forensic data: request kwargs, tool definitions, system prompt
        if request_id and (content or accumulator.tool_calls):
            try:
                analytics = _get_analytics()
                
                # Extract complete LLM request kwargs for forensic audit trail
                # These parameters are needed to reproduce the exact model behavior
                temperature = kwargs.get("temperature")
                max_tokens = kwargs.get("max_tokens")
                tools = kwargs.get("tools")  # Complete tool definitions array
                
                analytics.record_archived_message(
                    message_id=str(uuid.uuid4()),
                    chat_id=chat_id or "",
                    username=self.user.username if self.user else "anonymous",
                    project_name=self.settings.project_name or "",
                    project_id=getattr(self.settings, "project_id", "") or "",
                    model=self.model,
                    provider=self.llm_settings.provider or "",
                    request_messages=openai_messages,  # Full conversation history
                    response_content=content,  # Complete LLM response
                    request_id=request_id,
                    duration_seconds=0.0,
                    input_tokens=getattr(usage_info, "prompt_tokens", 0) or 0,
                    output_tokens=getattr(usage_info, "completion_tokens", 0) or 0,
                    temperature=temperature,  # FORENSIC: Model temperature for reproducibility
                    max_tokens=max_tokens,  # FORENSIC: Max tokens limit
                    tools=tools,  # FORENSIC: Complete tool JSON schemas sent to model
                    system_prompt=system_message,  # FORENSIC: The system message sent
                )
            except OSError as ex:
                logger.warning("SmolAgent: failed to archive message: %s", ex)

        return content, accumulator.get_tool_calls(), usage_info, reasoning_content

    # ── Tool execution ─────────────────────────────────────────────────────────

    def _tool_is_cacheable(self, tool_name: str) -> bool:
        """
        Return False for stateful tools that must never be served from cache.

        Orchestration tools are the obvious case: ``orchestrator(status)`` must
        observe the current plan, and ``plan``/``finish`` must execute every
        time. A tool opts out with ``settings.cache = False``.

        Args:
            tool_name: Tool whose cache policy to resolve.

        Returns:
            True when the tool result may be cached for this conversation.
        """
        for tool in self.tools:
            if tool["tool_json"]["function"]["name"] != tool_name:
                continue
            return bool(tool.get("settings", {}).get("cache", True))
        return True

    def _get_tool_definition(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """
        Extract the complete tool definition (JSON schema) for a given tool name.

        Used for forensic audit trail — stores the exact tool definition that
        was sent to the LLM model for this tool call.

        Args:
            tool_name: The name of the tool to find.

        Returns:
            The complete tool_json definition dict (with name, description, parameters),
            or None if not found.
        """
        for tool in self.tools:
            if tool["tool_json"]["function"]["name"] == tool_name:
                return tool.get("tool_json")
        return None

    # ── Tool timeouts ──────────────────────────────────────────────────────────

    def _resolve_tool_timeout_seconds(self) -> float:
        """
        Resolve the default tool timeout for this agent.

        Priority:

        1. ``AISettings.tool_timeout_seconds`` (model > provider),
        2. ``CODX_JUNIOR_TOOL_TIMEOUT_SECONDS``,
        3. :data:`DEFAULT_TOOL_TIMEOUT_SECONDS`.

        A value ``<= 0`` disables the timeout (tools run unbounded, as before).

        Returns:
            Timeout in seconds (0 when disabled).
        """
        configured = getattr(self.llm_settings, "tool_timeout_seconds", None)
        if configured is None:
            raw_env = os.environ.get(ENV_TOOL_TIMEOUT_SECONDS, "").strip()
            configured = raw_env or DEFAULT_TOOL_TIMEOUT_SECONDS

        try:
            timeout = float(configured)
        except (TypeError, ValueError):
            logger.warning(
                "SmolAgent: invalid tool timeout %r, using %.1fs",
                configured,
                DEFAULT_TOOL_TIMEOUT_SECONDS,
            )
            timeout = DEFAULT_TOOL_TIMEOUT_SECONDS
        return timeout if timeout > 0 else 0.0

    def _tool_timeout_seconds(self, tool_settings: Dict[str, Any]) -> float:
        """
        Return the timeout of a single tool, allowing a per-tool override.

        Args:
            tool_settings: The tool's ``settings`` dict.

        Returns:
            Timeout in seconds (0 when disabled).
        """
        raw = (tool_settings or {}).get("timeout_seconds")
        if raw is None:
            return getattr(self, "tool_timeout_seconds", 0.0)
        try:
            timeout = float(raw)
        except (TypeError, ValueError):
            logger.warning(
                "SmolAgent: invalid per-tool timeout %r, using the agent "
                "default %.1fs",
                raw,
                self.tool_timeout_seconds,
            )
            return getattr(self, "tool_timeout_seconds", 0.0)
        return timeout if timeout > 0 else 0.0

    @staticmethod
    def _finish_tool_future(
        future: "asyncio.Future",
        result: Any = None,
        error: Optional[BaseException] = None,
    ) -> None:
        """
        Set the result/exception of *future* from the tool worker thread.

        Safe when the future was already cancelled by ``asyncio.wait_for`` or
        when the event loop was closed while the (abandoned) tool thread was
        still running: the result is simply discarded.

        Args:
            future: Future awaited by the event loop.
            result: Tool return value.
            error: Exception raised by the tool.
        """
        if future.done():
            return
        try:
            if error is not None:
                future.set_exception(error)
            else:
                future.set_result(result)
        except (asyncio.InvalidStateError, RuntimeError):
            # Future cancelled/loop closed between the check and the set.
            pass

    async def _run_sync_tool_in_thread(
        self,
        func: Callable[..., Any],
        params: Dict[str, Any],
        func_name: str,
    ) -> Any:
        """
        Run a synchronous tool in an abandoned-on-timeout daemon thread.

        Running the tool in the event-loop thread would let any blocking tool
        (network call, subprocess, lock...) freeze the whole process. The tool
        therefore runs in a daemon thread while the event loop remains
        responsive and can enforce the timeout: a timed-out tool is reported
        to the model as an error and the daemon thread is left to finish on its
        own without blocking the turn (or process shutdown).

        Args:
            func: Tool callable.
            params: Keyword arguments for the tool.
            func_name: Tool name (thread name / logging only).

        Returns:
            The tool's return value.
        """
        loop = asyncio.get_running_loop()
        future: "asyncio.Future" = loop.create_future()

        def worker() -> None:
            try:
                result = func(**params)
            except BaseException as ex:  # noqa: BLE001 - re-raised in the loop
                callback = (future, None, ex)
            else:
                callback = (future, result, None)
            try:
                loop.call_soon_threadsafe(
                    self._finish_tool_future, callback[0], callback[1], callback[2]
                )
            except RuntimeError:
                # Event loop already closed (shutdown): discard the result.
                logger.debug(
                    "SmolAgent: event loop closed before tool '%s' finished; "
                    "result discarded",
                    func_name,
                )

        threading.Thread(
            target=worker,
            name=f"smol-tool-{func_name}",
            daemon=True,
        ).start()
        return await future

    async def _await_with_cancellation(
        self,
        awaitable: Any,
        run_context: AgentRunContext,
        poll_seconds: float = 0.25,
    ) -> Any:
        """
        Await a tool while observing cancellation every *poll_seconds*.

        A sync tool runs in a daemon thread: cancelling the asyncio task stops
        WAITING for it (the thread may finish in the background), which is what
        makes the "stop" button immediate instead of waiting for the tool
        timeout. Async tools receive ``task.cancel()`` as well.

        Args:
            awaitable: Coroutine/future of the tool invocation.
            run_context: Run context whose token carries the stop request.
            poll_seconds: Cancellation polling interval.

        Returns:
            The tool result.

        Raises:
            AgentCancelled: When the run is cancelled while the tool is running.
        """
        task = asyncio.ensure_future(awaitable)
        try:
            while True:
                done, _ = await asyncio.wait({task}, timeout=poll_seconds)
                if task in done:
                    return task.result()
                run_context.checkpoint()
        except AgentCancelled:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise

    async def _invoke_tool(
        self,
        func: Callable[..., Any],
        params: Dict[str, Any],
        is_async: bool,
        timeout_seconds: float,
        func_name: str,
    ) -> Any:
        """
        Invoke a tool with an optional hard timeout.

        Synchronous tools run in a daemon thread so a blocking tool can never
        freeze the event loop. ``asyncio.wait_for`` aborts the wait after
        *timeout_seconds* and raises ``asyncio.TimeoutError``, handled by
        :meth:`_execute_tool` as a normal tool error.

        Args:
            func: Tool callable.
            params: Keyword arguments for the tool.
            is_async: Whether the tool returns an awaitable.
            timeout_seconds: Timeout in seconds (0 disables it).
            func_name: Tool name for logs.

        Returns:
            The tool's return value.

        Raises:
            asyncio.TimeoutError: When the tool exceeds *timeout_seconds*.
        """
        timeout = float(timeout_seconds or 0)

        if is_async:
            result = func(**params)
            if not inspect.isawaitable(result):
                return result
            if timeout > 0:
                return await asyncio.wait_for(result, timeout=timeout)
            return await result

        # Always run a sync tool in a worker thread, even when the timeout is
        # disabled: a blocking Python call executed inline would freeze the
        # event loop and silently serialize every other call of the round,
        # cancelling out tool parallelism.
        if timeout > 0:
            return await asyncio.wait_for(
                self._run_sync_tool_in_thread(func, params, func_name),
                timeout=timeout,
            )
        return await self._run_sync_tool_in_thread(func, params, func_name)

    # ── Tool round scheduler (concurrency) ───────────────────────────────────

    def _resolve_tool_parallelism(self) -> int:
        """
        Resolve how many tool calls of one round may run concurrently.

        Priority:

        1. ``AISettings.tool_parallelism`` (model > provider),
        2. ``CODX_JUNIOR_TOOL_PARALLELISM``,
        3. :data:`DEFAULT_TOOL_PARALLELISM`.

        The value is clamped to ``[1, MAX_TOOL_PARALLELISM]``; ``1`` restores
        the previous fully sequential behaviour.

        Returns:
            Maximum number of concurrent tool calls (never below 1).
        """
        configured = getattr(self.llm_settings, "tool_parallelism", None)
        if configured is None:
            raw_env = os.environ.get(ENV_TOOL_PARALLELISM, "").strip()
            configured = raw_env or DEFAULT_TOOL_PARALLELISM

        try:
            value = int(configured)
        except (TypeError, ValueError):
            logger.warning(
                "SmolAgent: invalid tool parallelism %r, using %d",
                configured,
                DEFAULT_TOOL_PARALLELISM,
            )
            value = DEFAULT_TOOL_PARALLELISM
        return max(1, min(value, MAX_TOOL_PARALLELISM))

    def _tool_is_exclusive(self, tool_call: Dict[str, Any]) -> bool:
        """
        Return True when the call must run ALONE, in the model's order.

        Mutating tools (working tree, git index, board, shared browser page...)
        and heavy subprocess runs are barriers: running them concurrently with
        their neighbours would reorder side effects or let a call observe stale
        state. Everything else — the vast majority, and every I/O bound read —
        runs concurrently. See :mod:`codx.junior.ai.smol.parallel`.

        Args:
            tool_call: Dict with keys ``id``, ``function``, ``arguments``.

        Returns:
            True when the call belongs in its own batch.
        """
        func_name: str = tool_call.get("function", "")
        for tool in self.tools:
            if tool["tool_json"]["function"]["name"] != func_name:
                continue
            return is_exclusive_tool(
                func_name,
                tool.get("settings") or {},
                tool.get("tags") or [],
            )
        return is_exclusive_tool(func_name)

    async def _execute_tool_round(
        self,
        tool_calls: Dict[str, Dict[str, Any]],
        run_context: AgentRunContext,
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
        tool_cache: Optional[ToolCache] = None,
    ) -> List[Tuple[str, Dict[str, Any], Union[str, ToolResponse]]]:
        """
        Execute every uncached call of one round, maximising concurrency.

        The round is split into batches (:func:`plan_tool_batches`): consecutive
        independent calls run together, mutating/session-bound calls run alone.
        Batches are executed in order, so a call always observes the effect of
        every call the model issued before it; only calls emitted back-to-back
        share the wall clock.

        Cancellation is checked before every call and propagated, so a cancelled
        turn stops as soon as the in-flight batch settles.

        Args:
            tool_calls:  Mapping of tool_call_id → tool_call (model order).
            run_context: Unified runtime context for this run.
            request_id:  Traceability link to the triggering LLM request.
            chat_id:     Chat identifier for analytics.
            tool_cache:  Optional tool result cache for this conversation.

        Returns:
            List of ``(tool_id, tool_call, result)`` in the ORIGINAL model
            order, whatever order the calls actually finished in.
        """
        calls: List[Tuple[str, Dict[str, Any]]] = list(tool_calls.items())
        if not calls:
            return []

        parallelism = max(1, int(getattr(self, "tool_parallelism", 1) or 1))
        batches = plan_tool_batches(calls, self._tool_is_exclusive)

        if len(calls) > 1:
            logger.info(
                "SmolAgent: %d tool call(s) scheduled in %d batch(es) "
                "(parallelism=%d): %s",
                len(calls),
                len(batches),
                parallelism,
                describe_batches(batches),
            )

        results: List[Tuple[str, Dict[str, Any], Union[str, ToolResponse]]] = []
        semaphore = asyncio.Semaphore(parallelism)

        for batch in batches:
            if len(batch) == 1 or parallelism == 1:
                for tool_id, tool_call in batch:
                    results.append(
                        (
                            tool_id,
                            tool_call,
                            await self._execute_single_tool(
                                tool_call,
                                run_context=run_context,
                                request_id=request_id,
                                chat_id=chat_id,
                                tool_cache=tool_cache,
                            ),
                        )
                    )
                continue

            results.extend(
                await self._execute_tool_batch(
                    batch,
                    semaphore=semaphore,
                    run_context=run_context,
                    request_id=request_id,
                    chat_id=chat_id,
                    tool_cache=tool_cache,
                )
            )

        return results

    async def _execute_single_tool(
        self,
        tool_call: Dict[str, Any],
        run_context: AgentRunContext,
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
        tool_cache: Optional[ToolCache] = None,
    ) -> Union[str, ToolResponse]:
        """
        Execute one tool call after a cancellation checkpoint.

        The checkpoint is taken here (and again inside :meth:`_execute_tool`) so
        a tool is never STARTED once the run is cancelled, even when several
        calls are in flight.

        Args:
            tool_call:   Dict with keys ``id``, ``function``, ``arguments``.
            run_context: Unified runtime context for this run.
            request_id:  Traceability link to the triggering LLM request.
            chat_id:     Chat identifier for analytics.
            tool_cache:  Optional tool result cache for this conversation.

        Returns:
            The tool result (string or :class:`ToolResponse`); ``_execute_tool``
            never raises for tool errors.

        Raises:
            AgentCancelled: When the run was cancelled.
        """
        run_context.checkpoint()
        return await self._execute_tool(
            tool_call,
            request_id=request_id,
            chat_id=chat_id,
            run_context=run_context,
            tool_cache=tool_cache,
        )

    async def _execute_tool_batch(
        self,
        batch: List[Tuple[str, Dict[str, Any]]],
        run_context: AgentRunContext,
        semaphore: "asyncio.Semaphore",
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
        tool_cache: Optional[ToolCache] = None,
    ) -> List[Tuple[str, Dict[str, Any], Union[str, ToolResponse]]]:
        """
        Run the independent calls of *batch* concurrently.

        Every call is its own task, bounded by *semaphore* so a wide batch does
        not spawn unbounded threads/requests on a shared server. Results are
        returned in the batch order, which is what keeps the conversation
        (``assistant.tool_calls`` followed by one ``tool`` message per call)
        identical to sequential execution.

        Args:
            batch:       ``(tool_id, tool_call)`` pairs to run concurrently.
            run_context: Unified runtime context for this run.
            semaphore:   Concurrency limiter shared by the whole round.
            request_id:  Traceability link to the triggering LLM request.
            chat_id:     Chat identifier for analytics.
            tool_cache:  Optional tool result cache for this conversation.

        Returns:
            List of ``(tool_id, tool_call, result)`` in batch order.

        Raises:
            AgentCancelled: When the run was cancelled during the batch.
        """
        started = time.monotonic()

        async def run_one(
            tool_id: str, tool_call: Dict[str, Any]
        ) -> Union[str, ToolResponse]:
            async with semaphore:
                return await self._execute_single_tool(
                    tool_call,
                    run_context=run_context,
                    request_id=request_id,
                    chat_id=chat_id,
                    tool_cache=tool_cache,
                )

        tasks = [
            asyncio.create_task(
                run_one(tool_id, tool_call),
                name=f"smol-tool-{tool_call.get('function', tool_id)}",
            )
            for tool_id, tool_call in batch
        ]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)

        results: List[Tuple[str, Dict[str, Any], Union[str, ToolResponse]]] = []
        cancelled: Optional[BaseException] = None
        for (tool_id, tool_call), outcome in zip(batch, outcomes):
            if isinstance(outcome, BaseException):
                if isinstance(
                    outcome, (AgentCancelled, asyncio.CancelledError, CancelledError)
                ):
                    # Keep the first cancellation: the turn is aborting and its
                    # partial results are discarded by the caller anyway.
                    cancelled = cancelled or outcome
                    continue
                # ``_execute_tool`` converts tool errors into strings, so an
                # escaping exception is an internal failure: hand it to the
                # model as a tool error instead of aborting the whole round.
                logger.exception(
                    "SmolAgent: tool '%s' crashed in a parallel batch",
                    tool_call.get("function"),
                )
                outcome = (
                    f"Error executing tool '{tool_call.get('function')}': {outcome}"
                )
            results.append((tool_id, tool_call, outcome))

        logger.info(
            "SmolAgent: %d tool(s) executed in parallel in %.0fms: %s",
            len(batch),
            (time.monotonic() - started) * 1000,
            ", ".join(str(call.get("function")) for _, call in batch),
        )

        if cancelled is not None:
            raise cancelled
        return results

    async def _execute_tool(
        self,
        tool_call: Dict[str, Any],
        run_context: AgentRunContext,
        request_id: Optional[str] = None,
        chat_id: Optional[str] = None,
        tool_cache: Optional[ToolCache] = None,
    ) -> Union[str, ToolResponse]:
        """
        Execute a single tool call and return its output.

        Emits ``TOOL_START`` / ``TOOL_END`` / ``TOOL_ERROR`` / ``TOOL_LOGS`` 
        events on the run context. Event payloads carry the ``tool_call_id``,
        the parsed JSON request args (``args``) and a truncated ``result`` 
        preview so listeners can render tool executions as chat messages. The
        ``TOOL_END`` event also carries the dual-response tool's user-facing
        ``output`` (``ToolResponse.user_response``) which listeners attach to the
        response message as a collapsible property instead of merging it into the
        chat content. Tool logs are emitted for forensic audit trail. Errors never
        propagate to the caller: ALL exceptions are caught and returned as error
        strings so the model can react to failed tool invocations and never
        receives an empty tool message that would cause it to repeat the same call.

        Results are cached by tool name + parameters hash for reuse within
        the conversation.

        Tools can return either:
            - str: Traditional single-response (used for LLM context only)
            - ToolResponse: Dual-response; user_response is surfaced as the
              collapsible ``TOOL_END`` output property, llm_response goes to the
              model only. ToolResponse can include logs for forensic audit trail
              and a cost (cxjcoins) which is summed into the response/chat cost.

        Tools declaring ``session: True`` in their settings receive the session
        as ``session`` argument when their signature accepts it (e.g.
        ``profile_learning`` needs it to resolve the user).

        Args:
            tool_call:   Dict with keys ``id``, ``function``, ``arguments``.
            run_context: Unified runtime context for this run.
            request_id:  Traceability link to the triggering LLM request.
            chat_id:     Chat identifier for analytics.
            tool_cache:  Optional tool result cache for this conversation.

        Returns:
            The tool result as a string or ToolResponse object.
            Never returns None.

        Raises:
            AgentCancelled: If cancellation was requested before execution.
        """
        # Safe abort point before spending time on a tool.
        run_context.checkpoint()

        func_name: str = tool_call["function"]
        tool_call_id: Optional[str] = tool_call.get("id")
        params = self._parse_tool_arguments(tool_call.get("arguments"), func_name)
        # Cache identity is the MODEL-visible arguments ONLY. The params dict is
        # mutated below (settings/session/chat_id/tool_cache injection) and a
        # tool may also mutate its nested arguments; using the mutated dict
        # would store the result under a key the loop lookup (which parses the
        # model arguments) can never match, silently disabling the tool cache
        # for every project tool.
        cache_params: Dict[str, Any] = copy.deepcopy(params)
        tool = next(
            (t for t in self.tools if t["tool_json"]["function"]["name"] == func_name),
            None,
        )

        success = True
        error_message: Optional[str] = None
        timed_out: bool = False
        tool_timeout_seconds: float = 0.0
        result_preview: str = ""
        result: Union[str, ToolResponse] = ""
        tool_start = time.monotonic()
        tool_started_at = time.time()
        # Emit a COPY of the parsed args: `params` is mutated later (settings
        # injection) and listeners may keep a reference to the payload.
        run_context.emit(
            AgentEventType.TOOL_START,
            tool=func_name,
            tool_call_id=tool_call_id,
            args=dict(params),
            started_at=_iso_utc(tool_started_at),
        )

        try:
            if tool is None:
                success = False
                error_message = f"Tool '{func_name}' not found"
                logger.warning("SmolAgent: %s", error_message)
                return error_message

            # SECRETS: resolve {{secret:NAME}} / {{env:NAME}} handles now, one
            # moment before the tool runs and AFTER TOOL_START was emitted with
            # the unresolved arguments -- so the event stream, the logs and the
            # cache key only ever hold handles. The value is injected into a
            # closed set of sinks (env/stdin); a handle anywhere else is refused
            # and the tool is not executed. See
            # codx/junior/security/ciso/vault.py
            secret_resolution = None
            try:
                from codx.junior.security.ciso import vault as secret_vault
                secret_resolution = secret_vault.resolve_for_tool(
                    params,
                    func_name,
                    step_id=str(tool_call_id or ""),
                    settings=self.settings,
                )
                if secret_resolution.error:
                    success = False
                    error_message = secret_resolution.error
                    logger.warning("SmolAgent: %s", error_message)
                    return error_message
                if secret_resolution.redactions:
                    params = secret_resolution.params
            except Exception as ex:
                # Never break a call that carries no handle. A failure here
                # leaves the handles unresolved (inert text), so it can leak
                # nothing; it is reported so it can be fixed.
                logger.warning("SmolAgent: secret resolution skipped: %s", ex)

            tool_settings: Dict[str, Any] = tool.get(
                "settings", {"project_settings": False, "async": False}
            )
            if tool_settings.get("project_settings"):
                params["settings"] = self.settings
            # Pass tool cache to tools so they can share state across calls
            # (e.g., file content modifications in apply_file_changes)
            # Only pass tool_cache if the tool function accepts it, to avoid
            # TypeError for tools that don't support this parameter (fixes
            # "project_structure() got an unexpected keyword argument 'tool_cache'")
            if tool_cache:
                try:
                    sig = inspect.signature(tool["tool_call"])
                    if "tool_cache" in sig.parameters:
                        params["tool_cache"] = tool_cache
                except (ValueError, TypeError):
                    pass
            # Tools that need the session (e.g. profile_learning resolves the
            # user to enforce the knowledge-admin permission) receive it only
            # when their signature declares it.
            if tool_settings.get("session") and self.session is not None:
                try:
                    sig = inspect.signature(tool["tool_call"])
                    if "session" in sig.parameters:
                        params["session"] = self.session
                except (ValueError, TypeError):
                    pass
            # Tools that act on the current conversation (browser sessions,
            # task tools...) receive the chat id when their signature declares
            # it. This is what links an AI-created browser session to the chat
            # the user is looking at, instead of relying on the model to know
            # the opaque chat id.
            if chat_id and "chat_id" not in params:
                try:
                    sig = inspect.signature(tool["tool_call"])
                    if "chat_id" in sig.parameters:
                        params["chat_id"] = chat_id
                except (ValueError, TypeError):
                    pass
            # Tools that run their own model loop (delegated browser-use agent)
            # declare ``llm_model``: they must use the model this turn resolved
            # (chat ``llm_model`` > profile model > project default), exactly
            # like this agent does. The model cannot override it from the
            # arguments: the schema does not expose the parameter.
            if tool_settings.get("inject_llm_model"):
                try:
                    sig = inspect.signature(tool["tool_call"])
                    if "llm_model" in sig.parameters:
                        params["llm_model"] = self.model
                except (ValueError, TypeError):
                    pass
            # Tools that spend money on the user's behalf (delegated browser-use
            # runs) declare ``user``: the LLM gateway checks that user's wallet
            # and records the usage under their name. The authenticated user
            # always wins over anything the model put in the arguments.
            if tool_settings.get("inject_user"):
                try:
                    sig = inspect.signature(tool["tool_call"])
                    if "user" in sig.parameters:
                        params["user"] = self.user
                except (ValueError, TypeError):
                    pass

            logger.info(
                "SmolAgent: executing tool '%s' with params %s",
                func_name,
                list(params.keys()),
            )
            # A hanging tool must never block the whole turn/process: sync
            # tools run in a daemon thread, async tools are awaited with a hard
            # timeout. The model receives a normal tool error on timeout and can
            # continue with a different strategy.
            tool_timeout_seconds = self._tool_timeout_seconds(tool_settings)
            is_async_tool = bool(
                tool_settings.get("async")
                or tool_settings.get("is_async")
                or inspect.iscoroutinefunction(tool["tool_call"])
            )
            if tool_timeout_seconds > 0:
                logger.debug(
                    "SmolAgent: tool '%s' has a %ss timeout",
                    func_name,
                    tool_timeout_seconds,
                )
            result = await self._await_with_cancellation(
                self._invoke_tool(
                    func=tool["tool_call"],
                    params=params,
                    is_async=is_async_tool,
                    timeout_seconds=tool_timeout_seconds,
                    func_name=func_name,
                ),
                run_context,
            )

            # Redaction net (belt and braces): a tool echoes its environment, a
            # URL it called or an error message. Mask every resolved value
            # BEFORE the preview, the cache write, the events and the model see
            # it. The control is that the value never got into a string at all;
            # this is the net for the tool's own output.
            if secret_resolution is not None and secret_resolution.redactions:
                result = secret_vault.redact_result(result, secret_resolution.redactions)

            # Build result_preview for the TOOL_END event payload.
            if isinstance(result, ToolResponse):
                result_preview = (result.llm_response or "")[:TOOL_RESULT_PREVIEW_MAX_CHARS]
            else:
                result_str = result if isinstance(result, str) else json.dumps(result)
                result_preview = result_str[:TOOL_RESULT_PREVIEW_MAX_CHARS]

            # Cache the result before returning (stateful tools opt out).
            if tool_cache and self._tool_is_cacheable(func_name):
                tool_cache.set(func_name, cache_params, result, success=True)

            # A successful mutation invalidates every cached read/search of
            # this run: a later call must observe the new file state instead of
            # a pre-write cached result.
            if tool_cache and _tool_invalidates_cache(func_name):
                tool_cache.clear()
                logger.info(
                    "SmolAgent: tool '%s' changed state; tool cache cleared",
                    func_name,
                )

            return result

        except asyncio.TimeoutError:
            # The tool exceeded its timeout. The sync worker thread is daemon
            # and left to finish on its own (a blocking Python call cannot be
            # killed); the turn is not blocked waiting for it. The model gets a
            # clear error so it can adapt instead of re-issuing the same call.
            success = False
            timed_out = True
            error_message = (
                f"Tool '{func_name}' timed out after "
                f"{tool_timeout_seconds:g}s and was aborted. The operation may "
                "still be finishing in the background; check its effect before "
                "retrying."
            )
            error_result = f"Error executing tool '{func_name}': {error_message}"
            logger.error("SmolAgent: %s", error_message)

            if tool_cache and self._tool_is_cacheable(func_name):
                tool_cache.set(func_name, cache_params, error_result, success=False)

            # A timed-out mutation may have changed files partially: never
            # trust cached reads after one.
            if tool_cache and _tool_invalidates_cache(func_name):
                tool_cache.clear()

            return error_result

        except Exception as ex:
            # Catch ALL exceptions (not just OSError/ValueError/TypeError/RuntimeError)
            # so the model always receives a non-empty error string and never
            # re-issues the same tool call due to a missing tool message.
            success = False
            error_message = str(ex)
            error_result = f"Error executing tool '{func_name}': {ex}"
            logger.exception("SmolAgent: error executing tool '%s'", func_name)

            # Cache the error result too so we don't re-execute a failing tool
            if tool_cache and self._tool_is_cacheable(func_name):
                tool_cache.set(func_name, cache_params, error_result, success=False)

            # A failed mutation may still have changed files partially: never
            # trust cached reads after one.
            if tool_cache and _tool_invalidates_cache(func_name):
                tool_cache.clear()

            return error_result

        finally:
            duration_ms = (time.monotonic() - tool_start) * 1000
            duration_seconds = duration_ms / 1000.0
            tool_finished_at = time.time()
            # One line per tool invocation with the WALL-CLOCK window it occupied
            # plus its duration: this is what makes a time frame possible (when
            # did the tool run, how long did it take) without correlating several
            # log sources by hand.
            logger.info(
                "SmolAgent: tool '%s' %s started_at=%s finished_at=%s "
                "duration_ms=%.0f timeout_s=%s chat_id=%s request_id=%s run=%s",
                func_name,
                "ok" if success else ("timed_out" if timed_out else "error"),
                _iso_utc(tool_started_at),
                _iso_utc(tool_finished_at),
                duration_ms,
                f"{tool_timeout_seconds:g}" if tool_timeout_seconds else "none",
                chat_id,
                request_id,
                run_context.run_id,
            )

            if success:
                # Surface the dual-response tool's user-facing output on the
                # TOOL_END event. The ChatEventBridge stores it on the response
                # message as a collapsible property (``ToolEvent.output``)
                # instead of merging it into the chat content, so clients decide
                # how to render it.
                tool_output: Optional[str] = (
                    result.user_response
                    if isinstance(result, ToolResponse) and result.user_response
                    else None
                )
                run_context.emit(
                    AgentEventType.TOOL_END,
                    tool=func_name,
                    tool_call_id=tool_call_id,
                    started_at=_iso_utc(tool_started_at),
                    finished_at=_iso_utc(tool_finished_at),
                    duration_ms=duration_ms,
                    result=result_preview,
                    output=tool_output,
                )
                
                # Emit tool logs if ToolResponse has any
                if isinstance(result, ToolResponse) and result.logs:
                    run_context.emit(
                        AgentEventType.TOOL_LOGS,
                        tool=func_name,
                        tool_call_id=tool_call_id,
                        logs=result.logs,
                    )
            else:
                run_context.emit(
                    AgentEventType.TOOL_ERROR,
                    tool=func_name,
                    tool_call_id=tool_call_id,
                    started_at=_iso_utc(tool_started_at),
                    finished_at=_iso_utc(tool_finished_at),
                    duration_ms=duration_ms,
                    error=error_message,
                    timeout=timed_out,
                    timeout_seconds=tool_timeout_seconds,
                )

            # Archive the tool call execution with complete forensic data
            try:
                analytics = _get_analytics()
                # Sanitize params to remove non-serializable objects (asyncio.Future, etc.)
                sanitized_params = self._sanitize_for_serialization(dict(params))
                sanitized_result = self._sanitize_for_serialization(
                    result if isinstance(result, (str, dict, list)) else str(result)
                )
                
                # Extract complete tool definition for forensic audit trail
                # This is the exact tool schema that was sent to the LLM model
                tool_definition = self._get_tool_definition(func_name)
                
                # Extract logs from ToolResponse if present
                tool_logs = []
                if isinstance(result, ToolResponse) and result.logs:
                    tool_logs = result.logs
                
                analytics.record_tool_call_message(
                    message_id=str(uuid.uuid4()),
                    chat_id=chat_id or "",
                    tool_call_id=tool_call_id or "",
                    tool_name=func_name,
                    username=self.user.username if self.user else "anonymous",
                    project_name=self.settings.project_name or "",
                    project_id=getattr(self.settings, "project_id", "") or "",
                    request_args=sanitized_params,  # Complete parsed arguments
                    result=sanitized_result,  # Complete execution result
                    result_sent_to_model=_normalise_tool_result(result, func_name),  # What model saw
                    success=success,
                    error_message=error_message,
                    duration_seconds=duration_seconds,
                    cached=False,
                    tool_definition=tool_definition,  # FORENSIC: Complete tool schema
                    tool_logs=tool_logs,  # FORENSIC: Tool execution logs
                )
            except Exception as ex:
                # Never let the forensic archive (which may race with a
                # timed-out tool still running in its daemon thread) break the
                # turn.
                logger.warning("SmolAgent: failed to archive tool call message: %s", ex)

            self._record_tool_usage(
                tool_name=func_name,
                time_taken=duration_seconds,
                success=success,
                error_message=error_message,
                chat_id=chat_id,
                request_id=request_id,
            )

            # Harness time frame: a harness turn registers the invocation in the
            # append-only harness journal (start, end, duration) so the UI can
            # build a per-run timeline without parsing the application logs.
            if getattr(self, "harness", False):
                try:
                    from codx.junior.harness.audit import record_audit

                    record_audit(
                        str(getattr(self.settings, "codx_path", "") or ""),
                        "tool_call",
                        tool=func_name,
                        tool_call_id=tool_call_id,
                        chat_id=chat_id,
                        request_id=request_id,
                        started_at=_iso_utc(tool_started_at),
                        finished_at=_iso_utc(tool_finished_at),
                        duration_ms=round(duration_ms, 1),
                        status="ok" if success else "error",
                        timed_out=timed_out,
                    )
                except Exception as ex:  # audit must never break the turn
                    logger.debug("SmolAgent: could not audit tool timing: %s", ex)

    # ── Tool usage summary (generated only when the tool loop breaks) ──────────

    @staticmethod
    def _collect_tool_usage(
        openai_messages: List[Dict[str, Any]]
    ) -> List[Dict[str, str]]:
        """
        Extract the tool calls executed during this run and their results.

        Only messages produced by this run are present in *openai_messages*
        (the original conversation carries no tool messages), so every
        ``assistant.tool_calls`` / ``tool`` pair gathered here belongs to the
        current run, whether it was executed or served from the cache.

        Args:
            openai_messages: Current OpenAI-format conversation history.

        Returns:
            List of ``{"name", "args", "result"}`` dicts in execution order.
        """
        pending: Dict[Optional[str], Dict[str, str]] = {}
        usages: List[Dict[str, str]] = []

        for msg in openai_messages:
            role = msg.get("role")
            if role == "assistant" and msg.get("tool_calls"):
                for call in msg["tool_calls"]:
                    fn = call.get("function") or {}
                    pending[call.get("id")] = {
                        "name": fn.get("name", ""),
                        "args": fn.get("arguments", ""),
                    }
            elif role == "tool":
                info = pending.pop(msg.get("tool_call_id"), None)
                if info is not None:
                    info["result"] = msg.get("content", "")
                    usages.append(info)

        return usages

    def _build_tool_usage_prompt(
        self,
        openai_messages: List[Dict[str, Any]],
        tool_usages: List[Dict[str, str]],
        loop_error: str,
    ) -> str:
        """
        Build the user prompt for the tool usage summary request.

        Includes the original request, why the run stopped, and a truncated
        listing of the executed tools with their results.

        Args:
            openai_messages: Current OpenAI-format conversation history.
            tool_usages:     Collected tool usages (see :meth:`_collect_tool_usage`).
            loop_error:      The LoopGuard message that stopped the run.

        Returns:
            The prompt content for the summary request.
        """
        task = ""
        for msg in openai_messages:
            content = msg.get("content")
            if msg.get("role") == "user" and isinstance(content, str) and content.strip():
                task = content.strip()[:TOOL_ANALYSIS_TASK_MAX_CHARS]
                break

        lines: List[str] = []
        for idx, usage in enumerate(tool_usages, start=1):
            result = (usage.get("result") or "")[:TOOL_ANALYSIS_RESULT_MAX_CHARS]
            lines.append(
                f"{idx}. {usage['name']}({usage['args']})\n   -> {result}"
            )
        tools_block = "\n".join(lines) if lines else "(no tools were executed)"

        return (
            "## User request\n"
            f"{task}\n\n"
            "## Why the run stopped\n"
            f"{loop_error}\n\n"
            "## Tools executed this run (name, arguments, result)\n"
            f"{tools_block}\n\n"
            "Write the summary now, following the system instructions."
        )

    @staticmethod
    def _tool_usage_fallback(tool_usages: List[Dict[str, str]]) -> str:
        """
        Build the deterministic fallback used when no model summary is available.

        Still records the tools already executed AND a bounded excerpt of what
        each one returned, so the next iteration can continue from the evidence
        instead of re-running the calls. Identical calls are collapsed. This is
        the safety net for the "tool limit reached, start over" failure: the
        concrete findings must survive even when the analysis model is
        unavailable.

        Args:
            tool_usages: Collected tool usages.

        Returns:
            Markdown fallback block (without the heading).
        """
        lines: List[str] = ["", TOOL_ANALYSIS_FALLBACK_NOTE, ""]

        # Collapse identical (name, arguments) calls; the latest result wins.
        collapsed: Dict[Tuple[str, str], Dict[str, str]] = {}
        repeats: Dict[Tuple[str, str], int] = {}
        for usage in tool_usages:
            key = (usage.get("name", ""), usage.get("args", ""))
            collapsed[key] = usage
            repeats[key] = repeats.get(key, 0) + 1

        # Keep the block bounded: this is a fallback, not a transcript.
        total_budget = 8_000
        items = list(collapsed.items())
        for index, ((name, args), usage) in enumerate(items):
            rendered_args = (args or "").strip()
            if len(rendered_args) > 240:
                rendered_args = rendered_args[:240] + "…"

            result = (usage.get("result") or "").strip()
            if len(result) > 600:
                result = result[:360].rstrip() + "\n…\n" + result[-200:].lstrip()

            entry = f"- `{name}({rendered_args})`"
            if repeats[(name, args)] > 1:
                entry += f" (called {repeats[(name, args)]}x; latest shown)"
            if result:
                entry += "\n  " + result.replace("\n", "\n  ")

            if total_budget - len(entry) < 0:
                remaining = len(items) - index
                lines.append(f"- … {remaining} more tool call(s) omitted")
                break

            lines.append(entry)
            total_budget -= len(entry)

        return "\n".join(lines)

    @staticmethod
    def _build_loop_limit_notice(
        loop_error: str,
        policy: EffortPolicy,
        max_iterations: Optional[int] = None,
    ) -> str:
        """
        Explain a graceful LoopGuard stop and how to get a bigger budget.

        The tool-usage summary alone looks like a normal closing section; the
        user cannot tell that the turn was cut by the round limit nor how to
        continue with more effort. The notice names the limit and the profile
        that changes it.

        Args:
            loop_error:    Message produced by :class:`LoopGuard`.
            policy:        Effort policy that was applied to the turn.
            max_iterations: Effective round limit (profile effort or tier).

        Returns:
            Markdown block to append to the assistant answer.
        """
        tier = getattr(policy, "name", "default")
        rounds = max_iterations or getattr(policy, "max_iterations", None)
        rounds_text = f"{rounds} model rounds" if rounds else "a limited number of model rounds"
        if tier == "default":
            hint = (
                f"This task ran as a **plain chat** ({rounds_text}, no "
                "continuation). Add the `codx-junior` profile for the agile "
                "tier, or `codx-junior-max` for the max tier, to the task's "
                "profiles — or mention `@codx-junior-max` in your message. "
                "The round limit comes from the profile's `effort` block; "
                "raise `effort.max_iterations` there if it is not enough."
            )
        elif tier == "agile":
            hint = (
                "The configured round budget and the agile continuations are "
                "exhausted. Add `codx-junior-max` to the task (or mention "
                "`@codx-junior-max`) for the max tier, or raise the "
                "profile's `effort.max_iterations`."
            )
        else:
            hint = (
                "The configured round budget and the max-tier continuations "
                "are exhausted. Split the task, raise the profile's "
                "`effort.max_iterations`, or ask me to continue in a follow-up "
                "turn."
            )
        return (
            "\n\n---\n\n"
            f"> ⏸ **Turn paused by the effort budget** — {loop_error}\n>\n"
            f"> {hint}\n"
        )

    def _summarize_tool_usage(
        self,
        openai_messages: List[Dict[str, Any]],
        loop_error: str,
        chat_id: Optional[str],
        session_id: Optional[str],
    ) -> str:
        """
        Produce a Markdown summary of the value of the tools used this run.

        Runs a single best-effort request against the project's knowledge/RAG
        model (``settings.get_rag_model()``) — intended for this kind of
        lightweight analysis and typically smaller/cheaper than the chat model.

        The request does NOT count towards the loop limits and its token usage
        is recorded separately with the ``tool-analysis`` tag. Any failure is
        swallowed and a deterministic fallback is returned instead, so this can
        never turn a graceful stop into a hard error. Failures ARE logged
        verbosely (model, endpoint, provider diagnostics and traceback).

        Args:
            openai_messages: Current OpenAI-format conversation history.
            loop_error:      The LoopGuard message that stopped the run.
            chat_id:         Chat identifier for analytics.
            session_id:      Session identifier for analytics.

        Returns:
            A ready-to-append Markdown block (heading included), or an empty
            string when there is nothing to report.
        """
        heading = f"\n\n---\n\n{TOOL_ANALYSIS_HEADING}\n\n"
        tool_usages = self._collect_tool_usage(openai_messages)

        # Resolve the knowledge/RAG model dedicated to analysis-type tasks.
        try:
            rag_model = self.settings.get_rag_model()
            rag_settings = self.settings.get_llm_settings(llm_model=rag_model)
        except Exception as ex:
            logger.warning(
                "SmolAgent: tool usage summary skipped, cannot resolve "
                "analysis model: %s",
                ex,
            )
            return heading + self._tool_usage_fallback(tool_usages) + "\n"

        # Nothing was executed (e.g. the breadth guard tripped on round 1):
        # emit only the deterministic fallback.
        if not tool_usages:
            return heading + self._tool_usage_fallback(tool_usages) + "\n"

        prompt = self._build_tool_usage_prompt(
            openai_messages=openai_messages,
            tool_usages=tool_usages,
            loop_error=loop_error,
        )

        try:
            client = OpenAI(
                api_key=rag_settings.api_key,
                base_url=rag_settings.api_url,
            )
            analysis_start = time.monotonic()
            response = client.chat.completions.create(
                model=rag_settings.model,
                stream=False,
                temperature=0,
                max_tokens=TOOL_ANALYSIS_MAX_TOKENS,
                messages=[
                    {"role": "system", "content": TOOL_ANALYSIS_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
            )
            summary = (response.choices[0].message.content or "").strip()

            self._record_tool_analysis_usage(
                rag_settings=rag_settings,
                usage=getattr(response, "usage", None),
                duration_seconds=time.monotonic() - analysis_start,
                chat_id=chat_id,
                session_id=session_id,
            )

            if summary:
                return f"{heading}{summary}\n"
            return heading + self._tool_usage_fallback(tool_usages) + "\n"
        except Exception as ex:
            # Best-effort request: log verbosely but never fail the run.
            self._log_ai_error(
                ex,
                phase="tool-analysis",
                chat_id=chat_id,
            )
            return heading + self._tool_usage_fallback(tool_usages) + "\n"

    def _record_tool_analysis_usage(
        self,
        rag_settings: Any,
        usage: Any,
        duration_seconds: float,
        chat_id: Optional[str],
        session_id: Optional[str],
    ) -> None:
        """
        Record token usage of the tool usage summary request (non-fatal).

        Tagged with ``tool-analysis`` and attributed to the analysis model so
        its cost is visible but separable from the main chat run.

        Args:
            rag_settings:    Resolved AISettings of the analysis model.
            usage:           Provider-reported usage (may be ``None``).
            duration_seconds: Wall-clock duration of the request.
            chat_id:         Chat identifier.
            session_id:      Session identifier.
        """
        try:
            input_tokens = getattr(usage, "prompt_tokens", 0) or 0
            output_tokens = getattr(usage, "completion_tokens", 0) or 0
            if not input_tokens and not output_tokens:
                return

            _get_analytics().record_token_usage(
                username=self.user.username if self.user else "anonymous",
                project_name=self.settings.project_name or "",
                project_id=getattr(self.settings, "project_id", "") or "",
                model=rag_settings.model,
                provider=rag_settings.provider or "",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                duration_seconds=duration_seconds,
                session_id=session_id,
                tags=TOOL_ANALYSIS_TAG,
                input_k_tokens_cxjcoins=getattr(
                    rag_settings, "input_k_tokens_cxjcoins", 0.0
                ) or 0.0,
                output_k_tokens_cxjcoins=getattr(
                    rag_settings, "output_k_tokens_cxjcoins", 0.0
                ) or 0.0,
                request_id=None,
                chat_id=chat_id,
                tokens_from_provider=True,
            )
        except Exception as ex:
            logger.warning(
                "SmolAgent: failed to record tool analysis usage (non-fatal): %s",
                ex,
            )

    # ── Cost tracking (Chat.estimation_cost) ───────────────────────────────────

    @staticmethod
    def _accumulated_chat_cost(current_chat: Optional[Any]) -> float:
        """
        Return the accumulated cost of the chat in cxjcoins.

        Prefers ``Chat.cost`` — the deletion-safe accumulator maintained by
        ``ChatManager`` (it is NOT reduced when messages are deleted). Falls
        back to summing the cost registered on the chat's messages for chats
        persisted before the accumulator existed.

        Args:
            current_chat: The Chat object in context (may be ``None``).

        Returns:
            Total cost in cxjcoins accumulated so far (0.0 when unknown).
        """
        if not current_chat:
            return 0.0

        accumulated = getattr(current_chat, "cost", None)
        if accumulated is not None and accumulated > 0:
            return float(accumulated)

        return sum(
            getattr(message, "cost", 0.0) or 0.0
            for message in (getattr(current_chat, "messages", None) or [])
        )

    @staticmethod
    def _tool_cost(tool_result: Any) -> float:
        """
        Return the cost in cxjcoins reported by a tool result.

        Tools that perform their own AI calls (or otherwise incur cost) can
        report it on the :class:`ToolResponse` ``cost`` field. The cost is
        summed into the iteration total (billed on the returned message) and
        the chat total (used to enforce ``Chat.estimation_cost``).

        Args:
            tool_result: The value returned by a tool (str, ToolResponse, ...).

        Returns:
            The reported cost in cxjcoins (0.0 when not a ToolResponse or unset).
        """
        if isinstance(tool_result, ToolResponse):
            try:
                return float(getattr(tool_result, "cost", 0.0) or 0.0)
            except (TypeError, ValueError):
                logger.warning(
                    "SmolAgent: ignoring invalid ToolResponse.cost value: %r",
                    getattr(tool_result, "cost", None),
                )
                return 0.0
        return 0.0

    def _compute_cost(
        self,
        usage_info: Any,
        content: str,
        openai_messages: List[Dict[str, Any]],
    ) -> RoundCost:
        """
        Compute the token usage and cost in cxjcoins of a single completion round.

        Uses the provider-reported usage when available, falling back to a
        token-count estimate otherwise. Only the input/output token prices of
        the active model (``AISettings``) are used, matching the pricing model
        used by the analytics subsystem.

        Args:
            usage_info:      Provider-reported usage for this round (may be ``None``).
            content:         Text generated in this round (for output fallback).
            openai_messages: Conversation history sent in this round (for input fallback).

        Returns:
            A :class:`RoundCost` with tokens and input/output costs in cxjcoins
            (zeroed when no pricing is configured).
        """
        input_price = getattr(self.llm_settings, "input_k_tokens_cxjcoins", 0.0) or 0.0
        output_price = getattr(self.llm_settings, "output_k_tokens_cxjcoins", 0.0) or 0.0
        if not input_price and not output_price:
            return RoundCost()

        input_tokens = getattr(usage_info, "prompt_tokens", 0) or 0
        output_tokens = getattr(usage_info, "completion_tokens", 0) or 0

        if not input_tokens:
            input_text = "\n".join(
                m.get("content", "")
                for m in openai_messages
                if isinstance(m.get("content"), str)
            )
            input_tokens = count_tokens(input_text, model=self.model)
        if not output_tokens and content:
            output_tokens = count_tokens(content, model=self.model)

        return RoundCost(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            input_cost_cxjcoins=(input_tokens / 1000.0) * input_price,
            output_cost_cxjcoins=(output_tokens / 1000.0) * output_price,
        )

    @staticmethod
    def _cost_limit_exceeded(
        current_chat: Optional[Any],
        chat_cost: float,
    ) -> bool:
        """
        Return True when the accumulated chat cost reached ``estimation_cost``.

        A limit is enforced only when ``Chat.estimation_cost`` is set to a
        positive value; ``None`` or non-positive values disable the limit.

        Args:
            current_chat: The Chat object in context (may be ``None``).
            chat_cost:    Accumulated chat cost in cxjcoins.

        Returns:
            True when the chat budget has been reached or exceeded.
        """
        if not current_chat:
            return False
        limit = getattr(current_chat, "estimation_cost", None)
        if limit is None or limit <= 0:
            return False
        return chat_cost >= limit

    @staticmethod
    def _parse_tool_arguments(raw_arguments: Any, func_name: str) -> Dict[str, Any]:
        """
        Parse tool arguments that may arrive as a JSON string or a dict.

        Handles all edge cases from streaming delta accumulation:
        - ``dict``   → returned as-is (already parsed)
        - ``str``    → JSON-decoded; empty string treated as ``{}``
        - ``None``   → treated as ``{}`` (key present but value is None)
        - anything else → logged and treated as ``{}``

        Args:
            raw_arguments: The raw arguments payload (may be None from streaming).
            func_name:     Tool name (for logging).

        Returns:
            A dict of parsed arguments (empty on parse failure or missing args).
        """
        # Already a dict — return as-is
        if isinstance(raw_arguments, dict):
            return raw_arguments

        # None means the streaming accumulator never received an arguments chunk
        if raw_arguments is None:
            logger.warning(
                "SmolAgent: tool '%s' received None arguments – treating as {}",
                func_name,
            )
            return {}

        if isinstance(raw_arguments, str):
            # Empty or whitespace-only string: no arguments provided
            stripped = raw_arguments.strip()
            if not stripped:
                logger.warning(
                    "SmolAgent: tool '%s' received empty arguments string – treating as {}",
                    func_name,
                )
                return {}
            try:
                parsed = json.loads(stripped)
                if not isinstance(parsed, dict):
                    logger.error(
                        "SmolAgent: tool '%s' arguments parsed to non-dict type %s "
                        "(raw=%r) – treating as {}",
                        func_name,
                        type(parsed).__name__,
                        stripped[:200],
                    )
                    return {}
                logger.debug(
                    "SmolAgent: tool '%s' arguments parsed successfully: keys=%s",
                    func_name,
                    list(parsed.keys()),
                )
                return parsed
            except json.JSONDecodeError as ex:
                logger.error(
                    "SmolAgent: cannot parse arguments for tool '%s': %s "
                    "(raw=%r)",
                    func_name,
                    ex,
                    stripped[:200],
                )
                return {}

        # Unexpected type — log and return empty
        logger.error(
            "SmolAgent: tool '%s' received unexpected arguments type %s "
            "(value=%r) – treating as {}",
            func_name,
            type(raw_arguments).__name__,
            str(raw_arguments)[:200],
        )
        return {}

    @staticmethod
    def _sanitize_for_serialization(obj: Any) -> Any:
        """
        Recursively sanitize an object to remove non-serializable items
        (e.g., asyncio.Future, coroutines, Pydantic models).

        Args:
            obj: Object to sanitize.

        Returns:
            Serialization-safe version of the object.
        """
        if obj is None or isinstance(obj, (str, int, float, bool)):
            return obj

        if isinstance(obj, Future):
            return f"<{type(obj).__name__}>"

        if inspect.iscoroutine(obj):
            return f"<{type(obj).__name__}>"

        if hasattr(obj, 'model_dump'):
            # Pydantic model
            try:
                return SmolAgent._sanitize_for_serialization(obj.model_dump())
            except Exception:
                return str(obj)

        if isinstance(obj, dict):
            return {
                SmolAgent._sanitize_for_serialization(k): SmolAgent._sanitize_for_serialization(v)
                for k, v in obj.items()
            }

        if isinstance(obj, (list, tuple)):
            return [SmolAgent._sanitize_for_serialization(item) for item in obj]

        try:
            json.dumps(obj)
            return obj
        except (TypeError, ValueError):
            return str(obj)

    # ── Request building helpers ───────────────────────────────────────────────

    def _apply_reasoning_kwargs(
        self,
        kwargs: Dict[str, Any],
        effort_policy: Optional[EffortPolicy] = None,
    ) -> Dict[str, Any]:
        """
        Translate the configured reasoning controls into provider request fields.

        The Harness exposes a per-model reasoning effort (``off``/``low``/
        ``high``/``max``) and an explicit thinking switch. The active harness
        effort is the fallback: ``codx-junior`` selects ``high`` and
        ``codx-junior-max`` selects ``max``, so both profiles behave like the
        matching DSH effort out of the box. A model/provider value always wins.

        DeepSeek's OpenAI-compatible endpoint takes the switch in ``extra_body``
        (``thinking: {type: disabled}``) and the effort as ``reasoning_effort``.
        For other OpenAI-compatible reasoning models only ``reasoning_effort``
        is sent; the DeepSeek-specific ``thinking`` field is never forwarded.

        Args:
            kwargs: Request kwargs being built (mutated and returned).
            effort_policy: Resolved effort of the turn; its ``reasoning_effort``
                is used when the model/provider does not define one.

        Returns:
            The same dict with the reasoning fields applied.
        """
        effort = str(
            getattr(self.llm_settings, "reasoning_effort", "") or ""
        ).strip().lower()
        thinking = str(
            getattr(self.llm_settings, "thinking", "") or ""
        ).strip().lower()
        if not effort and effort_policy is not None:
            effort = str(effort_policy.reasoning_effort or "").strip().lower()

        if not effort and not thinking:
            return kwargs

        if thinking in ("disabled", "off", "false", "0"):
            effort = "off"
        elif thinking in ("enabled", "on", "true", "1") and effort in ("", "auto"):
            # Thinking is on but no explicit/profile effort was selected: let
            # the provider use its own default (no reasoning_effort field).
            effort = ""

        deepseek = self._uses_thinking_dialect([])
        if effort and deepseek and effort not in {"off", "low", "high", "max"}:
            logger.warning(
                "SmolAgent: invalid reasoning_effort %r for DeepSeek; "
                "expected off/low/high/max (ignored)",
                effort,
            )
            effort = ""

        if deepseek:
            extra_body = dict(kwargs.get("extra_body") or {})
            if effort == "off":
                extra_body["thinking"] = {"type": "disabled"}
                kwargs.pop("reasoning_effort", None)
            else:
                extra_body["thinking"] = {"type": "enabled"}
                if effort:
                    kwargs["reasoning_effort"] = effort
            kwargs["extra_body"] = extra_body
        elif effort and effort != "off":
            # OpenAI-style providers understand reasoning_effort; ``off`` is
            # expressed by simply not sending the field.
            kwargs["reasoning_effort"] = effort

        return kwargs

    def _build_request_kwargs(
        self,
        selected_tools: List[str],
        profile_names: Optional[List[str]] = None,
        orchestration_info: Optional[Dict[str, Any]] = None,
        effort_policy: Optional[EffortPolicy] = None,
    ) -> Dict[str, Any]:
        """
        Build the base kwargs for the OpenAI completion request.

        Tools are filtered by scope: global scope tools are always included
        regardless of selected_tools, while chat scope tools are selectively
        included based on the request configuration.

        CHANGED: the profile tools are added by the AGENT, not by the profile
        definition. ``profile_knowledge_search`` is enabled whenever profiles
        take part in the turn and ``profile_learning`` only for users allowed to
        change what profiles learn (see :meth:`_profile_tools_for_run`).

        ADDED — orchestration tools: a run supervisor receives ``orchestrator``;
        a worker card receives the baseline project toolset and never the
        orchestrator (see :meth:`_orchestration_tools_for_run`). Like the
        profile tools, they are decided per run by the agent and are not part of
        the profile definition.

        Args:
            selected_tools: Names of chat-scoped tools enabled for this
                           conversation. Global scope tools are added
                           automatically.
            profile_names:  Profiles taking part in the turn.
            orchestration_info: Parsed internal ``orchestration`` header.

        Returns:
            Dict of request kwargs (model, stream, tools, temperature).
        """
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        self._apply_reasoning_kwargs(kwargs, effort_policy=effort_policy)

        # ``temperature`` is optional: a stored null/blank value (most current
        # models no longer accept the parameter) and the legacy 0 marker both
        # mean "do not send the field" (see ``coerce_temperature``).
        temperature = coerce_temperature(
            getattr(self.llm_settings, "temperature", None)
        )
        if temperature:
            kwargs["temperature"] = temperature
        else:
            logger.debug(
                "SmolAgent: omitting temperature (model %s does not define one)",
                self.model,
            )

        # A plain completion never receives tool schemas: there is no tool
        # loop for it, so a tool call would be unexecutable.
        if not self.harness:
            return kwargs

        # Collect all enabled tools: global scope tools (always) + selected
        # chat scope tools + the profile tools decided for this run.
        selected_tool_set: Set[str] = set(selected_tools) if selected_tools else set()

        # Expand the all-tools marker: a profile (the codx-junior harness) may
        # grant every tool at once. Tools managed per run by the agent
        # (profile knowledge write/read) are never granted by an allowlist, so
        # the marker cannot smuggle them past the user rights checks.
        if ALL_TOOLS_MARKER in selected_tool_set:
            selected_tool_set = set(expand_tool_allowlist(selected_tool_set))
            logger.info("SmolAgent: expanded all-tools marker (%d tools)", len(selected_tool_set))

        profile_tools = self._profile_tools_for_run(profile_names or [])
        if profile_tools:
            selected_tool_set.update(profile_tools)
            logger.info(
                "SmolAgent: injecting profile tools %s for profiles %s",
                profile_tools,
                profile_names,
            )

        # MCP tools are project-scoped and named mcp_<server>_<tool>. They are
        # only loaded when a profile explicitly grants one (or mcp_<server>_*),
        # so a project can register a CRM without every profile seeing it.
        mcp_tool_names = self._load_mcp_tools(selected_tool_set)
        if mcp_tool_names:
            selected_tool_set.update(mcp_tool_names)
            logger.info("SmolAgent: injecting MCP tools %s", mcp_tool_names)

        orchestration_tools = self._orchestration_tools_for_run(orchestration_info)
        if orchestration_tools:
            selected_tool_set.update(orchestration_tools)
            logger.info(
                "SmolAgent: injecting orchestration tools %s (role=%s)",
                orchestration_tools,
                (orchestration_info or {}).get("role"),
            )

        # Never let a profile definition smuggle a control tool into the wrong
        # role: a worker must not plan (recursive orchestration), and a
        # supervisor must not run a synchronous delegate from inside the run
        # loop (its work is the plan itself).
        if orchestration_info:
            role = orchestration_info.get("role")
            if role == "supervisor":
                selected_tool_set.discard(ORCHESTRATION.DELEGATE_TOOL)
            elif role == "worker":
                selected_tool_set.discard(ORCHESTRATION.ORCHESTRATOR_TOOL)
                selected_tool_set.discard(ORCHESTRATION.DELEGATE_TOOL)

        # Project atlas policy: the atlas tools are always available when the
        # atlas is enabled. Discovery is atlas-only (grep/glob/search are not
        # registered anymore), so this gate grants them to every profile that
        # can read project files, including a profile saved with "*".
        selected_tool_set = apply_atlas_policy(
            selected_tool_set, getattr(self, "settings", None)
        )

        # ── Role policy (LAST step: subtract only) ────────────────────────────
        # The role of the authenticated account decides which tools the
        # assistant may call for it, even when the profile of the turn grants
        # "*". Running it after every other rule is what makes the guarantee
        # real: no profile, marker or MCP server can widen it. The global-scope
        # tools bypass the allowlist above, so they are part of the candidates.
        role_id = str(getattr(self.user, "role", "") or "") if self.user else ""
        role_tool_names: Optional[Set[str]] = None
        if role_id:
            try:
                from codx.junior.security.user_roles import apply_role_tool_policy

                role_candidates = set(selected_tool_set)
                role_candidates.update(
                    tool["tool_json"]["function"]["name"]
                    for tool in self.tools
                    if tool.get("settings", {}).get("scope", TOOL_SCOPE_CHAT)
                    == TOOL_SCOPE_GLOBAL
                )
                role_tool_names = apply_role_tool_policy(role_candidates, role_id)
                logger.info(
                    "SmolAgent: role '%s' grants %d of %d candidate tools",
                    role_id,
                    len(role_tool_names),
                    len(role_candidates),
                )
            except Exception as ex:  # pragma: no cover - defensive
                # ``apply_role_tool_policy`` resolves a fallback profile and does
                # not raise; if it ever does, the turn keeps today's behaviour
                # instead of losing every tool.
                logger.error(
                    "SmolAgent: cannot apply the tool policy of role '%s': %s",
                    role_id,
                    ex,
                )

        enabled_tools: List[Dict[str, Any]] = []

        for tool in self.tools:
            tool_name: str = tool["tool_json"]["function"]["name"]
            tool_scope: str = tool.get("settings", {}).get("scope", TOOL_SCOPE_CHAT)

            # The role is a hard deny: a tool it does not grant is never sent to
            # the provider, global scope or not.
            if role_tool_names is not None and tool_name not in role_tool_names:
                logger.debug(
                    "SmolAgent: role '%s' does not grant tool '%s'", role_id, tool_name
                )
                continue

            # Include tool if it's global or explicitly selected.
            if tool_scope == TOOL_SCOPE_GLOBAL or tool_name in selected_tool_set:
                enabled_tools.append(tool["tool_json"])
                if tool_scope == TOOL_SCOPE_GLOBAL:
                    logger.debug(
                        "SmolAgent: including global scope tool '%s'", tool_name
                    )

        if enabled_tools:
            kwargs["tools"] = enabled_tools

        return kwargs

    @staticmethod
    def _make_callback_sender(
        callbacks: Optional[List[Callable[[str], None]]],
        flush_seconds: Optional[float] = None,
    ) -> Callable[[str, bool], None]:
        """
        Return a closure that batches streamed chunks and flushes the FULL
        ACCUMULATED response to callbacks.

        The argument passed to ``send_callback`` is treated as a **delta**
        (a new chunk). It is appended to the internal buffer/accumulator and
        the FULL accumulated response is emitted on flush. Callers MUST NOT
        pass content that has already been sent — doing so would re-emit it.

        flowchart TD
            A[chunk arrives] --> B[Append to buffer]
            B --> C{flush or interval elapsed?}
            C -->|No| D[Return - keep buffering]
            C -->|Yes| E[Move buffer into accumulated]
            E --> F[Join FULL accumulated content]
            F --> G[Invoke callbacks with full content]

        Args:
            callbacks: Callables accepting a str containing the FULL response
                       accumulated so far (may be ``None``).

        Returns:
            A ``send_callback(chunk, flush)`` function.
        """
        # The default keeps the normal chat persistence cadence (once per
        # second). A voice turn needs the stream immediately to speak the first
        # sentence while the model is still generating, so it asks for a much
        # shorter interval; the value is clamped to avoid a callback storm.
        try:
            interval = (
                float(flush_seconds)
                if flush_seconds is not None
                else CALLBACK_FLUSH_SECONDS
            )
        except (TypeError, ValueError):
            interval = CALLBACK_FLUSH_SECONDS
        interval = max(0.02, min(interval, CALLBACK_FLUSH_SECONDS))

        state: Dict[str, Any] = {
            "buffer": [],        # chunks pending since the last flush
            "accumulated": [],   # ALL chunks flushed so far (full response)
            "ts": datetime.now(),
        }

        def send_callback(chunk_content: str, flush: bool = False) -> None:
            """Buffer *chunk_content*; flush the FULL accumulated response periodically."""
            if not callbacks:
                return
            state["buffer"].append(chunk_content or "")
            elapsed = (datetime.now() - state["ts"]).total_seconds()
            if flush or elapsed > interval:
                state["ts"] = datetime.now()
                # Move the pending delta into the accumulated response and
                # send the COMPLETE content so far: never just the delta.
                # This keeps mid-stream persistence crash-safe: any partial
                # save always contains everything streamed up to that point.
                state["accumulated"].extend(state["buffer"])
                state["buffer"] = []
                message = "".join(state["accumulated"])
                for callback in callbacks:
                    try:
                        callback(message)
                    except OSError as ex:
                        logger.exception("SmolAgent: error in callback: %s", ex)

        return send_callback

    # ── Analytics ──────────────────────────────────────────────────────────────

    def _preflight_limit_check(self) -> None:
        """
        Run the pre-flight wallet check before executing an AI request.

        Raises:
            InsufficientFundsError: When the user has exhausted their budget.
        """
        input_cost = getattr(self.llm_settings, "input_k_tokens_cxjcoins", 0.0) or 0.0
        output_cost = getattr(self.llm_settings, "output_k_tokens_cxjcoins", 0.0) or 0.0
        if input_cost or output_cost:
            check_user_wallet(user=self.user)

        # Role daily budget. Only roles that declare ``limits.max_tokens_per_day``
        # pay for the analytics read, and it runs once per agent instance (not
        # once per round) so a restricted account cannot turn the check itself
        # into a per-round cost.
        if self.user and not getattr(self, "_role_budget_checked", False):
            self._role_budget_checked = True
            from codx.junior.security.user_roles import assert_role_token_budget

            assert_role_token_budget(self.user)

    def _record_usage(
        self,
        openai_messages: List[Dict[str, Any]],
        output_text: str,
        thinking_text: str,
        duration_seconds: float,
        tags: str,
        session_id: Optional[str],
        request_id: Optional[str],
        usage_info: Any,
        chat_id: Optional[str],
        tool_cache: Optional[ToolCache] = None,
    ) -> None:
        """
        Record token usage to analytics (non-fatal on error).

        Includes tool cache statistics in analytics for visibility into
        cache performance. Usage is calculated based on both thinking
        and final answer content produced by the model.

        Args:
            openai_messages:  Full conversation sent to the model.
            output_text:      Final answer content (the final response).
            thinking_text:    Thinking content (tool-calling rounds text).
            duration_seconds: Total wall-clock duration.
            tags:             Analytics tag string.
            session_id:       Session identifier.
            request_id:       Last request identifier.
            usage_info:       Provider-reported token usage (may be ``None``).
            chat_id:          Chat identifier.
            tool_cache:       Tool cache for this conversation (optional).
        """
        try:
            input_tokens = getattr(usage_info, "prompt_tokens", 0) or 0
            output_tokens = getattr(usage_info, "completion_tokens", 0) or 0
            tokens_from_provider = bool(input_tokens)

            if not input_tokens:
                input_text = "\n".join(
                    m.get("content", "")
                    for m in openai_messages
                    if isinstance(m.get("content"), str)
                )
                input_tokens = count_tokens(input_text, model=self.model)
            if not output_tokens:
                # Count tokens for both thinking and final answer content
                combined_output = thinking_text + output_text
                output_tokens = count_tokens(combined_output, model=self.model)

            # Augment tags with cache statistics if available. When the caller
            # sent no tags at all, keep the string well-formed (no leading
            # comma) instead of prefixing the cache stats with one.
            cache_tags = tags or ""
            if tool_cache:
                cache_stats = tool_cache.stats()
                cache_stats_tags = (
                    f"cache_hits:{cache_stats['hits']},"
                    f"cache_misses:{cache_stats['misses']},"
                    f"cache_hit_rate:{cache_stats['hit_rate']}"
                )
                cache_tags = (
                    f"{cache_tags},{cache_stats_tags}"
                    if cache_tags
                    else cache_stats_tags
                )

            _get_analytics().record_token_usage(
                username=self.user.username if self.user else "anonymous",
                project_name=self.settings.project_name or "",
                project_id=getattr(self.settings, "project_id", "") or "",
                model=self.model,
                provider=self.llm_settings.provider or "",
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                duration_seconds=duration_seconds,
                session_id=session_id,
                tags=cache_tags,
                input_k_tokens_cxjcoins=getattr(
                    self.llm_settings, "input_k_tokens_cxjcoins", 0.0
                ) or 0.0,
                output_k_tokens_cxjcoins=getattr(
                    self.llm_settings, "output_k_tokens_cxjcoins", 0.0
                ) or 0.0,
                request_id=request_id,
                tokens_from_provider=tokens_from_provider,
                chat_id=chat_id,
            )
        except OSError as ex:
            logger.warning("SmolAgent: _record_usage failed (non-fatal): %s", ex)

    def _record_tool_usage(
        self,
        tool_name: str,
        time_taken: float,
        success: bool,
        error_message: Optional[str],
        chat_id: Optional[str],
        request_id: Optional[str],
    ) -> None:
        """
        Record a tool execution event to analytics (non-fatal on error).

        Args:
            tool_name:     Name of the executed tool.
            time_taken:    Execution duration in seconds.
            success:       Whether the tool executed successfully.
            error_message: Error details when execution failed.
            chat_id:       Parent chat identifier.
            request_id:    Triggering LLM request identifier.
        """
        try:
            _get_analytics().record_tool_usage(
                name=tool_name,
                username=self.user.username if self.user else "anonymous",
                project_name=self.settings.project_name or "",
                project_id=getattr(self.settings, "project_id", "") or "",
                time_taken=time_taken,
                success=success,
                error_message=error_message,
                chat_id=chat_id,
                request_id=request_id,
            )
        except Exception as ex:
            logger.warning("SmolAgent: _record_tool_usage failed (non-fatal): %s", ex)

# Made with ❤️ by codx-junior