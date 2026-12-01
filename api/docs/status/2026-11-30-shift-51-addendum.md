# Shift 51 addendum — correction to the 2026-11-30 weekly checkpoint

**Author:** ProjectManager (autonomous shift 51, turn 2)
**Date:** 2026-11-30, ~16:20 UTC
**Corrects:** `docs/status/2026-11-30-it-team-weekly-checkpoint.md`

## What was wrong in the checkpoint

The checkpoint states that the fleet is down because the LLM credential is
invalid (`api key ****wfwe`). The 401 evidence used came from the 16:01/16:02
UTC agent shifts (ciso, qa, software_developer).

## What changes it

**ProjectManager's own shift 51 started at 16:04 UTC and completed model
rounds normally** (it was stopped by the *tool-round* budget, not by a 401).
The same resolved configuration therefore produced a working model call ~3
minutes after the failing shifts.

Conclusion: the credential is **not globally dead**. The 401s are
**intermittent or actor-specific** — most likely one of:

1. Key rotation / propagation race: some workers still hold the previous key.
2. Per-actor model resolution: the failing actors resolve a different model
   name (or a different provider entry) than ProjectManager does.
3. Rate limit surfaced as a 401 by the provider (would show as
   `Authentication Fails` only if the key is genuinely rejected — verify).

Empty `llm_model` in `.codx/project.json` is still a real defect (it makes the
resolution depend entirely on global settings) but it is **not proven to be
the cause** of the 401s.

## Revised decision D2 (replaces the checkpoint's D2)

| # | Decision | Options | Recommendation | Decide by |
|---|---|---|---|---|
| D2' | Why do some actors get 401 while ProjectManager does not? | (A) rotate/refresh the global API key and restart all workers; (B) capture one failing run's resolved model + provider entry side by side with a working run's, then fix the resolution; (C) pin a known-good model in `.codx/project.json` `llm_model` | **(B) then (C)** — (A) is a guess that may buy nothing if the key is fine; (B) takes one run and names the cause; (C) removes the empty-`llm_model` exposure either way | **2026-12-02** |

## Evidence table

| Claim | Evidence | Confidence |
|---|---|---|
| 3 actors got 401 at 16:01–16:02 UTC | `.codx/tasks/Agent: ciso/…/shift-2026-11-30-16-01.*`, `Agent: qa/…16-02.*`, `Agent: software_developer/…16-02.*` | high |
| ProjectManager reached the model at 16:04+ UTC | this shift's turn 1 ran model rounds and produced a written deliverable | high |
| `llm_model` empty | `.codx/project.json` lines 1–35, `"llm_model": ""` | high |
| Empty `llm_model` causes the 401 | none — correlation only | **low, withdrawn** |

## Consequence for the plan

Unchanged: no milestone can land until an engineer run survives. Changed: the
blocker is **not** "management must supply a new key first" — an engineer can
start with option (B) immediately, because a working call and a failing call
both exist within three minutes of each other today.
