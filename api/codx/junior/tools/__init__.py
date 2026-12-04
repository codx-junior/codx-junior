"""
Tools module for codx-junior API.

This module aggregates all available tools for chat and project interactions.
Tools are organized as callable functions with associated metadata for
integration with language models and the API.

Tool Scope Levels:
    - "global": Tools always included in conversations
    - "chat": Tools available based on conversation context and selection

Tool Response Types:
    - str: Traditional single-string response (used for LLM context)
    - ToolResponse: Dual-return object for tools that need to produce both
                    user-facing content and LLM feedback

Glob Patterns:
    Glob patterns are only supported by search tools that return file paths
    (e.g. ``project_locate``). Reading tools always use literal paths.
    Glob wildcards are:
        - ``*``   matches any characters within a single path segment
        - ``?``   matches a single character
        - ``[abc]`` matches one character from the set
        - ``**``  matches across multiple directories (recursive)
    Example: ``web/src/components/**/*.vue``.

Made with ❤️ by codx-junior
"""

import logging
from typing import Optional, Dict, Union

# Import tools
from .fetch_webpage import fetch_webpage
from .doc_converter_tools import (
    doc_converter,
    markdown_to_pdf,
    markdown_to_docx,
    html_to_markdown,
    html_to_pdf,
    html_slides_to_pdf,
    DOC_CONVERTER_TOOL_JSON,
)
from .project_tools import (
    project_search,
    project_grep,
    project_glob,
    project_read_file,
    project_write_file,
    project_changes,
)
from .atlas_tools import (
    project_map,
    project_locate,
    project_trace,
    project_impact,
    project_health,
    PROJECT_MAP_TOOL_JSON,
    PROJECT_LOCATE_TOOL_JSON,
    PROJECT_TRACE_TOOL_JSON,
    PROJECT_IMPACT_TOOL_JSON,
    PROJECT_HEALTH_TOOL_JSON,
)
from .project_structure import (
    project_structure,
    read_folder,
    PROJECT_STRUCTURE_TOOL_JSON,
    READ_FOLDER_TOOL_JSON,
)
from .codx_tools import search_codx, SEARCH_CODX_TOOL_JSON
from .code_writer import code_writer
from .create_task_tool import create_task, CREATE_TASK_TOOL_JSON
from .schedule_task_tool import (
    schedule_task,
    SCHEDULE_TASK_TOOL_JSON,
)
from .voice_tools import (
    voice_switch_chat,
    VOICE_SWITCH_CHAT_TOOL_JSON,
)
from .attachment_tools import (
    chat_attachment,
    CHAT_ATTACHMENT_TOOL_JSON,
)
from .channel_tools import (
    channel_resources,
    channel_summary,
    channel_meeting,
    CHANNEL_RESOURCES_TOOL_JSON,
    CHANNEL_SUMMARY_TOOL_JSON,
    CHANNEL_MEETING_TOOL_JSON,
)
from .ui_tools import (
    ui_action,
    ui_map,
    ui_state,
    resolve_destination,
    UI_ACTION_TOOL_JSON,
    UI_STATE_TOOL_JSON,
    UI_ACTION_EVENT,
)
from .process_task_tool import process_task, PROCESS_TASK_TOOL_JSON
from .ticket_tools import (
    ticket_create,
    ticket_update,
    ticket_query,
    ticket_abandon,
    ticket_autonomy,
    ticket_notifications,
    TICKET_CREATE_TOOL_JSON,
    TICKET_UPDATE_TOOL_JSON,
    TICKET_QUERY_TOOL_JSON,
    TICKET_ABANDON_TOOL_JSON,
    TICKET_AUTONOMY_TOOL_JSON,
    TICKET_NOTIFICATIONS_TOOL_JSON,
)
from .orchestration_tools import (
    orchestrator,
    delegate,
    ORCHESTRATOR_TOOL_JSON,
    DELEGATE_TOOL_JSON,
)
from .apply_file_changes import apply_file_changes
from .git_tools import (
    get_file_last_version,
    create_pr_branch,
    close_pr,
    abandon_pr,
    restore_changes,
)
from .repository_tools import (
    repository_overview,
    repository_status,
    repository_stage,
    repository_commit,
    repository_branches,
    repository_log,
    repository_compare,
    repository_commit_message,
)
from .image_tools import explain_image, generate_image
from .page_tools import generate_page
from .profile_tools import (
    profile_management,
    list_profiles,
    list_profiles_summary,
    get_profile,
    create_profile,
    update_profile,
    delete_profile,
    PROFILE_MANAGEMENT_TOOL_JSON,
    PROFILE_LIST_TOOL_JSON,
    PROFILE_LIST_SUMMARY_TOOL_JSON,
    PROFILE_GET_TOOL_JSON,
    PROFILE_CREATE_TOOL_JSON,
    PROFILE_UPDATE_TOOL_JSON,
    PROFILE_DELETE_TOOL_JSON,
)
from .profile_learning_tools import (
    profile_learning,
    PROFILE_LEARNING_TOOL_JSON,
)
from .profile_knowledge_tools import (
    profile_knowledge_search,
    PROFILE_KNOWLEDGE_SEARCH_TOOL_JSON,
)
from .team_tools import (
    team_management,
    team_context,
    TEAM_MANAGEMENT_TOOL_JSON,
    TEAM_CONTEXT_TOOL_JSON,
)
from .company_tools import (
    company_management,
    COMPANY_MANAGEMENT_TOOL_JSON,
)
from .company_ticket_tools import (
    company_ticket,
    COMPANY_TICKET_TOOL_JSON,
)
from .project_manager_tools import project_manager, PROJECT_MANAGER_TOOL_JSON
from .autonomy_tools import (
    autonomy_management,
    AUTONOMY_MANAGEMENT_TOOL_JSON,
)
from .tutorial_tools import (
    tutorial_definition,
    create_chapter,
    modify_chapter,
    delete_chapter,
)
from .docker_tools import (
    docker_ps,
    docker_logs,
    docker_stats,
    docker_inspect,
    docker_images,
    docker_build,
    docker_pull,
    docker_run,
    docker_start,
    docker_stop,
    docker_restart,
    docker_container,
    docker_compose_service,
    docker_exec,
    DOCKER_PS_TOOL_JSON,
    DOCKER_LOGS_TOOL_JSON,
    DOCKER_STATS_TOOL_JSON,
    DOCKER_INSPECT_TOOL_JSON,
    DOCKER_IMAGES_TOOL_JSON,
    DOCKER_RUN_TOOL_JSON,
    DOCKER_START_TOOL_JSON,
    DOCKER_STOP_TOOL_JSON,
    DOCKER_RESTART_TOOL_JSON,
    DOCKER_CONTAINER_TOOL_JSON,
    DOCKER_BUILD_TOOL_JSON,
    DOCKER_PULL_TOOL_JSON,
    DOCKER_COMPOSE_SERVICE_TOOL_JSON,
    DOCKER_EXEC_TOOL_JSON,
)
from .dockerhub_tools import (
    dockerhub_whoami,
    dockerhub_publish,
    dockerhub_tags,
    dockerhub_repositories,
    dockerhub_delete_tag,
    DOCKERHUB_WHOAMI_TOOL_JSON,
    DOCKERHUB_PUBLISH_TOOL_JSON,
    DOCKERHUB_TAGS_TOOL_JSON,
    DOCKERHUB_REPOSITORIES_TOOL_JSON,
    DOCKERHUB_DELETE_TAG_TOOL_JSON,
)
from .traefik_tools import traefik, TRAEFIK_TOOL_JSON
from .duckduckgo_search import duckduckgo_search, DUCKDUCKGO_SEARCH_TOOL_JSON
from .browser_tools import (
    start_session,
    browse_action,
    browser_agent,
    get_screenshot,
    get_source_code,
    browser_activity,
    finish_session,
    browser_status,
    browser_control,
    START_SESSION_TOOL_JSON,
    BROWSE_ACTION_TOOL_JSON,
    BROWSER_AGENT_TOOL_JSON,
    GET_SCREENSHOT_TOOL_JSON,
    GET_SOURCE_CODE_TOOL_JSON,
    BROWSER_ACTIVITY_TOOL_JSON,
    FINISH_SESSION_TOOL_JSON,
    BROWSER_STATUS_TOOL_JSON,
    BROWSER_CONTROL_TOOL_JSON,
    BROWSER_TOOL_SETTINGS,
)
from .browser_script_tools import (
    list_browser_scripts,
    get_browser_script,
    save_browser_script,
    run_browser_script,
    delete_browser_script,
    BROWSER_SCRIPT_TOOLS,
    BROWSER_SCRIPT_TOOL_NAMES,
)
from .computer_tools import (
    start_computer,
    computer_action,
    computer_screenshot,
    computer_status,
    computer_control,
    computer_activity,
    finish_computer,
    save_computer,
    create_coworking_image,
    get_coworking_image,
    CREATE_COWORKING_IMAGE_TOOL_JSON,
    GET_COWORKING_IMAGE_TOOL_JSON,
    START_COMPUTER_TOOL_JSON,
    COMPUTER_ACTION_TOOL_JSON,
    COMPUTER_SCREENSHOT_TOOL_JSON,
    COMPUTER_STATUS_TOOL_JSON,
    COMPUTER_CONTROL_TOOL_JSON,
    COMPUTER_ACTIVITY_TOOL_JSON,
    FINISH_COMPUTER_TOOL_JSON,
    SAVE_COMPUTER_TOOL_JSON,
    COMPUTER_TOOL_SETTINGS,
    COWORKING_IMAGE_TOOL_SETTINGS,
)
from .ciso_tools import (
    security_audit,
    security_scan_content,
    security_review_changes,
    security_check_command,
    security_redact,
    security_policy,
    secrets_list,
    secrets_request,
    SECURITY_AUDIT_TOOL_JSON,
    SECURITY_SCAN_CONTENT_TOOL_JSON,
    SECURITY_REVIEW_CHANGES_TOOL_JSON,
    SECURITY_CHECK_COMMAND_TOOL_JSON,
    SECURITY_REDACT_TOOL_JSON,
    SECURITY_POLICY_TOOL_JSON,
    SECRETS_LIST_TOOL_JSON,
    SECRETS_REQUEST_TOOL_JSON,
)
from .command_tools import (
    run_command,
    RUN_COMMAND_TOOL_JSON,
)
from .settings_tools import (
    settings_read,
    settings_schema,
    settings_propose,
    settings_apply,
    SETTINGS_READ_TOOL_JSON,
    SETTINGS_SCHEMA_TOOL_JSON,
    SETTINGS_PROPOSE_TOOL_JSON,
    SETTINGS_APPLY_TOOL_JSON,
)
from .assistant_workspace import (
    assistant_workspace,
    ASSISTANT_WORKSPACE_TOOL_JSON,
)
from .qa_tools import (
    qa_plan,
    qa_run_tests,
    qa_review_changes,
    qa_coverage,
    qa_flaky_check,
    qa_policy,
    QA_PLAN_TOOL_JSON,
    QA_RUN_TESTS_TOOL_JSON,
    QA_REVIEW_CHANGES_TOOL_JSON,
    QA_COVERAGE_TOOL_JSON,
    QA_FLAKY_CHECK_TOOL_JSON,
    QA_POLICY_TOOL_JSON,
)
from .quality_tools import (
    quality_guardians,
    quality_review,
    quality_fix,
    quality_feedback,
    quality_policy,
    QUALITY_GUARDIANS_TOOL_JSON,
    QUALITY_REVIEW_TOOL_JSON,
    QUALITY_FIX_TOOL_JSON,
    QUALITY_FEEDBACK_TOOL_JSON,
    QUALITY_POLICY_TOOL_JSON,
)
from .model import ToolResponse, ToolSettings
from .codx_api_tool import codx_api, CODEX_API_TOOL_JSON

