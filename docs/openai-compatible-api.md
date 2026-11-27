# OpenAI-compatible API (global PATs)

codx-junior exposes an OpenAI-compatible endpoint whose **routing unit is the
profile**: the client sends the profile name in the `model` field and the
request is served by that profile of that project.

```
OPENAI_BASE_URL=http://<codx-junior-host>/api
OPENAI_API_KEY=cxj_pat_...
model=<profile>                 # or <project>/<profile>, or api_settings.model_name
```

> Base URL ends at `/api`: the routes are `/api/v1/models`,
> `/api/v1/chat/completions`, `/api/v1/conversations/{id}`.

## 1. PATs are global, never owned by a user

A personal access token is a **machine credential of the installation**
(`ApiToken` in the `api_tokens` section of the global settings):

* it stores no owner — it keeps working when the user who created it leaves,
  changes password or is disabled;
* only the SHA-256 **digest** of the secret is persisted, plus a short
  non-secret `prefix` so an admin can recognise it in a list;
* the secret is returned **once**, by `POST /api/api-tokens`;
* a token can be disabled, re-expired or revoked at any time, and every request
  re-checks it (`/api/v1/...` answers `401 invalid_api_key` otherwise).

## 2. The PAT declares the profiles it can reach

`profiles` on the token is the authorisation list. An entry is a profile name,
`<project>/<profile>` or the profile's `api_settings.model_name`.

| `profiles` | Meaning |
|---|---|
| `["developer", "demo/reviewer"]` | exactly those profiles (an explicit grant wins over `api_settings.active`) |
| `[]` or `["*"]` | every profile already published through the API (`api_settings.active`) |

`GET /api/v1/models` returns **only** the models that token may use, so a client
cannot even see the rest. A model outside the grant answers
`404 model_not_found`.

## 3. Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/models` | profiles granted to the PAT |
| `GET` | `/api/v1/models/{model}` | one model (the profile) |
| `POST` | `/api/v1/chat/completions` | chat; `model` = profile, SSE when `stream: true` |
| `POST` | `/api/v1/completions` | legacy alias (`prompt` becomes the user message) |
| `GET` | `/api/v1/conversations/{conversation_id}` | recover a previous conversation |

Authentication: `Authorization: Bearer cxj_pat_...` (the legacy `authentication`
header is accepted too).

## 4. Recovering a previous conversation

A conversation **is** the chat codx-junior already persists in the project, so
nothing extra is stored and the conversation shows up in the UI like any other
chat.

```bash
# 1) open a conversation
curl -s http://localhost:19980/api/v1/chat/completions \
  -H "Authorization: Bearer $CODEX_PAT" -H 'content-type: application/json' \
  -d '{"model":"developer","messages":[{"role":"user","content":"hello"}]}'
# -> { ..., "conversation_id": "4f2c..." }

# 2) continue it later (send the id back, with or without the history)
curl -s http://localhost:19980/api/v1/chat/completions \
  -H "Authorization: Bearer $CODEX_PAT" -H 'content-type: application/json' \
  -d '{"model":"developer","conversation_id":"4f2c...","messages":[{"role":"user","content":"and then?"}]}'

# 3) read the stored transcript
curl -s http://localhost:19980/api/v1/conversations/4f2c... -H "Authorization: Bearer $CODEX_PAT"
```

The answer always carries the id, in the body (`conversation_id`) and in the
`x-codx-conversation-id` header.

### Should we follow the OpenAI Conversations API?

Partly — and that is what is implemented:

* **Adopted**: the id-based contract. `conversation_id` on
  `chat/completions` is what every OpenAI-compatible client can round-trip, and
  `GET /v1/conversations/{id}` returns the Conversations-API shape
  (`object`, `created_at`, `metadata`, `data` items) so a client already written
  against that object can read it. A plain `messages` list is included for
  clients that just want role/content pairs.
* **Not adopted (yet)**: `POST /v1/conversations`, item-level CRUD
  (`/conversations/{id}/items`), truncation strategies and server-side item
  streaming. They add a second storage model next to the chat that already
  exists, and the value ("resume where I left off") is already covered.
  Conversation history duplication is avoided by aligning the stored tail with
  the incoming head, so a client that resends the whole history and a client
  that sends only the new message both work.

A conversation found in a different project than the one the `model` resolves to
is rejected with `409 conversation_project_mismatch` instead of silently mixing
two projects.

## 5. Admin endpoints

Admin session required (`require_admin`):

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/api-tokens` | list tokens (never a secret or a digest) |
| `GET` | `/api/api-tokens/profiles` | profiles that can be granted (`exposed` flag) |
| `POST` | `/api/api-tokens` | create; the `token` field is shown once |
| `PATCH` | `/api/api-tokens/{id}` | rename, re-grant, disable, re-expire |
| `DELETE` | `/api/api-tokens/{id}` | revoke immediately |

```bash
curl -s http://localhost:19980/api/api-tokens \
  -H "Authorization: Bearer $ADMIN_SESSION" -H 'content-type: application/json' \
  -d '{"name":"n8n workflow","profiles":["developer"],"description":"nightly triage"}'
```

## 6. Tests

```bash
PYTHONPATH=api python -m pytest api/tests/test_api_tokens_openai_api_chatGPTLikeApi.py -q
```

They prove: the secret is only stored as a digest, a token has no owner, the
model list is the token's grant, `model` routes the request to the profile,
`conversation_id` continues a conversation without duplicating its history and
`GET /v1/conversations/{id}` recovers it.
