{
  "name": "guardian_docs",
  "url": "",
  "avatar": "https://api.dicebear.com/10.x/glyphs/svg?seed=guardian_docs",
  "description": "Documentation quality guardian for codx-junior: accuracy, structure, links and publish safety.",
  "category": "guardian",
  "file_match": "\\.(md|mdx|rst|adoc)$",
  "content": null,
  "parsed_content": null,
  "path": "",
  "profiles": [],
  "team": [],
  "llm_model": "",
  "use_knowledge": false,
  "user": null,
  "tools": [
    "project_read_file",
    "project_grep",
    "project_glob",
    "project_search",
    "project_changes",
    "project_structure",
    "read_folder",
    "profile_learning",
    "profile_knowledge_search",
    "quality_review",
    "quality_guardians"
  ],
  "tags": [
    "quality",
    "guardian",
    "docs",
    "auto-generated"
  ],
  "effort_name": null,
  "effort": null,
  "api_settings": {
    "active": false,
    "model_name": null,
    "description": null
  },
  "guardrails": {
    "enabled": false,
    "scope": null,
    "scope_keywords": [],
    "blocked_topics": [],
    "scope_similarity_threshold": 0.35,
    "allowed_tools": [],
    "refusal_message": "I can only answer questions within my configured scope.",
    "risk_threshold": 10.0,
    "use_llm_classifier": false,
    "decision_mode": "rules",
    "decision_model": "",
    "fail_closed": false,
    "max_input_chars": 0,
    "max_output_chars": 0
  },
  "guardian": {
    "enabled": true,
    "kind": "docs",
    "languages": [
      "Markdown"
    ],
    "triggers": [
      "change",
      "staged",
      "manual"
    ],
    "checks": [
      {
        "id": "conflict-markers",
        "title": "Conflict-Markers",
        "kind": "builtin",
        "builtin": "conflict_markers",
        "command": [],
        "fix_command": [],
        "cwd": "",
        "attach_paths": true,
        "timeout_seconds": 120,
        "severity": "critical",
        "enabled": true
      },
      {
        "id": "markdown-links",
        "title": "Markdown-Links",
        "kind": "builtin",
        "builtin": "markdown_links",
        "command": [],
        "fix_command": [],
        "cwd": "",
        "attach_paths": true,
        "timeout_seconds": 120,
        "severity": "low",
        "enabled": true
      }
    ],
    "severity": "medium",
    "blocking_severity": "high",
    "auto_fix": false,
    "ignore_paths": [],
    "auto_generated": true,
    "generator": "docs",
    "signature": "247bc14baacd8768218ce61b",
    "generated_at": "2026-11-30T10:17:27+00:00",
    "generated_content_hash": "d1267834a6cbb758dd23860891b4d4489c857fbbc8fc7f114c5a087dd84f3263",
    "generated_profile_hash": "16a1848225d1f3e90286bd96aa62b27779d8b3ce8a7305e5844fc47b7e7700df",
    "polished": false,
    "version": 1
  },
  "chat_mode": null,
  "actor": null,
  "autonomy": null,
  "project_id": "d4e4b4a9-2281-4970-bff1-f845b4d98456",
  "chat_id": ""
}