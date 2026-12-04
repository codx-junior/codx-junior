# codx-junior assistant (voice)

The **codx-junior assistant** is the always-available voice entry point: a
mic in the top bar, like Alexa or Siri, that can talk about the workspace and
act on it. It is the same call overlay as the chat voice conversation, upgraded
with a curated toolset so a spoken turn can inspect projects, manage tasks,
change settings and answer support questions.

The conversation is stored in a normal chat called **codx-junior assistant**
(per project, board `codx-junior`), so a later text message sees the same
history and the transcript can be read, searched or exported.

## Starting it

| Action | Where |
| --- | --- |
| **Assistant** | The branded Assistant entry in the left bar. It is visible from every view and opens/creates the project's assistant chat and starts the call immediately. A green **Live** badge appears while the call is running. |
| **Ask codx-junior** | Microphone/assistant badge in the top bar (desktop) and mobile top bar. Same destination as the left-bar entry. |
| **Call a specific chat** | Phone button in a chat header, or *Voice call* in the composer ⋯ menu. |
| **Resume** | The left-bar Assistant entry (Live badge), *Voice calls…* in the composer menu, or the home-screen voice entry. |

The **left-bar Assistant** is the primary "Alexa" path: one click, no setup
panel, one persistent assistant conversation per project, available from every
screen. The top-bar badge is the same entry in compact form. The chat-header
phone is the "call this task" path and keeps the call attached to that chat.

## What you can ask

| Area | Examples |
| --- | --- |
| Workspace | *“How are the projects doing?”*, *“What is the active project?”*, *“What changed recently?”* |
| Task status | *“How many tasks are in progress?”*, *“What is blocked in payments?”*, *“Show me the login task.”* |
| Tasks | *“Create a task in payments: fix the login timeout, the form gives up after 30 seconds.”*, *“Move it to review”*, *“Assign it to Ana”*. |
| Start work | *“Start the login task”* — the assistant creates/processes it in the background and reports where it is. |
| Open screens | *“Open the task board”*, *“Open the file explorer”*, *“Open project payments”*, *“Open the next meeting screen”*. |
| Settings | *“Switch the project model to …”*, *“Turn the voice feature off”* — the assistant reads, proposes and waits for an explicit **yes** before applying. |
| Support | *“How does barge-in work?”*, *“How do I configure the installer?”* — answers from the bundled docs and the public web. |
| Reports | *“Hazme el informe de hoy”*, *“Informe de los últimos dos días”* — evolution/daily report of a period (`report`): what was really delivered, what was only written down, what failed and why, and what never started, grouped by project and status. An empty period is answered with “no data”. |
| Meetings | *“Open a meeting”* opens the Meet screen; meetings are then created/joined with the normal UI. |

The assistant never invents project facts: it calls `assistant_workspace` first,
then answers from the tool result. The spoken answer stays short even when the
tool returned a lot of data; the full result remains in the chat/tool trace.

## The toolset

A spoken assistant turn is a **tool-enabled, minimal-system** turn. The profile
role and the short-spoken-turn overlay are the system prompt; the agent workflow
and global prompt are deliberately left out.

| Tool | Use |
| --- | --- |
| `assistant_workspace` | Projects, task status/list/get/create/update/start, open project/task/screen, bundled support docs. Cross-project reads and writes respect the signed-in user's project permissions. |
| `codx_api` | Boards, columns, profiles and other platform management through the signed-in user's MCP identity. |
| `settings_read` / `settings_propose` / `settings_apply` | Read settings, prepare a change, and apply it only after the user confirms. |
| `ticket_query` | Company/project tickets and support queues. |
| `web_search` / `fetch_webpage` | Public web answers when the bundled docs do not cover the question. |
| `ui_action` / `ui_state` | Global UI automation: open an app, click, highlight, fill; read what the browser reported. |

### Safety rules

- **Settings never change silently.** `settings_propose` only stores a proposal;
  `settings_apply` requires `confirm=true` and the assistant only sets it after
  the user explicitly confirms. Global changes require an admin.
- **Project permissions apply.** The assistant can only read/manage projects the
  signed-in user can open in the UI.
- **The call acts as the signed-in user.** Anyone speaking while the call is open
  can ask it to do user-level actions; keep the call private and mute the
  microphone when you step away.
- **Task writes are validated by the same project manager used by the UI.** An
  unknown board, column or state is rejected with the available options.
- **Starting work is explicit.** `create_task` creates the task; only
  `start_task`/explicit "start it" processes it in the background.
- **Switching projects is refused during a call** because the call is attached to
  the current chat/project. The assistant can still read and change the other
  project; ask it to open the project after the call ends.

## Tasks the assistant creates are harness sessions

A spoken *“create a task …”* does not leave a loose board card: it creates a
**harness session** (`HarnessSessionService`), so the task lands on the
project's `Harness` board (`Working`) with the `codx-junior` profile and the
harness brief, and it appears in **Harness mode** next to the sessions started
from the composer — the transcript, the phases and the delivery report are
followed there like any other session.

The session runs in the project checkout (no worktree is cut behind your back).
If you name a destination (*“create it in Bugs, Backlog, high priority”*) the
session is moved there afterwards with the board validation the UI uses; it
stays in the harness list, because harness membership is the harness tag, never
the board.

## What stays in the chat

The assistant chat uses the normal message model:

- user utterances: `meta_data.voice = { session_id, language, mode: "conversation", source: "voice" }`;
- assistant answers: normal streamed messages;
- interrupted answers: `meta_data.voice_interruption` with what was heard;
- tool calls: the final answer and the visible UI actions; tool payloads are not
  copied into the transcript unless the assistant repeats a fact.

The dedicated assistant chat is a normal chat, so it can be continued by text,
searched, exported, archived or deleted like any other conversation.

## Limitations

- The assistant can open screens but cannot fill a multi-step form reliably; for
  a complex flow it opens the screen and tells the user what to press.
- Meetings are created in the Meet screen; the voice assistant can open it but
  does not yet invite profiles/participants into a new meeting.
- Project switching during a live call is refused by design (see above).
- The quality of the spoken interaction still depends on the browser's
  `SpeechRecognition`/`SpeechSynthesis`, or on the optional server STT/TTS
  backends documented in [Voice conversation](/features/voice-conversation).
