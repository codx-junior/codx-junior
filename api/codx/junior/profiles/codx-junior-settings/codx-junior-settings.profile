{
  "name": "codx-junior-settings",
  "url": "",
  "avatar": "https://api.dicebear.com/10.x/glyphs/svg?seed=codx-junior-settings",
  "description": "Settings assistant. Explains global and project settings, reads the settings models and their field documentation, looks facts up on the public web, and prepares approval-gated changes. It can ONLY read the settings, read the field documentation, search/fetch public web pages and propose a change: the settings are written when the user clicks Apply. It never runs shell, git or file tools.",
  "category": "assistant",
  "file_match": "",
  "content": null,
  "parsed_content": null,
  "path": "",
  "profiles": [],
  "team": [],
  "llm_model": "",
  "use_knowledge": true,
  "tools": [
    "settings_read",
    "settings_schema",
    "settings_propose",
    "fetch_webpage",
    "web_search"
  ],
  "tags": [
    "settings",
    "assistant",
    "approval-gated",
    "read-only",
    "ui-context"
  ],
  "api_settings": {
    "active": false,
    "model_name": null,
    "description": null
  },
  "project_id": "",
  "effort": {
    "reasoning_effort": "medium",
    "max_iterations": 8,
    "max_tool_calls": 3,
    "max_tool_rounds": 12,
    "continue_on_tool_limit": true,
    "continuations": 1,
    "continuation_max_iterations": 4,
    "continuation_max_calls": 2,
    "wall_clock_seconds": 180.0,
    "target_seconds": 240.0,
    "stop_on_wall_clock": false,
    "validation": "none"
  }
}
