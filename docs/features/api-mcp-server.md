# codx-junior as an MCP server

Every codx-junior instance exposes its own **Model Context Protocol (MCP)
server**. An external application or model can connect to it, discover the
projects the credential can reach and operate the same boards, columns and tasks
the UI uses.

This is the inverse of [MCP connections](/features/mcp-connections): there
codx-junior is the *client* of a CRM/helpdesk bridge; here codx-junior is the
*server* other agents call.

::: tip One identity, one permission check
Every MCP tool runs as the authenticated user. A personal access token cannot do
more than its scopes allow, and it always stays inside the project it is bound
to. A profile automating the platform for a user uses the same path with a
short-lived delegation, so the user's project permissions apply.
:::

## Endpoint

```text
POST   /api/mcp        JSON-RPC 2.0 (streamable HTTP)
GET    /api/mcp        405: no server-initiated SSE stream is offered
DELETE /api/mcp        close the session (best effort)
GET    /api/mcp/info   server and tool metadata (human/UI discovery)
```

The transport implements MCP 2025-03-26 and 2025-06-18 over streamable HTTP:
`initialize`, `notifications/initialized`, `tools/list`, `tools/call`, `ping`.
Responses are JSON. The optional `Mcp-Session-Id` response header is returned on
`initialize` and echoed by clients. Session ids carry no authorization and are
accepted statelessly across API workers; every request is authenticated on its
own.

## Credentials

| Credential | Use | Project scope |
| --- | --- | --- |
| Personal access token (`cxj_pat_…`) | External apps and models. | **Required.** Open the target project, create the token in Account settings and give it `api:read` / `api:write` (or pass `project_id` when creating it through the API). |
| Browser session | Testing from the UI / same-origin tools. | The user's projects. |
| Delegation token | Internal `codx_api` tool only. | Always the turn's project; expires in minutes. |

A **global** token (no project binding) is refused by every project tool with
`project_binding_required`. This is deliberate: a machine credential must not
guess which project it can reach.

Send the token as `Authorization: Bearer cxj_pat_…` (the `authentication` and
`x-api-key` aliases are also accepted, matching the OpenAI-compatible API).

Scopes:

| Scope | Allows |
| --- | --- |
| `api:read` | `codx_whoami`, `codx_list_projects`, `codx_list_profiles`, `codx_list_boards`, `codx_get_board`, `codx_list_tasks`, `codx_get_task`. |
| `api:write` | Everything `api:read` allows plus creating, updating and deleting boards, columns and tasks. |

Open the target project, then create the token in **Account settings → Personal
Access Tokens** with the `api:read` / `api:write` scopes. The clear token is
shown once; the UI binds it to the active project.

```bash
export CODX_PAT=cxj_pat_...
curl -s https://codx.example/api/mcp/info \
  -H "Authorization: Bearer $CODX_PAT" | jq
```

## Connect an MCP client

Use the streamable-HTTP URL and send the token as a bearer. For example, a JSON
client configuration:

```json
{
  "mcpServers": {
    "codx-junior": {
      "type": "http",
      "url": "https://codx.example/api/mcp",
      "headers": {
        "Authorization": "Bearer cxj_pat_..."
      }
    }
  }
}
```

Clients that only speak stdio can bridge an HTTP MCP server with a small proxy
such as `mcp-remote`:

```json
{
  "mcpServers": {
    "codx-junior": {
      "command": "npx",
      "args": [
        "mcp-remote",
        "https://codx.example/api/mcp",
        "--header",
        "Authorization: Bearer ${CODX_PAT}"
      ]
    }
  }
}
```

## Protocol walkthrough

Initialize (the response carries `Mcp-Session-Id`):

```bash
curl -s -D- https://codx.example/api/mcp \
  -H "Authorization: Bearer $CODX_PAT" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
      "protocolVersion": "2025-03-26",
      "capabilities": {},
      "clientInfo": {"name": "my-app", "version": "1.0"}
    }
  }'
```

List the tools:

```bash
curl -s https://codx.example/api/mcp \
  -H "Authorization: Bearer $CODX_PAT" \
  -H "Mcp-Session-Id: <id>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}'
```

Create a board with columns:

```bash
curl -s https://codx.example/api/mcp \
  -H "Authorization: Bearer $CODX_PAT" \
  -H "Mcp-Session-Id: <id>" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "id": 3,
    "method": "tools/call",
    "params": {
      "name": "codx_create_board",
      "arguments": {
        "name": "Delivery",
        "columns": ["Backlog", "Doing", "Done"]
      }
    }
  }'
```

