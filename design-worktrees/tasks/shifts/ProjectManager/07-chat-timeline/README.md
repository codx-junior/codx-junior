# Chat turn timeline — feature design

**Status:** mockup (design only, no product code changed).
**Entry point:** [`01-mockup/index.html`](01-mockup/index.html) — open it directly in a browser.

A timeline visualisation of the **processing events of one chat message**, in the spirit of
the Chrome DevTools performance/network panels: one lane per concern, a shared time axis,
and an insights rail that flags the anomalies you would otherwise only find by reading logs.

---

## 1. Why

A chat turn is a black box that can take 1s or 90s. Today the product shows
`ChatEntryTimeline` (a vertical list of events) and `ToolEventRow` / `LifecycleEventRow`
rows — accurate but flat: you cannot see **where the time went**, **what overlapped**, or
**what stalled**. The turnaround data is already on the response message
(`Message.tool_events`, `Message.lifecycle_events`, run analytics), so the only missing
piece is the visualisation.

The design promise of the brand applies literally here:
*"the machine is working; here is exactly what it is doing, and here is where you take over."*

---

## 2. Screens & components

| Screen | Component | What must work |
| --- | --- | --- |
| Chat thread | **In-message strip** (`strip`) | Compressed 11px strip of the turn inside the assistant message + `duration · rounds · tools`. Click → opens the full panel. |
| Chat turn panel | **Turn header + metrics** | Name, chat id, model, run id, status pill; metrics: total, LLM, tools, subtasks, idle/wait, tokens, cost. |
| Chat turn panel | **Toolbar** | Category filters, zoom −/+, Fit, Replay, visible window label. |
| Chat turn panel | **Waterfall** (`Waterfall`) | Sticky lane gutter + ruler, one row per lane, one row per tool call, instant markers, playhead. |
| Chat turn panel | **Minimap** | Whole-turn overview + draggable brush showing the visible window. |
| Chat turn panel | **Insights rail** | Deterministic checks (see §5), each jumps to the offending event and zooms to it. |
| Chat turn panel | **Details rail** | Everything about the selected event: kind, status, start/end/duration, meta, error; Zoom to / Copy JSON. |

### Lanes

| Lane | Row content | Colour |
| --- | --- | --- |
| `Events` | instant markers: message sent, run error, turn done | magenta / red / green |
| `Turn` | root bar = the whole run | magenta → purple gradient |
| `LLM` | one bar per round: hatched **wait for first token** + solid **reading response (stream)** | info blue |
| `Tools` | one row per tool call, waterfall-packed | success green, red when failed |
| `Subtasks` | child chat spawned by the turn | violet |
| `Storage` | `persist message` / `sio emit` | amber |

---

## 3. Mock API contract

| Method | Path | Payload |
| --- | --- | --- |
| `GET` | `/api/chats/:chat_id/messages` | `{ chat: { id, name, project, messages[] } }` |
| `GET` | `/api/chats/:chat_id/turns/:turn_id/timeline` | `{ id, name, chat_id, model, profiles, duration, events[], insights[] }` |

Event shape — deliberately aligned with the real models in `api/codx/junior/db.py`
(`ToolEvent`, `LifeCycleEvent`):

```json
{
  "id": "e4",
  "kind": "tool",              // message | run | llm | tool | subtask | persist | socket | error | done
  "lane": "tools",             // events | turn | llm | tools | subtasks | io
  "label": "fetch_webpage",
  "start": 10700,              // ms from the turn start
  "dur": 7940,                 // null = instant event (marker)
  "status": "ok",              // ok | error
  "meta": { "args": { "url": "…" }, "response": "18.4 KB markdown", "cached": false }
}
```

Insight shape: `{ severity: "error|warning|info", title, detail, at, eventId }`.

Mapping to the shipping model when this becomes real:

| Timeline field | Source today |
| --- | --- |
| `run` event | `Message.lifecycle_events[]` (`status`, `run_id`, `duration_ms`, `error`) |
| `tool` event | `Message.tool_events[]` (`tool`, `request`, `response`, `output`, `duration_ms`, `status`, `error`) |
| `llm` event | run analytics (`prompt_tokens`, `completion_tokens`, TTFT) + `LLM_*` `AgentEventType`s |
| `subtask` event | child `Chat` (`parent_id`, `created_at`, `updated_at`, own analytics) |
| `storage` event | `ChatEventBridge` persist / `EventManager` emit |
| `error` marker | `Message.error`, `RUN_ERROR`, `TOOL_ERROR` |

---

## 4. What's mocked

- **3 turns** of one chat (`t_B` slow is the default, `t_A` healthy, `t_C` failed) with
  hand-written events that mirror the real shapes and edge cases.
- **`mockFetch`** — route table + 160–420ms latency + a `?_fail=1` failure injection wired
  to the *Force error* switch in the top bar.
- **Insights are computed at runtime** from the events (not hard-coded), so the rules are
  testable by switching turns.
- Seed data only: no network, no backend, no auth.
- `localStorage["mock.codx.timeline.v1"]` keeps the selected turn, filters, tool-row
  collapse state and strip visibility. *Reset mock* clears it.

---

## 5. Insight rules (deterministic, threshold-based)

| Rule | Threshold | Severity |
| --- | --- | --- |
| Run failure (`RUN_ERROR` / turn aborted) | any | error |
| Tool / LLM failure | any | error |
| Slow tool | `dur > 5s` | warning |
| Silent gap (no event, no heartbeat) | `gap > 8s` | warning |
| Same tool + identical arguments twice | any | warning |
| Slow first token (TTFT) | `ttft > 2.5s` | warning |
| Subtask holds the turn open | `dur > 15s` | warning |
| Low streaming throughput | `< 45 tok/s` | info |
| Retried after a tool error | `< 1s` later | info |

A turn with no match renders the empty state — *"No anomalies detected"* — which is the
healthy case, not a missing feature.

---

## 6. Try it

1. Default turn (`Slow turn`): 7 insights. Click **Slow tool · fetch_webpage** → the
   waterfall zooms to the 7.9s bar and selects it.
2. Click **Silent gap · 37.8s** → the window jumps to the empty stretch between
   `project_read_file` and LLM round 2. That is what a stall looks like.
3. **Replay** — the turn redraws in ~13s with a playhead; bars appear as their event
   arrives. Stop it and the pending bars come back.
4. Switch to **Failed turn** → 5 insights; the tool error, the stream error and the run
   error each land on the exact bar.
5. **Force error** → the endpoint returns HTTP 500 and the panel shows the retry state.
6. Scroll the waterfall: **wheel = zoom**, **drag = pan**, **minimap brush = pan**,
   **↑/↓ = walk events**, **F = fit**, **Reset mock** clears storage.

---

## 7. Open questions before build

- **Placement:** a togglable panel inside the message (`ChatEntryTimeline` replacement) vs.
  a right-side inspector for the whole chat. The mockup assumes the first, with the strip
  as the always-visible summary.
- **Live mode:** during an in-flight turn the timeline must grow in real time from the
  `message_event` stream — the Replay control is a stand-in for that behaviour.
- **Retention:** the timeline is heavier than a log line; only synthesise it for the last N
  turns, or persist a compact span record per turn.
- Do we want the insights to be **actionable** (e.g. "disable this tool" / "raise timeout")?
  The mockup stops at navigation.