# Configure logging
logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------------
# Tool allowlist sentinels
# -----------------------------------------------------------------------------
# A profile whose ``tools`` allowlist contains this marker is granted EVERY
# chat-scoped tool registered in the runtime (the "codx-junior" harness profile
# uses it). The marker is expanded where the request tools are decided
# (:class:`codx.junior.ai.smol.smol_agent.SmolAgent`), so it never reaches the
# provider. Validators accept it as a tool name so a profile saved with it
# keeps working.
ALL_TOOLS_MARKER = "*"

# Tools that are NEVER granted by an allowlist, even with the marker: they are
# injected per run by the agent, which is the only component that knows whether
# the user may teach a profile (write access) or must only read knowledge.
PROFILE_MANAGED_TOOL_NAMES = frozenset({
    "profile_learning",
    "profile_knowledge",
    "profile_knowledge_search",
})


def all_tool_names() -> frozenset:
    """Return the names of every tool registered in the runtime."""
    return frozenset(tool["tool_json"]["function"]["name"] for tool in TOOLS)


def expand_tool_allowlist(selected) -> frozenset:
    """
    Expand a tool-name allowlist (e.g. ``Profile.tools``) into a name set.

    * ``ALL_TOOLS_MARKER`` ("*") grants every registered tool.
    * ``PROFILE_MANAGED_TOOL_NAMES`` are never granted by an allowlist: they
      are injected per run by the agent, which is the only component that
      knows whether the user may teach a profile (write access) or must only
      read knowledge.

    Args:
        selected: Iterable of tool names (may contain the marker).

    Returns:
        Frozen set of concrete tool names.
    """
    names = {str(name) for name in (selected or []) if name}
    if ALL_TOOLS_MARKER in names:
        names.discard(ALL_TOOLS_MARKER)
        names.update(all_tool_names() - PROFILE_MANAGED_TOOL_NAMES)
    return frozenset(names)


# Export public API
__all__ = [
    "TOOLS",
    "ALL_TOOLS_MARKER",
    "PROFILE_MANAGED_TOOL_NAMES",
    "all_tool_names",
    "expand_tool_allowlist",
    "ToolResponse",
    "ToolSettings",
    "fetch_webpage",
    "doc_converter",
    "markdown_to_pdf",
    "markdown_to_docx",
    "html_to_markdown",
    "html_to_pdf",
    "html_slides_to_pdf",
    "project_map",
    "project_locate",
    "project_trace",
    "project_impact",
    "project_health",
    "project_search",
    "project_grep",
    "project_glob",
    "project_read_file",
    "project_write_file",
    "project_changes",
    "project_structure",
    "read_folder",
    "search_codx",
    "code_writer",
    "create_task",
    "schedule_task",
    "process_task",
    "orchestrator",
    "delegate",
    "apply_file_changes",
    "profile_management",
    "list_profiles",
    "list_profiles_summary",
    "get_profile",
    "create_profile",
    "update_profile",
    "delete_profile",
    "profile_learning",
    "profile_knowledge_search",
    "team_management",
    "team_context",
    "company_management",
    "project_manager",
    "autonomy_management",
    "explain_image",
    "generate_image",
    "generate_page",
    "tutorial_definition",
    "create_chapter",
    "modify_chapter",
    "delete_chapter",
    "get_file_last_version",
    "create_pr_branch",
    "close_pr",
    "abandon_pr",
    "restore_changes",
    "repository_overview",
    "repository_status",
    "repository_stage",
    "repository_commit",
    "repository_branches",
    "repository_log",
    "repository_compare",
    "repository_commit_message",
    "docker_ps",
    "docker_logs",
    "docker_stats",
    "docker_inspect",
    "docker_images",
    "docker_build",
    "docker_pull",
    "docker_run",
    "docker_start",
    "docker_stop",
    "docker_restart",
    "docker_container",
    "docker_compose_service",
    "docker_exec",
    "traefik",
    "duckduckgo_search",
    "start_session",
    "browse_action",
    "browser_agent",
    "get_screenshot",
    "get_source_code",
    "browser_activity",
    "finish_session",
    "browser_status",
    "browser_control",
    "list_browser_scripts",
    "get_browser_script",
    "save_browser_script",
    "run_browser_script",
    "delete_browser_script",
    "security_audit",
    "security_scan_content",
    "security_review_changes",
    "security_check_command",
    "ui_action",
    "ui_map",
    "ui_state",
    "resolve_destination",
    "run_command",
    "security_redact",
    "security_policy",
    "qa_plan",
    "qa_run_tests",
    "qa_review_changes",
    "qa_coverage",
    "qa_flaky_check",
    "qa_policy",
    "quality_guardians",
    "quality_review",
    "quality_fix",
    "quality_feedback",
    "quality_policy",
    "channel_resources",
    "channel_summary",
    "channel_meeting",
    "start_computer",
    "computer_action",
    "computer_screenshot",
    "computer_status",
    "computer_control",
    "computer_activity",
    "finish_computer",
    "create_coworking_image",
    "codx_api",
    "BROWSER_SCRIPT_TOOLS",
    "BROWSER_SCRIPT_TOOL_NAMES",
    "test_tool",
]


