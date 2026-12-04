# Quick chat mode (`mode="quick"`)

Quick mode is the "answer me now" chat mode: it exists because a request that
needed one Traefik file took **6m 45s** in a task-mode chat — 24 tool calls, a
knowledge pre-load, a plan and a post-turn summary request.

Select it from the chat mode menu (**Quick**, ⚡) or set `mode="quick"` on the
chat (API/UI). Everything below is enforced on the server, not asked of the
model.

## What a quick turn does differently

| | task / harness turn | **quick turn** |
| --- | --- | --- |
| Effort tier | `agile` (30 rounds, 8 calls/round, 3 budget renewals) | **`quick`** (6 rounds, 3 calls/round, **no** renewal) |
| Clock | advisory (20 min target, never stops) | **enforced 120 s** — cut gracefully, the work so far is delivered |
| Reasoning effort | `high` | `low` |
| Knowledge (RAG) | one search per turn (embeddings + vector scan + file reads) | **skipped** |
| Post-turn summary | one extra model call per turn | **skipped** |
| System prompt | full profile/harness contract + delivery report | **QUICK MODE section**: few tool calls, no plan, no delivery report |
| `is_refine` (document rewrite) | yes | no |

A profile may still tune a quick turn through its `effort` block, but the quick
caps can only be **tightened**, never reopened: `quick_policy` clamps
iterations, tool calls, rounds and the clock, and always drops
`continue_on_tool_limit`.

## Where it lives

- `api/codx/junior/ai/smol/constants.py` — `QUICK_*` budget constants and the
  `QUICK_SYSTEM_SECTION` prompt text.
- `api/codx/junior/ai/smol/effort.py` — `quick_policy()` / tier `quick`
  (`effort_for(..., effort_name="quick")`).
- `api/codx/junior/ai/smol/smol_agent.py` — resolves the tier named in the
  internal `effort` payload (`{"name": "quick"}`) and renders the quick
  wall-clock notice.
- `api/codx/junior/chat/chat_engine.py` — `CHAT_MODE_QUICK`, `_is_quick`,
  `quick_effort_budget()`, `quick_system_section()`, knowledge disabled and the
  summary/auto-init calls skipped.
- `client/src/store/chats.js` (`CHAT_MODES.quick`), `ChatIcon.vue`,
  `ChatNavigatorDrawer.vue`, `vibe/ChatPanelHeader.vue` — the menu entry.

## Tests

```bash
cd api && .venv/bin/python -m pytest tests/test_quick_chat_mode.py tests/test_effort.py -q
```
