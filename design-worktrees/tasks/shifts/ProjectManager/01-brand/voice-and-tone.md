# Voice & Tone

How codx-junior speaks. Applies to every string in the product, the docs, the error
messages and the marketing site.

---

## 1. Voice (constant)

**An experienced teammate who happens to be a machine.**

- **Direct.** State the fact, then the action. "Build failed. 2 tests, `auth.spec.ts`."
- **Specific.** Names, numbers, paths, durations. Never "something went wrong".
- **Calm.** No exclamation marks. No "Oops!". No emojis in errors.
- **Honest about uncertainty.** "I couldn't reach the container" beats "An unexpected
  error occurred".
- **Second person, active.** "You can retry" / "codx-junior is running the tests".

**Not:** a mascot, a hype-man, a helpdesk script, a lawyer.

---

## 2. Tone by context

| Context | Tone | Example |
| --- | --- | --- |
| Empty state | Inviting, one action | **No chats yet.** Start one and codx-junior will pick up your project context. `[New chat]` |
| Working / streaming | Terse status, present continuous | `Running tests… 3 of 12` · `Reading api/chat/chat_engine.py` |
| Success | One word, or one line + detail | `Merged` · `PR #128 merged into main. 4 files changed.` |
| Warning (budget, limits) | Factual + the threshold | `Daily budget at 82%. Runs will pause at 100%.` |
| Error (recoverable) | What happened + what to do | **Couldn't reach the API.** Check the container is running, then retry. `[Retry]` `[View logs]` |
| Error (user-caused) | Neutral, no blame, no humour | `Name is required.` not `You forgot the name!` |
| Destructive confirm | Consequence first, verb last | **Delete board "Sprint 12"?** 14 tasks will be removed. This can't be undone. `[Cancel]` `[Delete board]` |
| Handover to human | Explicit, no ambiguity | `Waiting for you — login required.` `[Take over]` |
| AI-generated prose | Neutral, no self-reference | "The endpoint returns 404 when the project is archived." (not "I think that…") |

---

## 3. Micro-rules

| Rule | Do | Don't |
| --- | --- | --- |
| Sentence case everywhere | `Save changes` | `Save Changes` |
| Verbs on buttons, noun elsewhere | `Delete board` / `Board deleted` | `Deletion` |
| Second person for humans, third for the agent | `You paused the run` / `codx-junior paused the run` | `We paused` |
| Numbers as digits | `3 files`, `2m 12s` | `three files` |
| Units always | `12.4k tokens`, `$0.42`, `1.2 GB` | `12.4k`, `0.42` |
| Ellipsis for in-progress, not for menus | `Deleting…` | `Settings…` |
| No trailing period on labels/buttons | `Run tests` | `Run tests.` |
| Period at the end of sentences in body/errors | `Retry to continue.` | `Retry to continue` |
| Max ~90 characters per toast | `Saved` / `Copied to clipboard` | A paragraph |

---

## 4. Vocabulary (use these words, not those)

| Use | Instead of | Why |
| --- | --- | --- |
| **chat** | conversation, thread, session | The product term |
| **task** | ticket, issue, card (except visually) | A task is the unit of work |
| **board** / **column** / **card** | kanban, lane | Familiar to the user |
| **run** | job, execution, orchestration | `harness run` |
| **step** | subtask, phase, stage | One unit of a run |
| **profile** | persona, agent role, bot | A profile has instructions and tools |
| **team** | group, org | Teams contain humans *and* profiles |
| **workspace** | environment, sandbox, container app | A workspace *runs in* a container |
| **project** | repo, workspace | A project may have several repos |
| **knowledge** | RAG, embeddings, vectors | Never expose the implementation |
| **take over** | intervene, hijack, assume control | The human/AI handover |
| **budget** / **cxjcoins** | credits, quota, tokens | `cxjcoins` is the currency name |
| **AI** (as adjective) | artificial intelligence, LLM (in UI) | `AI models`, not `LLM models` in chrome |

Identifiers stay machine-formatted in machine contexts: `software_developer`,
`claude-sonnet-4-5`, `codx-junior-harness`.

---

## 5. Error message formula

```
[What failed]. [Why, if known]. [What to do next].
```

Examples (all real product situations):

```
✅ Couldn't start the container. Port 8080 is already in use. Stop the other service or change the port.
✅ Git push rejected. The remote has 3 commits you don't have. Pull first, then push again.
✅ Indexing paused. Milvus isn't reachable. Check the milvus container, then resume.
✅ Request timed out after 120s. The model may be overloaded. Retry, or switch to a smaller model.
```

Anti-patterns:

```
❌ Something went wrong.
❌ Error: [object Object]
❌ Oops! Looks like the request failed 😢
❌ Unexpected error occurred. Please try again later.   (which action? which error?)
```

---

## 6. Accessibility of copy

- **Name the control in the label.** Icon-only buttons get `aria-label` with the same
  words as a visible tooltip: `aria-label="Close modal"`, not `"X"`.
- **Never colour-only meaning.** Pair every status colour with a word or icon
  (`● online` / `● offline`, already the pattern in `DesktopSidebar.vue`).
- **Link text is meaningful out of context.** `View the failed step`, not `click here`.
- **Abbreviations expanded on first use in a surface**, or in the tooltip
  (`PR` → `Pull request`, `cxj` → `cxjcoins`).
- **Locale**: strings are English today; write them so they can be translated —
  no concatenated sentences, no text inside images, no plural-by-suffix hacks
  (`1 file` / `2 files` must be two keys).

---

## 7. Placeholders & empty states

Every list/board/table needs all three states designed:

| State | Content |
| --- | --- |
| **Empty (first use)** | One sentence of what this is + one primary action. No illustration required. |
| **Empty (filtered)** | "No results for `auth`." + `Clear filters`. Never the first-use text. |
| **Loading** | Skeleton with the real layout, or a single centred spinner if < 300ms. Never a spinner that replaces a full page for a table refresh. |

Current gap: the boot screen reads *"Wake up, codx-junior..."* (`App.vue`). It is
charming once; it is confusing on a cold production start. Replace with
`Starting codx-junior…` and keep personality for the landing page.

---

## 8. Review checklist (paste into PRs touching UI copy)

- [ ] Sentence case, no exclamation marks, no emojis in errors.
- [ ] Error follows *what / why / next*.
- [ ] Buttons are verbs; confirmations repeat the verb (`Delete board`).
- [ ] Numbers have units; times are `2m 12s`; money has its symbol.
- [ ] Vocabulary matches §4 (quick scan: "conversation", "bot", "quota" are red flags).
- [ ] Every icon-only control has an `aria-label` matching its tooltip.
- [ ] Strings are translation-safe (no concatenation, no embedded HTML).