def test_tool() -> str:
    """Test tool for debugging purposes.

    Returns:
        str: A simple test message.

    Made with ❤️ by codx-junior
    """
    return "test ok!"


# Define TOOLS
TOOLS = [
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "fetch_webpage",
                "description": "Fetch a webpage and convert it to markdown format.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "The URL of the webpage to fetch"
                        },
                        "include_images": {
                            "type": "boolean",
                            "description": "Whether to include image references in the markdown"
                        },
                        "max_length": {
                            "type": "integer",
                            "description": "Maximum length of the output markdown"
                        },
                        "headers": {
                            "type": "object",
                            "description": "Optional HTTP headers for the request"
                        }
                    },
                    "required": ["url"]
                }
            }
        },
        "settings": ToolSettings(scope="chat").dict(),
        "tags": ["content", "web", "research", "external-data"],
        "tool_call": fetch_webpage
    },
    {
        "tool_json": DOC_CONVERTER_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["content", "documents", "conversion", "pdf", "docx", "markdown", "export"],
        "tool_call": doc_converter
    },
    {
        "tool_json": PROJECT_MAP_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "atlas", "map", "orientation", "discovery"],
        "tool_call": project_map
    },
    {
        "tool_json": PROJECT_LOCATE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "atlas", "search", "locate", "symbols", "content"],
        "tool_call": project_locate
    },
    {
        "tool_json": PROJECT_TRACE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "atlas", "graph", "trace", "calls", "routes"],
        "tool_call": project_trace
    },
    {
        "tool_json": PROJECT_IMPACT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "atlas", "graph", "impact", "dependencies", "tests"],
        "tool_call": project_impact
    },
    {
        "tool_json": PROJECT_HEALTH_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "atlas", "health", "freshness", "index"],
        "tool_call": project_health
    },
    {
        "tool_json": SEARCH_CODX_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["codx", "control-plane", "tasks", "profiles", "browser-sessions", "search"],
        "tool_call": search_codx
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "project_read_file",
                "description": (
                    "Read CODEBASE file content from one or multiple file paths. "
                    "`.codx` files (tasks/profiles/sessions) are not discovered by the "
                    "project_* search tools; locate them with `search_codx` first and pass "
                    "the returned path here only when the exact file is needed. "
                    "Paths are read literally: glob wildcards ('*', '?', '[') are NOT "
                    "interpreted. Use project_grep/project_glob to discover files by "
                    "pattern and then read the returned paths. "
                    "\n\nLarge files are bounded and truncated at a line boundary; the "
                    "response states which lines are shown. DO NOT page through a big "
                    "file to find a symbol: pass pattern=\"setActiveTab\" (literal or "
                    "regex) and only the matching lines plus context are returned. For "
                    "a map of a large file pass outline=true; an outline is also added "
                    "automatically when you request the whole file. Use start_line/"
                    "end_line only when you already know which lines you need, and "
                    "line_numbers to get line numbers. Binary files are rejected instead "
                    "of being dumped into the context. "
                    "\n\nBULK OPERATION: To reduce tool calls, read multiple related files "
                    "at once by providing a list of paths instead of making separate calls. "
                    "Example: file_path=[\"src/main.py\", \"config/settings.py\"]. "
                    "Invalid or missing files are returned as error blocks."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": ["string", "array"],
                            "description": (
                                "Single file path (string) or list of file paths (array of strings). "
                                "Supports relative and absolute paths. Glob wildcards are not "
                                "interpreted. "
                                "Reading multiple files in one call is more efficient."
                            )
                        },
                        "start_line": {
                            "type": "integer",
                            "description": (
                                "First line to return (1-based). Applies to every file in "
                                "a bulk read. Defaults to line 1."
                            ),
                            "minimum": 1
                        },
                        "end_line": {
                            "type": "integer",
                            "description": (
                                "Last line to return (inclusive). Applies to every file in "
                                "a bulk read. Defaults to the last line of each file."
                            ),
                            "minimum": 1
                        },
                        "pattern": {
                            "type": "string",
                            "description": (
                                "Literal text or regular expression to find inside the "
                                "file. Only matching lines (plus context_lines) are "
                                "returned, with line numbers. Use this instead of reading "
                                "a large file page by page."
                            )
                        },
                        "context_lines": {
                            "type": "integer",
                            "description": (
                                "Lines of context around each pattern match (0-10). "
                                "Defaults to 2. Ignored when pattern is not set."
                            ),
                            "default": 2,
                            "minimum": 0,
                            "maximum": 10
                        },
                        "outline": {
                            "type": "boolean",
                            "description": (
                                "If true, prepend a heuristic outline of the file "
                                "declarations (with line numbers) before the content. "
                                "Useful before reading ranges of a large file."
                            ),
                            "default": False
                        },
                        "max_chars": {
                            "type": "integer",
                            "description": (
                                "Maximum characters returned per file. Defaults to 50000 "
                                "and is clamped to 400000."
                            ),
                            "minimum": 200
                        },
                        "line_numbers": {
                            "type": "boolean",
                            "description": (
                                "Prefix every returned line with its 1-based line number. "
                                "Defaults to false."
                            ),
                            "default": False
                        }
                    },
                    "required": ["file_path"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "file-operations", "read", "content-access"],
        "tool_call": project_read_file
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "project_write_file",
                "description": (
                    "Write content to a project file. Creates the file or directory if it doesn't exist. "
                    "Currently supports writing a single file per call."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Relative or absolute path to the file to write."
                        },
                        "content": {
                            "type": "string",
                            "description": "The content to write to the file."
                        }
                    },
                    "required": ["file_path", "content"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "file-operations", "write", "create", "modification"],
        "tool_call": project_write_file
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "apply_file_changes",
                "description": (
                    "Safely apply a batch of exact search-and-replace edits to one existing text file. "
                    "Each search string must match exactly once in the progressively updated file. "
                    "All changes are validated before the file is written; if any change conflicts, "
                    "the file remains unchanged. Include enough surrounding context in each search "
                    "string to make it unique. Do NOT rely on indentation preservation—include the "
                    "exact indentation explicitly in both search and replace strings."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Relative or absolute path to the file to modify."
                        },
                        "changes": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "search": {
                                        "type": "string",
                                        "description": "Exact text pattern to find (must match exactly once in the file)"
                                    },
                                    "replace": {
                                        "type": "string",
                                        "description": "Text to replace with (include exact indentation and formatting)"
                                    }
                                },
                                "required": ["search", "replace"]
                            },
                            "description": "List of changes to apply, each with 'search' and 'replace' keys"
                        }
                    },
                    "required": ["file_path", "changes"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "file-operations", "edit", "modification", "advanced"],
        "tool_call": apply_file_changes
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "project_changes",
                "description": (
                    "Inspect what changed in the project working tree and compare it with a "
                    "git ref. Use scope='all' for staged + unstaged + untracked changes "
                    "against base (default HEAD), scope='staged' for the next commit, "
                    "scope='unstaged' for modifications not staged yet, or scope='untracked' "
                    "for new files. Optional paths filter the result and include_patch adds "
                    "per-file diffs with context. For a repository-wide snapshot (branches, "
                    "remotes, worktrees) use the repository_* tools instead."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "base": {
                            "type": "string",
                            "description": (
                                "Commit, branch or tag to compare against. Defaults to HEAD."
                            ),
                            "default": "HEAD"
                        },
                        "scope": {
                            "type": "string",
                            "enum": ["all", "staged", "unstaged", "untracked"],
                            "description": "Which changes to show. Defaults to 'all'.",
                            "default": "all"
                        },
                        "paths": {
                            "type": ["string", "array"],
                            "description": (
                                "Optional path or list of paths (file, folder or git "
                                "pathspec) used to filter the changes."
                            )
                        },
                        "include_patch": {
                            "type": "boolean",
                            "description": "Include per-file patches. Defaults to true.",
                            "default": True
                        },
                        "context_lines": {
                            "type": "integer",
                            "description": "Context lines in each patch (0-10). Defaults to 3.",
                            "default": 3,
                            "minimum": 0,
                            "maximum": 10
                        },
                        "max_files": {
                            "type": "integer",
                            "description": "Maximum files listed and patched (1-200). Defaults to 20.",
                            "default": 20,
                            "minimum": 1,
                            "maximum": 200
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["project", "git", "changes", "diff", "review", "working-tree"],
        "tool_call": project_changes
    },
    {
        "tool_json": READ_FOLDER_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, scope="chat").dict(),
        "tags": ["project", "navigation", "structure", "folder"],
        "tool_call": read_folder
    },
    {
        "tool_json": CREATE_TASK_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["task-management", "creation", "workflow"],
        "tool_call": create_task
    },
    # -- Ticketing: cross-project requests (a ticket IS a chat) --------------
    # Source of truth: codx/junior/tools/ticket_tools.py and
    # codx/junior/ticketing/service.py. A project places a ticket on a CHILD or
    # a READ/WRITE LINKED project and keeps control of it by id; the target owns
    # the queue and decides (accept / decline / done) on its own board.
    {
        "tool_json": TICKET_CREATE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["ticket", "ticketing", "cross-project", "request", "bug", "feature"],
        "tool_call": ticket_create
    },
    {
        "tool_json": TICKET_UPDATE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["ticket", "ticketing", "cross-project", "comment", "status"],
        "tool_call": ticket_update
    },
    {
        "tool_json": TICKET_QUERY_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["ticket", "ticketing", "cross-project", "query", "queue"],
        "tool_call": ticket_query
    },
    {
        "tool_json": TICKET_ABANDON_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["ticket", "ticketing", "cross-project", "abandon", "withdraw"],
        "tool_call": ticket_abandon
    },
    {
        "tool_json": TICKET_NOTIFICATIONS_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["ticket", "ticketing", "notifications", "callback", "cross-project", "continue"],
        "tool_call": ticket_notifications
    },
    {
        "tool_json": TICKET_AUTONOMY_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "session": True,
            "project_settings": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
        },
        "tags": ["ticket", "ticketing", "autonomy", "agent", "validation", "run"],
        "tool_call": ticket_autonomy
    },
    {
        "tool_json": SCHEDULE_TASK_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["task-management", "schedule", "wake_at", "after-hours", "workflow"],
        "tool_call": schedule_task
    },
    {
        "tool_json": VOICE_SWITCH_CHAT_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="global",
        ).dict(),
        "tags": ["voice", "conversation", "switch", "chat"],
        "tool_call": voice_switch_chat
    },
    {
        "tool_json": CHAT_ATTACHMENT_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="global",
        ).dict(),
        "tags": [
            "chat", "attachment", "voice-note", "transcript", "audio", "read"
        ],
        "tool_call": chat_attachment
    },
    {
        "tool_json": UI_ACTION_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="global",
            # Every call must reach the client: a cached result would report
            # an action that was never dispatched to the screen.
            cache=False,
            # Navigating/clicking is a shared, ordered UI mutation: never run
            # two element actions of the same round concurrently.
            parallel=False,
        ).dict(),
        "tags": ["ui", "frontend", "automation", "navigate", "highlight"],
        "tool_call": ui_action
    },
    {
        "tool_json": UI_STATE_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="global",
            # The report is remote state that changes on every action: a cached
            # answer would describe a previous screen.
            cache=False,
        ).dict(),
        "tags": ["ui", "frontend", "automation", "feedback", "anchors", "verify"],
        "tool_call": ui_state
    },
    {
        "tool_json": PROCESS_TASK_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "project_settings": True,
            "scope": "chat",
            "cache": False,
            "dual_response": True,
        },
        "tags": ["task-management", "processing", "workflow"],
        "tool_call": process_task
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "explain_image",
                "description": "Provide a detailed analysis and description of an image using Vision API. Analyzes visual content, composition, colors, text, and context.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "image_base64": {
                            "type": "string",
                            "description": "Base64-encoded image content (PNG, JPG, etc.). Can include or exclude 'data:image/...' prefix."
                        }
                    },
                    "required": ["image_base64"]
                }
            }
        },
        "settings": {
            "async": True,
            "is_async": True,
            "project_settings": True,
            "scope": "chat",
        },
        "tags": ["content", "image", "analysis", "vision"],
        "tool_call": explain_image
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "generate_image",
                "description": (
                    "Generate an image from a text prompt using the configured image model. "
                    "The request is reviewed and adapted into an optimized prompt, then the "
                    "image is created, downloaded and saved in the project. Returns the stored "
                    "image URL/path together with the adapted prompt."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "prompt": {
                            "type": "string",
                            "description": "Text description of the image to generate (max 4000 characters)"
                        },
                        "size": {
                            "type": "string",
                            "description": "Image dimensions: 256x256, 512x512, 1024x1024, 1024x1792, or 1792x1024 (default: 1024x1024)"
                        },
                        "quality": {
                            "type": "string",
                            "description": "Image quality: 'standard' or 'hd' (default: standard)"
                        }
                    },
                    "required": ["prompt"]
                }
            }
        },
        "settings": {
            "async": True,
            "is_async": True,
            "project_settings": True,
            "scope": "chat",
        },
        "tags": ["content", "image", "generation", "creative"],
        "tool_call": generate_image
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "generate_page",
                "description": (
                    "Render a rich, self-contained html report page from a json script and "
                    "return its delivery doors. The script is page.v1: title, optional "
                    "subtitle/kicker, optional meta pairs and bounded sections of kind "
                    "text/kpis/steps/bars/table/callout (the {title, subtitle, steps[]} "
                    "shorthand is accepted too). The page is offline (inline css/js, no "
                    "network request), css animated and print stable, so a print or a PDF "
                    "shows the finished state. The answer always contains the script as text "
                    "plus one url per door: chat (poster + link), poster, print, sealed "
                    "(offline download), data (script as json) and file. Use it for reports, "
                    "follow up summaries, sprint/status overviews and any answer with "
                    "numbers, order or layout instead of a long markdown message. When the "
                    "user asks for a report, OFFER this rich page and, once accepted, hand "
                    "back the html report link (/api/media/pages/<id>); a PDF or the print "
                    "door is only for an explicit request for a file."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "script": {
                            "type": "object",
                            "description": (
                                "The page.v1 script: {\"title\": str, \"subtitle\": str, "
                                "\"kicker\": str, \"meta\": [[label, value]], \"sections\": "
                                "[{\"kind\": \"text|kpis|steps|bars|table|callout\", "
                                "\"title\": str, \"text\": str, \"items\": [...], "
                                "\"columns\": [...], \"rows\": [[...]]}]} (max 12 sections)"
                            )
                        }
                    },
                    "required": ["script"]
                }
            }
        },
        "settings": {
            "async": True,
            "is_async": True,
            "project_settings": True,
            "scope": "chat",
        },
        "tags": ["content", "report", "page", "html", "generation"],
        "tool_call": generate_page
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "code_writer",
                "description": "Generate and write code based on requirements and context.",
                "parameters": {
                    "type": "object"
                }
            }
        },
        "settings": ToolSettings(project_settings=True, scope="chat").dict(),
        "tags": ["code", "generation", "writing"],
        "tool_call": code_writer
    },
    {
        "tool_json": PROFILE_MANAGEMENT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "profile-management", "crud", "administration", "prompt-engineering"],
        "tool_call": profile_management
    },
    {
        "tool_json": PROFILE_LIST_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "profile-management", "read", "list", "permissions"],
        "tool_call": list_profiles
    },
    {
        "tool_json": PROFILE_LIST_SUMMARY_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": [
            "profiles", "profile-management", "read", "list", "summary",
            "selection", "task-management", "permissions"
        ],
        "tool_call": list_profiles_summary
    },
    {
        "tool_json": PROFILE_GET_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "profile-management", "read", "inspect", "permissions"],
        "tool_call": get_profile
    },
    {
        "tool_json": PROFILE_CREATE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "profile-management", "write", "create", "permissions"],
        "tool_call": create_profile
    },
    {
        "tool_json": PROFILE_UPDATE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "profile-management", "write", "update", "permissions"],
        "tool_call": update_profile
    },
    {
        "tool_json": PROFILE_DELETE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "profile-management", "write", "delete", "destructive", "permissions"],
        "tool_call": delete_profile
    },
    {
        "tool_json": PROFILE_LEARNING_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, session=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "learning", "knowledge", "memory", "administration"],
        "tool_call": profile_learning
    },
    {
        "tool_json": PROFILE_KNOWLEDGE_SEARCH_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["profiles", "knowledge", "search", "memory", "references"],
        "tool_call": profile_knowledge_search
    },
    {
        "tool_json": TEAM_MANAGEMENT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["teams", "team-management", "crud", "administration", "orchestration"],
        "tool_call": team_management
    },
    {
        "tool_json": TEAM_CONTEXT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["teams", "team-context", "composition", "orchestration"],
        "tool_call": team_context
    },
    {
        "tool_json": COMPANY_MANAGEMENT_TOOL_JSON,
        "settings": {
            "session": True,
            "project_settings": True,
            "dual_response": True,
            "scope": "chat",
        },
        "tags": [
            "company",
            "organization",
            "teams",
            "missions",
            "autonomy",
            "administration",
        ],
        "tool_call": company_management
    },
    {
        "tool_json": COMPANY_TICKET_TOOL_JSON,
        "settings": {
            "session": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
            "inject_user": True,
        },
        "tags": [
            "company",
            "tickets",
            "unattended",
            "review",
            "delivery",
        ],
        "tool_call": company_ticket
    },
    {
        "tool_json": PROJECT_MANAGER_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "session": True,
            "project_settings": True,
            "dual_response": True,
            "scope": "chat",
        },
        "tags": ["project-management", "tasks", "kanban", "sprint", "workflow", "chat"],
        "tool_call": project_manager
    },
    {
        "tool_json": AUTONOMY_MANAGEMENT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["autonomy", "agents", "profiles", "schedule", "initiative"],
        "tool_call": autonomy_management
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "tutorial_definition",
                "description": "Get the complete tutorial definition as JSON, including all chapters and nested content in hierarchical order.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tutorial_id": {
                            "type": "string",
                            "description": "ID of the root tutorial chat (mode='tutorial')"
                        }
                    },
                    "required": ["tutorial_id"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, scope="chat").dict(),
        "tags": ["tutorial", "organization", "retrieval", "structure"],
        "tool_call": tutorial_definition
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "create_chapter",
                "description": "Create a new chapter (child chat) within a tutorial.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "tutorial_id": {
                            "type": "string",
                            "description": "ID of the parent tutorial or chapter"
                        },
                        "name": {
                            "type": "string",
                            "description": "Chapter title"
                        },
                        "description": {
                            "type": "string",
                            "description": "Chapter description (optional)"
                        },
                        "content": {
                            "type": "string",
                            "description": "Initial message content (optional)"
                        },
                        "tags": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Tags for categorizing the chapter"
                        }
                    },
                    "required": ["tutorial_id", "name"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["tutorial", "organization", "creation", "modification"],
        "tool_call": create_chapter
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "modify_chapter",
                "description": "Modify a chapter's content, metadata, or structure (title, description, tags, messages).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "chapter_id": {
                            "type": "string",
                            "description": "ID of the chapter to modify"
                        },
                        "name": {
                            "type": "string",
                            "description": "New chapter title (optional)"
                        },
                        "description": {
                            "type": "string",
                            "description": "New chapter description (optional)"
                        },
                        "tags": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "New tags (optional)"
                        },
                        "content": {
                            "type": "string",
                            "description": "Message content to append (optional)"
                        }
                    },
                    "required": ["chapter_id"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["tutorial", "organization", "modification"],
        "tool_call": modify_chapter
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "delete_chapter",
                "description": "Delete a chapter from the tutorial. The main tutorial root (mode='tutorial' with no parent) cannot be deleted.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "chapter_id": {
                            "type": "string",
                            "description": "ID of the chapter to delete"
                        }
                    },
                    "required": ["chapter_id"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["tutorial", "organization", "deletion", "modification"],
        "tool_call": delete_chapter
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "get_file_last_version",
                "description": (
                    "Retrieve a previous version of a file from git history using depth-based navigation. "
                    "Navigate through commits without needing commit IDs: depth=0 gets the previous version, "
                    "depth=1 gets version from 2 commits ago, etc. "
                    "Useful for PR reviews, understanding changes, and forensic debugging."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Relative or absolute path to the file to retrieve from history."
                        },
                        "depth": {
                            "type": "integer",
                            "description": (
                                "How many commits back to navigate (0 = previous version, 1 = two commits back, etc). "
                                "Default is 0. Must be >= 0 and <= 50."
                            ),
                            "default": 0,
                            "minimum": 0,
                            "maximum": 50
                        }
                    },
                    "required": ["file_path"]
                }
            }
        },
        "settings": ToolSettings(session=True, project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "version-control", "history", "file-operations"],
        "tool_call": get_file_last_version
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "create_pr_branch",
                "description": (
                    "Create a local PR branch from the current branch with the changes generated in this chat. "
                    "PRs are reviewed locally by codx-junior, so nothing is pushed to the remote. "
                    "The branch is created from the CURRENT branch unless 'base_branch' is provided. "
                    "When 'files' is provided those contents are written before committing; when omitted the "
                    "changes already present on disk are committed. "
                    "With 'worktree' enabled the branch is created in a separate git worktree, leaving the "
                    "project's working tree and its uncommitted changes untouched. "
                    "On success the chat PR view is updated with status 'open'."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "branch_name": {
                            "type": "string",
                            "description": (
                                "Target PR branch name (e.g. 'codx-junior/fix-login'). "
                                "Generated automatically when omitted."
                            )
                        },
                        "base_branch": {
                            "type": "string",
                            "description": (
                                "Base branch to branch off. Defaults to the current branch."
                            )
                        },
                        "commit_message": {
                            "type": "string",
                            "description": "Commit message. Defaults to a generic AI changes message."
                        },
                        "files": {
                            "type": "object",
                            "description": (
                                "Optional map of project-relative file path to full file content. "
                                "Omit it to commit the changes already present in the working tree."
                            ),
                            "additionalProperties": {"type": "string"}
                        },
                        "worktree": {
                            "type": "boolean",
                            "description": (
                                "Create the branch as a git worktree instead of switching the project's "
                                "working tree. Defaults to false."
                            ),
                            "default": False
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(session=True, project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "version-control", "branch", "pull-request", "worktree"],
        "tool_call": create_pr_branch
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "close_pr",
                "description": (
                    "Close a local PR by merging its branch changes into the base branch. "
                    "The branch worktree is removed when one exists. Nothing is pushed: PRs are merged locally. "
                    "The branch and base default to the chat PR view, so it can be called without arguments. "
                    "On success the chat PR view is updated with status 'merged'."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "branch_name": {
                            "type": "string",
                            "description": (
                                "PR branch to merge. Defaults to the branch stored in the chat PR view."
                            )
                        },
                        "base_branch": {
                            "type": "string",
                            "description": (
                                "Branch to merge into. Defaults to the PR view base branch, "
                                "the current branch, or the repository default branch."
                            )
                        },
                        "commit_message": {
                            "type": "string",
                            "description": "Merge commit message. Defaults to a generated message."
                        },
                        "delete_branch": {
                            "type": "boolean",
                            "description": (
                                "Delete the PR branch after merging. Defaults to false."
                            ),
                            "default": False
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(session=True, project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "version-control", "branch", "pull-request", "merge"],
        "tool_call": close_pr
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "abandon_pr",
                "description": (
                    "Abandon a local PR: remove its git worktree (if any) and delete the branch, "
                    "discarding the changes without merging them. "
                    "The branch and base default to the chat PR view, so it can be called without arguments. "
                    "On success the chat PR view is updated with status 'discarded'."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "branch_name": {
                            "type": "string",
                            "description": (
                                "PR branch to abandon. Defaults to the branch stored in the chat PR view."
                            )
                        },
                        "base_branch": {
                            "type": "string",
                            "description": (
                                "Branch to return to when the PR branch is checked out. "
                                "Defaults to the PR view base branch or the repository default branch."
                            )
                        },
                        "delete_branch": {
                            "type": "boolean",
                            "description": (
                                "Delete the branch (default: true). Set false to keep the branch "
                                "and only remove its worktree."
                            ),
                            "default": True
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(session=True, project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "version-control", "branch", "pull-request", "discard"],
        "tool_call": abandon_pr
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "restore_changes",
                "description": (
                    "Restore changes with `git restore`. Discard working tree changes "
                    "(worktree) and/or unstage staged changes (staged), optionally restoring "
                    "the content from a specific commit, branch or tag (source). "
                    "DESTRUCTIVE: working tree changes are discarded, not stashed. Untracked "
                    "files cannot be restored by git restore."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "files": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "File paths to restore. Defaults to every file changed in the "
                                "selected scope(s)."
                            )
                        },
                        "staged": {
                            "type": "boolean",
                            "description": (
                                "Restore staged changes (unstage them). The working tree is left "
                                "untouched unless worktree is also true. Defaults to false."
                            ),
                            "default": False
                        },
                        "worktree": {
                            "type": "boolean",
                            "description": (
                                "Discard working tree changes (restore from the index, or from "
                                "source when given). Defaults to true."
                            ),
                            "default": True
                        },
                        "source": {
                            "type": "string",
                            "description": (
                                "Optional commit, branch or tag to restore the content from "
                                "(`git restore --source`)"
                            )
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(session=True, project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "version-control", "restore", "discard", "unstaged", "working-tree"],
        "tool_call": restore_changes
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_overview",
                "description": (
                    "Snapshot of the git repository in plain language: current and default "
                    "branch, remote and sync state (ahead/behind), how many files are staged "
                    "or not staged, lock and worktree state and the last commits. "
                    "Call it first when the user asks where the repository stands."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "repository", "status", "overview"],
        "tool_call": repository_overview
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_status",
                "description": (
                    "Show what changed in the working tree: which files are staged (included "
                    "in the next commit), which are not staged, which are untracked, with "
                    "per-file line counts. Use it before writing a commit message or when "
                    "the user asks why a file is missing from a commit."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "include_patch": {
                            "type": "boolean",
                            "description": (
                                "Include the patches (truncated) in the response. "
                                "Defaults to false: use it only when the diff itself matters."
                            ),
                            "default": False
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "repository", "changes", "status", "staging"],
        "tool_call": repository_status
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_stage",
                "description": (
                    "Stage files so the next commit includes them. Takes explicit paths "
                    "only: there is no 'stage everything' switch, so changes nobody named "
                    "are never picked up. The composed git command is checked by the CISO "
                    "security gate before anything is staged."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "Files or folders to stage (repository relative or absolute)."
                            )
                        }
                    },
                    "required": ["paths"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["git", "repository", "staging", "add", "commit"],
        "tool_call": repository_stage
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_commit",
                "description": (
                    "Commit changes with a message that follows the 50/72 rule. Without "
                    "'paths' it commits what is already staged; with 'paths' it stages only "
                    "those files first, so unnamed changes are never swept in. No free-form "
                    "command can be expressed and the composed git command is checked by the "
                    "CISO security gate."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "message": {
                            "type": "string",
                            "description": (
                                "Commit message: subject of at most 50 characters and body "
                                "lines of at most 72 (see repository_commit_message)."
                            )
                        },
                        "paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": (
                                "Optional files to stage before committing; omit it to commit "
                                "what is already staged."
                            )
                        },
                        "allow_empty": {
                            "type": "boolean",
                            "description": "Allow a commit with no content changes.",
                            "default": False
                        }
                    },
                    "required": ["message"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["git", "repository", "commit", "staging"],
        "tool_call": repository_commit
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_branches",
                "description": (
                    "List the repository branches (local and remote) with their tip commit, "
                    "flagging the current and the default branch, and list the worktrees. "
                    "Use it to answer which branches exist, which one is main, or where a "
                    "branch is checked out."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "include_remote": {
                            "type": "boolean",
                            "description": "Include remote-tracking branches (default: true).",
                            "default": True
                        },
                        "limit": {
                            "type": "integer",
                            "description": (
                                "Number of commits read to resolve the branch tips "
                                "(default 200, max 1000). Raise it when a tip shows no subject."
                            ),
                            "default": 200
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "repository", "branches", "worktree"],
        "tool_call": repository_branches
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_log",
                "description": (
                    "Commit history of a branch, or of a single file when 'path' is given "
                    "(follow-renames included). Use it for 'what happened lately?' and for "
                    "'who touched this file and why?'."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "branch": {
                            "type": "string",
                            "description": "Branch to read. Defaults to the current branch."
                        },
                        "path": {
                            "type": "string",
                            "description": (
                                "Optional file path; when given the history of that file is "
                                "returned instead of the branch history."
                            )
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of commits (default 15, max 100).",
                            "default": 15
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "repository", "history", "commits"],
        "tool_call": repository_log
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_compare",
                "description": (
                    "Compare two references (branches, tags or commits) and return the files "
                    "that `from_ref` adds on top of `to_ref`, their line counts and the commits "
                    "in between. Nothing is fetched and nothing is checked out."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "from_ref": {
                            "type": "string",
                            "description": (
                                "Source reference holding the changes "
                                "(e.g. 'feature/login' or a commit hash)."
                            )
                        },
                        "to_ref": {
                            "type": "string",
                            "description": "Base reference (default: HEAD).",
                            "default": "HEAD"
                        },
                        "include_patch": {
                            "type": "boolean",
                            "description": "Include the patch (truncated). Defaults to false.",
                            "default": False
                        },
                        "max_files": {
                            "type": "integer",
                            "description": "Maximum number of files listed (default 30, max 200).",
                            "default": 30
                        }
                    },
                    "required": ["from_ref"]
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "repository", "compare", "diff", "review"],
        "tool_call": repository_compare
    },
    {
        "tool_json": {
            "type": "function",
            "function": {
                "name": "repository_commit_message",
                "description": (
                    "Build a commit message draft from the staged changes (working tree when "
                    "nothing is staged) following the 50/72 rule: subject of at most 50 "
                    "characters and body lines of at most 72. "
                    "Returns the draft, the files it was built from and the facts/rules needed "
                    "to rewrite the subject with the real intent. It never commits anything."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "source": {
                            "type": "string",
                            "enum": ["auto", "staged", "worktree"],
                            "description": (
                                "'staged' (what the next commit contains), 'worktree' "
                                "(everything not committed) or 'auto' (staged when available)."
                            ),
                            "default": "auto"
                        },
                        "hint": {
                            "type": "string",
                            "description": (
                                "Optional user intent (issue reference, reason for the change) "
                                "added as the first body line before rewriting."
                            )
                        },
                        "include_diff": {
                            "type": "boolean",
                            "description": (
                                "Include the patch excerpt used to judge the change "
                                "(default: true)."
                            ),
                            "default": True
                        }
                    },
                    "required": []
                }
            }
        },
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["git", "repository", "commit-message", "conventional-commits"],
        "tool_call": repository_commit_message
    },
    {
        "tool_json": DOCKER_PS_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "devops", "infrastructure"],
        "tool_call": docker_ps
    },
    {
        "tool_json": DOCKER_LOGS_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "logs", "debugging", "devops"],
        "tool_call": docker_logs
    },
    {
        "tool_json": DOCKER_STATS_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "monitoring", "performance", "devops"],
        "tool_call": docker_stats
    },
    {
        "tool_json": DOCKER_INSPECT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "inspection", "configuration", "devops"],
        "tool_call": docker_inspect
    },
    {
        "tool_json": DOCKER_IMAGES_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "images", "management", "devops"],
        "tool_call": docker_images
    },
    {
        "tool_json": DOCKER_BUILD_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "images", "build", "deployment", "devops"],
        "tool_call": docker_build
    },
    {
        "tool_json": DOCKER_PULL_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "images", "registry", "deployment", "devops"],
        "tool_call": docker_pull
    },
    {
        "tool_json": DOCKER_RUN_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "execution", "devops"],
        "tool_call": docker_run
    },
    {
        "tool_json": DOCKER_START_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "lifecycle", "devops"],
        "tool_call": docker_start
    },
    {
        "tool_json": DOCKER_STOP_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "lifecycle", "devops"],
        "tool_call": docker_stop
    },
    {
        "tool_json": DOCKER_RESTART_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "lifecycle", "devops"],
        "tool_call": docker_restart
    },
    {
        "tool_json": DOCKER_CONTAINER_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "unified", "devops", "optimization"],
        "tool_call": docker_container
    },
    {
        "tool_json": DOCKER_EXEC_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "containers", "exec", "runtime", "diagnostics", "devops"],
        "tool_call": docker_exec
    },
    {
        "tool_json": TRAEFIK_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["traefik", "proxy", "routing", "devops", "infrastructure", "logs", "diagnostics"],
        "tool_call": traefik
    },
    {
        "tool_json": DOCKER_COMPOSE_SERVICE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat").dict(),
        "tags": ["docker", "compose", "services", "unified", "devops", "optimization"],
        "tool_call": docker_compose_service
    },
    {
        "tool_json": DUCKDUCKGO_SEARCH_TOOL_JSON,
        "settings": ToolSettings(scope="chat", dual_response=True).dict(),
        "tags": ["web", "search", "external-data", "research"],
        "tool_call": duckduckgo_search
    },
    {
        "tool_json": START_SESSION_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "session"],
        "tool_call": start_session
    },
    {
        "tool_json": BROWSE_ACTION_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "navigation"],
        "tool_call": browse_action
    },
    {
        "tool_json": BROWSER_AGENT_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "browser-use", "agent", "upload"],
        "tool_call": browser_agent
    },
    {
        "tool_json": GET_SCREENSHOT_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "vision"],
        "tool_call": get_screenshot
    },
    {
        "tool_json": GET_SOURCE_CODE_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "content"],
        "tool_call": get_source_code
    },
    {
        "tool_json": BROWSER_ACTIVITY_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "audit", "co-browsing"],
        "tool_call": browser_activity
    },
    {
        "tool_json": FINISH_SESSION_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "automation", "cleanup"],
        "tool_call": finish_session
    },
    {
        "tool_json": BROWSER_STATUS_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "co-browsing", "status"],
        "tool_call": browser_status
    },
    {
        "tool_json": BROWSER_CONTROL_TOOL_JSON,
        "settings": BROWSER_TOOL_SETTINGS,
        "tags": ["browser", "web", "co-browsing", "control", "handoff"],
        "tool_call": browser_control
    },
    # -- Orchestration: durable runs and isolated subagents -----------------
    {
        "tool_json": ORCHESTRATOR_TOOL_JSON,
        "settings": {
            # stateful: never cache plan/status/finish results
            "async": True,
            "is_async": True,
            "project_settings": True,
            "session": True,
            "scope": "chat",
            "cache": False,
            "dual_response": True,
        },
        "tags": ["orchestration", "runs", "planning", "kanban", "sprint", "workflow"],
        "tool_call": orchestrator
    },
    {
        "tool_json": DELEGATE_TOOL_JSON,
        "settings": {
            # a delegate call creates cards and runs turns: never cache it
            "async": True,
            "is_async": True,
            "project_settings": True,
            "session": True,
            "scope": "chat",
            "cache": False,
            "dual_response": True,
        },
        "tags": ["orchestration", "delegation", "subagents", "parallel", "kanban"],
        "tool_call": delegate
    },
    # -- Computer sessions: whole desktops/VMs/remote machines ---------------
    {
        "tool_json": GET_COWORKING_IMAGE_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "coworking", "image", "gallery", "definition"],
        "tool_call": get_coworking_image,
    },
    {
        "tool_json": CREATE_COWORKING_IMAGE_TOOL_JSON,
        "settings": COWORKING_IMAGE_TOOL_SETTINGS,
        "tags": ["computer", "coworking", "image", "docker", "build", "live-changes"],
        "tool_call": create_coworking_image,
    },
    {
        "tool_json": START_COMPUTER_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "linux", "windows", "macos", "vm", "session"],
        "tool_call": start_computer,
    },
    {
        "tool_json": COMPUTER_ACTION_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "mouse", "keyboard", "ocr", "automation"],
        "tool_call": computer_action,
    },
    {
        "tool_json": COMPUTER_SCREENSHOT_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "screenshot", "ocr", "vision"],
        "tool_call": computer_screenshot,
    },
    {
        "tool_json": COMPUTER_STATUS_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "status"],
        "tool_call": computer_status,
    },
    {
        "tool_json": COMPUTER_CONTROL_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "control", "handoff"],
        "tool_call": computer_control,
    },
    {
        "tool_json": COMPUTER_ACTIVITY_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "activity", "co-driving"],
        "tool_call": computer_activity,
    },
    {
        "tool_json": SAVE_COMPUTER_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "library", "snapshot", "reuse"],
        "tool_call": save_computer,
    },
    {
        "tool_json": FINISH_COMPUTER_TOOL_JSON,
        "settings": COMPUTER_TOOL_SETTINGS,
        "tags": ["computer", "desktop", "cleanup"],
        "tool_call": finish_computer,
    },
    # -- Browser scripts: reusable per-site navigation recipes ---------------
    # Source of truth: codx/junior/tools/browser_script_tools.py
    # (list_browser_scripts, get_browser_script, save_browser_script,
    #  delete_browser_script). Spread here so this file never has to be
    # rewritten when the recipe tool set grows.
    *BROWSER_SCRIPT_TOOLS,
    # -- CISO: security gates callable by a profile --------------------------
    # Source of truth: codx/junior/tools/ciso_tools.py
    # The detectors, the policy engine and the automatic gates live in
    # codx/junior/security/ciso/. These entries only expose the explicit
    # actions a profile may take (audit, review, validate, redact, policy).
    {
        "tool_json": SECURITY_AUDIT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "audit", "secrets", "malicious-code", "compliance"],
        "tool_call": security_audit
    },
    {
        "tool_json": SECURITY_SCAN_CONTENT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "scan", "pre-write", "validation"],
        "tool_call": security_scan_content
    },
    {
        "tool_json": SECURITY_REVIEW_CHANGES_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "review", "diff", "pull-request", "git"],
        "tool_call": security_review_changes
    },
    {
        "tool_json": SECURITY_CHECK_COMMAND_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "command", "shell", "guard"],
        "tool_call": security_check_command
    },
    {
        "tool_json": RUN_COMMAND_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["command", "shell", "exec", "git", "tests"],
        "tool_call": run_command
    },
    {
        "tool_json": SETTINGS_READ_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["settings", "configuration", "assistant", "read"],
        "tool_call": settings_read
    },
    {
        "tool_json": SETTINGS_SCHEMA_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["settings", "configuration", "assistant", "documentation", "schema", "read"],
        "tool_call": settings_schema
    },
    {
        "tool_json": SETTINGS_PROPOSE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["settings", "configuration", "assistant", "approval"],
        "tool_call": settings_propose
    },
    {
        "tool_json": SECURITY_REDACT_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "redaction", "secrets", "logs"],
        "tool_call": security_redact
    },
    {
        "tool_json": SECRETS_LIST_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "secrets", "vault", "handle"],
        "tool_call": secrets_list
    },
    {
        "tool_json": SECRETS_REQUEST_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "secrets", "vault", "request"],
        "tool_call": secrets_request
    },
    {
        "tool_json": SECURITY_POLICY_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["security", "ciso", "policy", "configuration"],
        "tool_call": security_policy
    },
    # -- QA: quality gates callable by a profile -----------------------------
    # Source of truth: codx/junior/tools/qa_tools.py
    # The suite discovery, the runner, the change->test mapper, the coverage
    # reader and the gate live in codx/junior/quality/qa/. These entries only
    # expose the explicit actions a profile may take (plan, run, review,
    # coverage, flaky, policy).
    {
        "tool_json": QA_PLAN_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["qa", "quality", "plan", "tests", "discovery"],
        "tool_call": qa_plan
    },
    {
        "tool_json": QA_RUN_TESTS_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True, dual_response=True, scope="chat", cache=False, timeout_seconds=1800
        ).dict(),
        "tags": ["qa", "quality", "tests", "run", "verification"],
        "tool_call": qa_run_tests
    },
    {
        "tool_json": QA_REVIEW_CHANGES_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True, dual_response=True, scope="chat", cache=False, timeout_seconds=1800
        ).dict(),
        "tags": ["qa", "quality", "gate", "diff", "coverage", "verification"],
        "tool_call": qa_review_changes
    },
    {
        "tool_json": QA_COVERAGE_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["qa", "quality", "coverage", "threshold"],
        "tool_call": qa_coverage
    },
    {
        "tool_json": QA_FLAKY_CHECK_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True, dual_response=True, scope="chat", cache=False, timeout_seconds=1800
        ).dict(),
        "tags": ["qa", "quality", "flaky", "stability"],
        "tool_call": qa_flaky_check
    },
    {
        "tool_json": QA_POLICY_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["qa", "quality", "policy", "configuration"],
        "tool_call": qa_policy
    },
    # -- Quality guardians: fast checks + evidence-bound AI review -----------
    # Source of truth: codx/junior/tools/quality_tools.py and
    # codx/junior/quality/guardians/. A guardian is a profile whose file_match
    # selects its files; these tools manage, run, fix and teach the guardians.
    {
        "tool_json": QUALITY_GUARDIANS_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "session": True,
            "project_settings": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
        },
        "tags": ["quality", "guardian", "profiles", "checks", "bootstrap", "learning"],
        "tool_call": quality_guardians
    },
    {
        "tool_json": QUALITY_REVIEW_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "session": True,
            "project_settings": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
            "timeout_seconds": 1800,
        },
        "tags": ["quality", "guardian", "review", "diff", "project", "file-type"],
        "tool_call": quality_review
    },
    {
        "tool_json": QUALITY_FIX_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "session": True,
            "project_settings": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
            "timeout_seconds": 1800,
        },
        "tags": ["quality", "guardian", "fix", "auto-fix", "verification"],
        "tool_call": quality_fix
    },
    {
        "tool_json": QUALITY_FEEDBACK_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True, session=True, dual_response=True, scope="chat", cache=False
        ).dict(),
        "tags": ["quality", "guardian", "feedback", "suppression", "learning"],
        "tool_call": quality_feedback
    },
    {
        "tool_json": QUALITY_POLICY_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["quality", "guardian", "policy", "configuration", "cost"],
        "tool_call": quality_policy
    },
    {
        "tool_json": DOCKERHUB_WHOAMI_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["dockerhub", "docker", "registry", "auth", "devops"],
        "tool_call": dockerhub_whoami
    },
    {
        "tool_json": DOCKERHUB_PUBLISH_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True, dual_response=True, scope="chat", cache=False, timeout_seconds=1800
        ).dict(),
        "tags": ["dockerhub", "docker", "registry", "publish", "release", "devops"],
        "tool_call": dockerhub_publish
    },
    {
        "tool_json": DOCKERHUB_TAGS_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["dockerhub", "docker", "registry", "tags"],
        "tool_call": dockerhub_tags
    },
    {
        "tool_json": DOCKERHUB_REPOSITORIES_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["dockerhub", "docker", "registry", "repositories"],
        "tool_call": dockerhub_repositories
    },
    {
        "tool_json": DOCKERHUB_DELETE_TAG_TOOL_JSON,
        "settings": ToolSettings(project_settings=True, dual_response=True, scope="chat", cache=False).dict(),
        "tags": ["dockerhub", "docker", "registry", "delete", "devops"],
        "tool_call": dockerhub_delete_tag
    },
    # -- codx-junior platform automation through the MCP server ---------------
    # The tool impersonates the signed-in user with a short-lived delegation and
    # enforces their project permissions. It is async because the MCP call is
    # HTTP + file IO; ``inject_user`` is the turn's authenticated account, never
    # a model-supplied value.
    {
        "tool_json": CODEX_API_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "session": True,
            "inject_user": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
            "parallel": False,
            "timeout_seconds": 120,
        },
        "tags": [
            "codx", "api", "mcp", "automation", "permissions",
            "boards", "kanban", "tasks", "projects", "profiles",
        ],
        "tool_call": codx_api
    },
    # -- voice / workspace assistant -----------------------------------------
    # Projects, tasks, screens and support in one schema. The voice assistant
    # only receives this tool (plus settings and UI automation), so the prompt
    # stays small and the model spends the turn answering, not choosing a tool.
    {
        "tool_json": ASSISTANT_WORKSPACE_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="chat",
            cache=False,
            parallel=False,
            timeout_seconds=120,
        ).dict(),
        "tags": [
            "assistant", "voice", "workspace", "projects", "tasks",
            "support", "navigation",
        ],
        "tool_call": assistant_workspace,
    },
    {
        "tool_json": SETTINGS_APPLY_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="chat",
            cache=False,
            parallel=False,
        ).dict(),
        "tags": ["settings", "configuration", "assistant", "apply", "confirmation"],
        "tool_call": settings_apply,
    },
    # -- Messenger channels -------------------------------------------------
    # A channel (Chat with mode='channel') shows ONE section with its summary
    # and its pinned resources, and can start a meeting. The UI
    # (client/src/components/messenger/MessengerChannelResources.vue) calls the
    # same ChannelManager through /api/channels, so the assistant and the panel
    # can never drift apart.
    {
        "tool_json": CHANNEL_RESOURCES_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="chat",
            cache=False,
            parallel=False,
        ).dict(),
        "tags": [
            "channel", "messenger", "resources", "pin", "links", "files",
            "meet", "calendar", "chat",
        ],
        "tool_call": channel_resources,
    },
    {
        "tool_json": CHANNEL_SUMMARY_TOOL_JSON,
        "settings": ToolSettings(
            project_settings=True,
            session=True,
            dual_response=True,
            scope="chat",
            cache=False,
            parallel=False,
        ).dict(),
        "tags": ["channel", "messenger", "summary", "recap", "digest", "notes"],
        "tool_call": channel_summary,
    },
    {
        "tool_json": CHANNEL_MEETING_TOOL_JSON,
        "settings": {
            "async": True,
            "is_async": True,
            "project_settings": True,
            "session": True,
            "dual_response": True,
            "scope": "chat",
            "cache": False,
            "parallel": False,
            "timeout_seconds": 120,
        },
        "tags": ["channel", "messenger", "meeting", "meet", "call", "video"],
        "tool_call": channel_meeting,
    },
]

# Made with ❤️ by codx-junior

# Made with ❤️ by codx-junior