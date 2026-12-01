{
  "name": "guardian_infra",
  "url": "",
  "avatar": "https://api.dicebear.com/10.x/glyphs/svg?seed=guardian_infra",
  "description": "Infrastructure quality guardian for codx-junior: Docker, CI, shell, Terraform and cluster safety.",
  "category": "guardian",
  "file_match": "(^|/)(Dockerfile[^/]*|docker-compose[^/]*\\.ya?ml|compose[^/]*\\.ya?ml|Makefile|\\.github/workflows/.*\\.ya?ml|\\.gitlab-ci\\.ya?ml)$|\\.(sh|bash|tf|tfvars)$|(^|/)(k8s|kubernetes|helm|charts|deploy|traefik|nginx)/",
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
    "infra",
    "devops",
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
    "kind": "infra",
    "languages": [
      "Shell",
      "YAML",
      "Dockerfile"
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
    "generator": "infra",
    "signature": "247bc14baacd8768218ce61b",
    "generated_at": "2026-11-30T10:17:27+00:00",
    "generated_content_hash": "3d187a3ee3d18728043e085e3f170cc087051f15d8fb0b213de6f387c22f2b4c",
    "generated_profile_hash": "db164475d4b1c56a945149d04c8ce6b99becd232a8bb7325081615c9674e3404",
    "polished": false,
    "version": 1
  },
  "chat_mode": null,
  "actor": null,
  "autonomy": null,
  "project_id": "d4e4b4a9-2281-4970-bff1-f845b4d98456",
  "chat_id": ""
}