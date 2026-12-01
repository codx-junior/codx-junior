{
  "name": "guardian_data",
  "url": "",
  "avatar": "https://api.dicebear.com/10.x/glyphs/svg?seed=guardian_data",
  "description": "Data quality guardian for codx-junior: additive migrations, query safety and schema consistency.",
  "category": "guardian",
  "file_match": "\\.(sql|graphql|gql|proto)$|(^|/)migrations?/",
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
    "data",
    "sql",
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
    "kind": "data",
    "languages": [
      "CSS",
      "JavaScript",
      "Less",
      "Python",
      "SCSS",
      "TypeScript",
      "Vue"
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
      }
    ],
    "severity": "medium",
    "blocking_severity": "high",
    "auto_fix": false,
    "ignore_paths": [],
    "auto_generated": true,
    "generator": "data",
    "signature": "247bc14baacd8768218ce61b",
    "generated_at": "2026-11-30T10:17:27+00:00",
    "generated_content_hash": "3ae2145c004cb1eff43a434a63a714a0911fbb86ea345f83d72214f81a61bc86",
    "generated_profile_hash": "67c954c9033a2af91d6296cbe315683aa8306566e7e0ba48326a794fc9bff06e",
    "polished": false,
    "version": 1
  },
  "chat_mode": null,
  "actor": null,
  "autonomy": null,
  "project_id": "d4e4b4a9-2281-4970-bff1-f845b4d98456",
  "chat_id": ""
}