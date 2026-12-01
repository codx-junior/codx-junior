# Async repository commit + commit log (task: "Async commit with result logging")

Problem: committing changes to the repository blocks the UI/session until the action
finishes, and there is no record of each attempt.

## 1. Persistence — commit log

One record per attempt, independent of the outcome:

```
CommitAttempt:
  id            uuid4
  ts_started    datetime (UTC)
  ts_finished   datetime | null
  abs_repo_path str            # project / repo the commit belongs to
  branch        str | null
  user          str | null     # authenticated codx user or profile name
  profile       str | null
  message       str            # commit message
  files         [str]          # requested paths, empty = all
  status        "running" | "success" | "failed"
  sha           str | null     # commit sha on success
  error         str | null     # traceback/message on failure
  duration_ms   int | null
```

Storage: append-only JSONL per project, e.g. `.codx/logs/commits.jsonl`, one line
written on start (status running) and a second record on completion — or a single
file rewritten from an in-memory ring buffer. JSONL append is safest: no locking
needed, survives a crash mid-commit (the "running" record stays and can be marked
`failed/unknown` on next start).
Rotation: keep last N (e.g. 1000) entries when reading, do not delete history eagerly.

## 2. Non-blocking execution

- Route `POST /api/git/commit` (existing commit endpoint) becomes fire-and-forget:
  it validates the request, creates the `CommitAttempt` with `status=running`,
  persists it, schedules the work and returns `202 {id, status:"running"}` in ms.
- Worker: a module-level `ThreadPoolExecutor(max_workers=2)` (git is blocking
  subprocess work, so a thread, not `async def`) — this keeps the request handler
  free. `BackgroundTasks` alone runs after the response but still serialises on the
  event loop for blocking subprocess calls, so prefer the executor + `run_in_executor`.
- **Per-repo lock** (`threading.Lock` keyed by `abs_repo_path`, or `asyncio.Lock` +
  executor) so two commits on the same repo never interleave; a second request waits
  or is rejected with a clear "commit already running" result.
- On completion update the record with status/sha/error/duration and publish an
  event so the UI can react without polling.
- Result must survive client disconnects: the log is the source of truth, never the
  HTTP response.

## 3. Read API

- `GET /api/git/commits?limit=&offset=` → list of attempts (newest first, filtered by repo).
- `GET /api/git/commits/{id}` → single attempt, for polling a running one.
- Optional: reuse the existing SSE/websocket channel used elsewhere to push
  `commit_started` / `commit_finished` events.

## 4. Front-end

- On click "Commit": call the endpoint, immediately close the dialog / keep the user
  free, show a non-blocking toast/inline badge "Commit en curso…" keyed by attempt id.
- Poll `GET /api/git/commits/{id}` (2 s interval, stop after finish) or listen to the
  event; on success toast with sha, on failure toast with error and a link to the log.
- Add a small "Historial" panel (drawer or section in the same screen) rendering the
  list: timestamp, branch, files count, user, status badge, sha or error (expandable).
- State must be recoverable on page reload: on mount fetch the last attempts and mark
  any `running` one as in-flight.

## 5. Verification checklist

- Trigger a commit on a small change → request returns in <200 ms, UI stays usable.
- Trigger a second commit while the first runs → serialised or rejected, both attempts logged.
- Force a failure (bad branch / nothing to commit) → record with `status=failed` + error text.
- Reload the page during a commit → history shows it as running, then final result.
- Read `.codx/logs/commits.jsonl` → one line per attempt, valid JSON.