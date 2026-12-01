# Knowledge (RAG)

codx-junior indexes each project so the AI can find the right code and documents before it answers or acts.

![Knowledge](/images/NOV2025/codx-junior-rag-knowledge.png)

## How it works

1. Project files are split into chunks with a code-aware splitter.
2. Chunks are embedded with the project's **embeddings model** and stored in the
   project's knowledge index (embedded **LanceDB**).
3. When a chat or an agent needs context, codx-junior searches the index, filters the results by relevance and passes them to the model.
4. The background worker re-indexes files as they change when **watching** is on.

## Search

* **Similarity search** with a configurable number of documents and relevance cutoffs.
* **AI search**: the model rewrites the query, searches with several terms and validates the results.
* **Keywords** and a **knowledge graph** help connect related files.
* Agents use the `project_search` tool with one or many queries at once.

Try queries yourself from the knowledge search dialog.

## Knowledge settings

Open **Settings → Knowledge settings** to:

* see index statistics and the list of indexed files,
* reload a single path or the whole project,
* delete sources from the index,
* edit **ignore patterns**,
* add **external folders** and include **sub-projects**,
* tune the search type, document count, relevance cutoff and RAG distance,
* enable tag extraction and document enrichment.

Chats can also be indexed: give a chat **knowledge topics** and its content becomes searchable knowledge for the project.

## Storage backend

The vector store is **LanceDB**, embedded in the API process
(`api/codx/junior/knowledge/knowledge_lancedb.py`). There is no external vector
database and no optional backend to install.

| Setting | `CODX_JUNIOR_KNOWLEDGE_BACKEND` | What runs |
| --- | --- | --- |
| **LanceDB** (`knowledge_lancedb.py`) — default | `lancedb` | embedded: on-disk, inside the API process, no service. Native BM25 + dense vectors fused with RRF |
| disabled | `none` | nothing; every method returns empty results |

The `Knowledge` coordinator lives in
`api/codx/junior/knowledge/knowledge_manager.py`; the selector is
`api/codx/junior/knowledge/knowledge_backend.py`.

Knowledge is built in: no extra container, no profile, no flag. It also needs an
**embeddings model** (`deepseek`, `openrouter` and `groq` do not provide one, so on
those providers search runs **lexical only**). If the embeddings stack fails to load,
the dense leg is switched off with one warning and the lexical leg keeps answering —
knowledge never prevents the API from booting.

## Background indexing load

The background worker does **not** poll every project on a short timer. Each
project has its own deadline: a check that finds changes reschedules the project
at the base interval, a check that finds nothing doubles the interval (up to the
maximum), and a failure gets its own exponential retry. Touching a project
through the API, or writing a file through codx-junior, wakes that project
without waiting for its next sweep. The API and the background worker are
separate processes, so the wake-up travels as a debounced marker file in the
shared runtime folder; the background worker consumes it on its next tick.

A shared projects root (for example a development box that mounts every
checkout) can be narrowed to the projects this instance is responsible for:

| Variable | Default | Meaning |
| --- | --- | --- |
| `CODX_JUNIOR_WATCH_PROJECTS` | empty (all watched projects) | Comma separated allow list of project names, project ids or paths |
| `CODX_JUNIOR_PROJECT_CHECK_INTERVAL_SECONDS` | `300` | Interval after a check that found changes |
| `CODX_JUNIOR_PROJECT_CHECK_MAX_INTERVAL_SECONDS` | `1800` | Upper bound for an idle project |
| `CODX_JUNIOR_PROJECT_CHECK_ACTIVITY_MIN_GAP_SECONDS` | `120` | Minimum gap between checks caused by API activity |
| `CODX_JUNIOR_MAX_FILES_PER_CHECK` | `200` | Files indexed by one check (the next check continues) |
| `CODX_JUNIOR_INDEX_QUIET_SECONDS` | `600` | A written file waits this long before it is indexed |
| `CODX_JUNIOR_PROJECT_WARM_INTERVAL_SECONDS` | `900` | Minimum gap between wiki/atlas warm-ups of a project |
| `CODX_JUNIOR_MAX_CONCURRENT_FILE_INDEXING` | `8` | How many files of one project are embedded concurrently |
| `CODX_JUNIOR_KNOWLEDGE_CLEANUP_INTERVAL_SECONDS` | `3600` | How often deleted sources are pruned |

A development instance (`CODX_JUNIOR_DEV`) that has no explicit allow list
scopes itself to the checkout it is developing (`CODX_JUNIOR_SOURCE` /
`CODX_JUNIOR_PATH`), so it does not re-index every other project in the shared
root.