The result contains a human-readable `content` block and, when the operation
returns structured data, an MCP `structuredContent` object:

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [{"type": "text", "text": "✅ Board created: **Delivery** ..."}],
    "structuredContent": {
      "status": "created",
      "board": {"name": "Delivery", "columns": ["Backlog", "Doing", "Done"]}
    },
    "isError": false
  }
}
```

A tool that cannot do its job (no project permission, unknown column, incomplete
arguments) returns `isError: true` with the reason in `content`; the model can
correct itself without a protocol restart. An unknown tool, malformed JSON or a
bad request is a JSON-RPC error.

## Tools

| Tool | Access | Purpose |
| --- | --- | --- |
| `codx_whoami` | read | User, role, credential, scopes and accessible projects. |
| `codx_list_projects` | read | Projects the credential can reach and the permission on each. |
| `codx_list_profiles` | read | Profile names/descriptions/tags (never prompts or knowledge). |
| `codx_list_boards` | read | Boards with columns, ids and the valid task states. |
| `codx_get_board` | read | One board with its columns. |
| `codx_create_board` | write | Create a board with its columns. |
| `codx_update_board` | write | Rename a board or change its description. |
| `codx_delete_board` | write | Delete a board (`force` deletes its tasks). |
| `codx_create_column` | write | Add a column to a board. |
| `codx_delete_column` | write | Remove a column (`force` for a non-empty one). |
| `codx_list_tasks` | read | Filter tasks by board, column, status or text. |
| `codx_get_task` | read | One task with its conversation. |
| `codx_create_task` | write | Create a task card (name and description required). |
| `codx_update_task` | write | Move/update status, priority, assignees, tags, progress. |

Board and task writes delegate to the same implementation the UI and the
`project_manager` agent tool use. The MCP server is a typed facade over the
control plane, not a second kanban implementation.

## Profile automation (impersonation)

The `codx-junior` harness profile has the `codx_api` tool. When the user asks it
to create a board — *"create a board called Delivery with Backlog, Doing and
Done"* — the flow is:

1. `ChatEngine` knows the authenticated user and the project.
2. `codx_api` mints a **delegation token**: signed with the installation secret,
   bound to that user, project and chat, valid for 10 minutes
   (`CODX_JUNIOR_MCP_DELEGATION_TTL_SECONDS`, hard cap 1 hour).
3. The tool POSTs `tools/call codx_create_board` to the local `/api/mcp` with the
   delegation token. The token is never shown to the model.
4. The MCP server authenticates the delegation, resolves the project and checks
   the user's permission with the same parent-inheritance walk as the project
   list.
5. The board is created and the result returns to the turn.

The delegation cannot be replayed on the ordinary API: the session login path
rejects its `typ` claim. It cannot reach another project, and it expires even if
a tool call hangs. If the loopback HTTP endpoint is unavailable, the tool falls
back to the in-process dispatcher with the same principal, so the authorization
rules do not change.

Other profiles can use the same tool by granting `codx_api` in their profile
**tools** list.

## Security boundaries

- **The user's permissions are the boundary.** Project membership (or an admin
  role) is required by every project tool. MCP does not add a bypass.
- **PAT scopes are checked before arguments.** A read-only token never sees a
  write tool in `tools/list` and gets `insufficient_scope` if it calls one.
- **Tokens stay project-bound.** Switching `project_id` on a bound credential is
  refused with `project_scope_denied`.
- **No generic HTTP tool.** The server exposes typed operations; it does not let
  a model call arbitrary API paths.
- **No prompts or knowledge in discovery.** `codx_list_profiles` returns
  metadata, never the profile content or its knowledge files.
- **Audit.** Every call is logged with the user, credential kind, tool and error
  flag. Use the API logs to trace who changed a board.
- **Sessions are not credentials.** `Mcp-Session-Id` is a protocol convenience;
  each request is authenticated independently.

## Environment

| Variable | Default | Purpose |
| --- | --- | --- |
| `CODX_JUNIOR_MCP_URL` | `http://127.0.0.1:${CODX_JUNIOR_API_PORT:-19980}/api/mcp` | Loopback endpoint used by the `codx_api` agent tool. |
| `CODX_JUNIOR_MCP_DELEGATION_TTL_SECONDS` | `600` | Lifetime of an internal delegation (60–3600). |

## Tests

```bash
cd api && pytest tests/test_mcp_server.py -q
```

The suite covers the HTTP protocol, tool discovery, board/task creation in a real
temporary project, project permission denial, parent-project inheritance, PAT
scopes, project binding, delegation signatures and session rejection, and the
`codx_api` impersonation/fallback paths.

## Current limits

- No server-initiated SSE stream; `POST` JSON-RPC and `DELETE` are enough for
  every current MCP client.
- No OAuth discovery: machine clients use a PAT. The browser session works for
  same-origin tools.
- The tool set is the control plane (projects, boards, tasks, profiles). File,
  shell and browser operations are intentionally not exposed over MCP.
