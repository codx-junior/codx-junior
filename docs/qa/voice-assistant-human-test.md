# codx-junior assistant — human test quick guide

Instance: **https://dev.codx-junior.ai**
Environment: dev stack, API restarted with the assistant code. Hard-refresh the
browser once (`Ctrl/Cmd + Shift + R`) so the new client store/top-bar loads.

## 0. Before you start

- Log in as the admin user. The account language used by the test is **Spanish**
  (`es`).
- Check `https://dev.codx-junior.ai/api/health` returns `200`.
- Allow microphone access for the site.
- If the browser has no speech engine, the call still works by typing in the call
  panel; use Chrome/Edge for the full experience.

## 1. Open the assistant

1. Click the **Assistant entry in the left bar** (branded icon, between Home and
   WORK). It is visible from every view; the top-bar assistant badge is the
   compact equivalent.
2. The `codx-junior assistant` call panel opens and a chat called
   `codx-junior assistant` is created/opened in the active project.
3. Expected: it greets you in Spanish with **“Te escucho.”**, not “I’m
   listening.”

## 2. Language check (the important one)

Speak or type:

> “¿Cómo están los proyectos?”

Expected:

- The answer is in **Spanish**, short (1–3 sentences), and mentions the visible
  projects or the active project’s task summary.
- No markdown/code/list is read aloud.
- The generated chat message is in Spanish.

If it answers in English:

1. Open **Account settings** and set **Assistant language** to **Español**.
2. End the call, hard-refresh, and start again.
3. Confirm the call panel’s language selector also says Español (`es-ES`).

Then test a deliberate switch:

1. Click the language icon in the call controls and choose **English**.
2. Ask “How many tasks are in progress?”
3. Expected: an English answer.
4. Switch back to Español and confirm the next answer is Spanish.

## 3. Project and task status

Say/type:

> “¿Qué tareas hay en curso en este proyecto?”

> “¿Cómo va el proyecto <name>?”

> “Dime las últimas tareas que se han movido.”

Expected:

- Real task/board names and counts, not invented ones.
- If it needs detail, it may call the workspace tool; the final answer should
  still be one short spoken turn.
- Ask “¿Qué tarea es <name>?” and check it can identify the task and its
  board/column/status.

## 4. Create and move a task (safe project)

Use a scratch project or a non-critical board.

> “Crea una tarea en <project>: prueba del asistente. Descripción: comprobar que
> la creación por voz funciona, sin tocar código.”

Expected:

- It asks for the missing name/description if you omitted one.
- It creates the task and reports the task ID/board/column.
- Open the task board: the task is there.

Then:

> “Mueve esa tarea a review.”

> “Ponle prioridad alta.”

Expected: the task moves/changes and the assistant confirms the new state.
Verify in the board.

## 5. Start a task

> “Empieza la tarea <name>.”

Expected:

- Only after an explicit start request, it reports the task is running in the
  background.
- The task chat shows the agent working (or queued).
- Ask “¿Cómo va la tarea <name>?” for status.

Do not use this test on a production project unless you want the agent to work
on it.

## 6. Open screens

> “Abre el tablero de tareas.”

> “Abre los ajustes del proyecto.”

> “Abre el explorador de archivos.”

> “Abre la pantalla de reuniones.”

Expected: the screen opens. The call panel stays available.

> “Abre el proyecto <other-project>.”

Expected while the call is open: it refuses and explains that switching projects
would detach the call; it can still read/update the other project by voice.
After ending the call, the same request should open the project.

## 7. Settings — propose, then confirm

Use a safe, reversible setting.

> “Cambia el modelo del proyecto a <model>.”

Expected:

1. It reads the current value and **proposes** the change.
2. It explicitly says the change is waiting for confirmation.
3. Nothing is written yet.
4. Say **“Sí, aplícalo.”**
5. Only then `settings_apply` runs and the assistant confirms.
6. Open Project/Global Settings to verify the value.

Negative checks:

- Say “no” to a proposal: nothing changes.
- A non-admin user asking for a **global** settings change must be refused.
- Do not confirm a proposal that names the wrong target/path.

## 8. Support / documentation

> “¿Cómo funciona el barge-in?”

> “¿Cómo configuro el instalador?”

Expected: a short Spanish answer based on the bundled docs, or a web-backed
answer when the docs do not cover it. No raw document dump is read aloud.

## 9. Interruption / human turn-taking

1. Ask a question that produces a longer answer.
2. While it is answering, start talking over it.

Expected:

- Playback stops immediately.
- The partial answer stays in the chat with an **interrupted** badge.
- The next answer acknowledges the interruption and follows your new words; it
  does not repeat the beginning of the cut-off answer.
- If you say “continúa” (“continue”), it may resume from where it stopped.

Also interrupt while the status is **Thinking…**. Expected: that thought is
cancelled and it listens to you.

## 10. Persistence

1. End the call.
2. Open the `codx-junior assistant` chat.
3. Expected: all utterances, tool results the assistant mentioned, and
   interrupted answers are in the transcript.
4. Send a text message in the same chat. Expected: the assistant continues with
   the same conversation history.

## Pass criteria

| Check | Pass |
| --- | --- |
| Left-bar Assistant opens the call | ☐ |
| Default answers are **Spanish** | ☐ |
| Language switch works both ways | ☐ |
| Project/task facts match the board | ☐ |
| Create/move task works and is visible | ☐ |
| Start task runs only when asked | ☐ |
| Open screens works; project switch is refused during call | ☐ |
| Settings proposal needs explicit yes | ☐ |
| Support answer is useful and short | ☐ |
| Barge-in stops audio + marks interruption | ☐ |
| Interruption is remembered next turn | ☐ |
| Transcript survives ending the call | ☐ |

## If something fails

- **No Assistant entry:** hard-refresh; check the dev instance is the current build (the entry sits between Home and WORK in the left bar).
- **No audio:** browser `SpeechSynthesis`/server TTS may be unavailable; the
  answer is in the chat.
- **Answers in English:** check Account settings → Assistant language and the
  call language selector; end and restart the call.
- **“A task turn is already running”:** stop the task turn, then retry the voice
  action.
- **Settings not visible in the panel:** reopen the settings screen after the
  assistant confirms the apply.
- **API check:** `https://dev.codx-junior.ai/api/health` should be `200`.
