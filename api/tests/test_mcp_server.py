"""
Tests for codx-junior as an MCP **server**.

Two layers are covered:

* the protocol/HTTP surface (initialize, notifications, tools/list,
  tools/call, GET/DELETE, metadata) with a deterministic principal, and
* the authorization rules that make the feature safe: a delegation is only the
  *who*, project permissions and PAT scopes are still enforced, and a global PAT
  cannot guess a project.

The board/task assertions use the real kanban store in a temporary project, so a
"create a board with these columns" MCP call is proven to produce exactly the
board the UI would.

Run with::

    cd api && pytest tests/test_mcp_server.py -q
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from codx.junior.mcp_server import auth, server, tools
from codx.junior.mcp_server.errors import McpToolError
from codx.junior.model.user import CodxUser, ProjectPermission
from codx.junior.security import delegation, pat
from codx.junior.settings import CODXJuniorSettings


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _settings(root, project_id="project-1", project_name="Acme"):
    codx_path = root / ".codx"
    codx_path.mkdir(parents=True, exist_ok=True)
    return CODXJuniorSettings(
        project_id=project_id,
        project_name=project_name,
        codx_path=str(codx_path),
        abs_project_path=str(root),
        project_path=str(root),
    )


@pytest.fixture()
def project(tmp_path, monkeypatch):
    """One temporary project installed in the discovery catalogue."""
    settings = _settings(tmp_path / "acme")
    import codx.junior.project.project_discover as discover

    catalogue = {settings.project_id: settings}
    monkeypatch.setattr(
        discover, "find_all_projects", lambda *args, **kwargs: dict(catalogue)
    )
    monkeypatch.setattr(
        discover,
        "find_project_by_id",
        lambda project_id=None, **kwargs: catalogue.get(project_id),
    )
    return settings


@pytest.fixture()
def admin():
    """A codx-junior administrator: can access every project."""
    return auth.McpPrincipal(
        credential=auth.CREDENTIAL_SESSION,
        user=CodxUser(username="alice", role="admin"),
    )


@pytest.fixture()
def member():
    """A regular member with an explicit grant on project-1."""
    return auth.McpPrincipal(
        credential=auth.CREDENTIAL_SESSION,
        user=CodxUser(
            username="carol",
            role="user",
            projects=[
                ProjectPermission(project_id="project-1", permissions="user")
            ],
        ),
    )


def run(coro):
    """Run a single coroutine in a fresh loop (the tools are async)."""
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# Board/task operations
# ---------------------------------------------------------------------------


def test_create_board_with_columns_creates_the_ui_board(project, admin):
    """The example in the request: a new board with some columns."""
    result = run(
        tools.call_tool(
            admin,
            "codx_create_board",
            {
                "name": "Delivery",
                "columns": ["Backlog", "Doing", "Done"],
                "description": "Delivery board",
            },
        )
    )

    assert result.is_error is False
    assert "Delivery" in result.text
    assert result.structured["status"] == "created"

    from codx.junior.chat_manager import ChatManager

    document = ChatManager(settings=project).load_kanban()
    board = document["boards"]["Delivery"]
    assert [column["title"] for column in board["columns"]] == [
        "Backlog",
        "Doing",
        "Done",
    ]
    assert board["description"] == "Delivery board"


def test_list_boards_returns_columns_for_agents(project, admin):
    run(
        tools.call_tool(
            admin,
            "codx_create_board",
            {"name": "Delivery", "columns": ["Backlog", "Done"]},
        )
    )

    result = run(tools.call_tool(admin, "codx_list_boards", {}))

    assert result.is_error is False
    assert result.structured["count"] == 1
    board = result.structured["boards"][0]
    assert board["title"] == "Delivery"
    assert [column["title"] for column in board["columns"]] == ["Backlog", "Done"]


def test_create_task_then_move_it(project, admin):
    run(
        tools.call_tool(
            admin,
            "codx_create_board",
            {"name": "Delivery", "columns": ["Backlog", "Doing"]},
        )
    )
    created = run(
        tools.call_tool(
            admin,
            "codx_create_task",
            {
                "name": "Ship the release",
                "description": "Tag, build and publish.",
                "board": "Delivery",
                "column": "Backlog",
            },
        )
    )
    assert created.is_error is False

    task_id = created.structured["task"]["id"]
    moved = run(
        tools.call_tool(
            admin,
            "codx_update_task",
            {"task_id": task_id, "board": "Delivery", "column": "Doing"},
        )
    )
    assert moved.is_error is False
    assert "Doing" in moved.text

    read = run(tools.call_tool(admin, "codx_get_task", {"task_id": task_id}))
    assert read.is_error is False
    assert "Ship the release" in read.text


def test_invalid_destination_is_a_tool_error_not_a_crash(project, admin):
    run(
        tools.call_tool(
            admin, "codx_create_board", {"name": "Delivery", "columns": ["Backlog"]}
        )
    )
    result = run(
        tools.call_tool(
            admin,
            "codx_create_task",
            {
                "name": "Broken",
                "description": "Goes nowhere",
                "board": "Delivery",
                "column": "Missing",
            },
        )
    )
    assert result.is_error is True
    assert "Missing" in result.text or "column" in result.text.lower()


# ---------------------------------------------------------------------------
# Authorization
# ---------------------------------------------------------------------------


def test_non_member_cannot_read_the_project(project):
    outsider = auth.McpPrincipal(
        credential=auth.CREDENTIAL_SESSION,
        user=CodxUser(username="bob", role="user"),
    )
    with pytest.raises(McpToolError) as failure:
        run(tools.call_tool(outsider, "codx_list_boards", {"project_id": "project-1"}))
    assert failure.value.code == "project_access_denied"


def test_member_can_read_and_write(project, member):
    listed = run(tools.call_tool(member, "codx_list_boards", {}))
    assert listed.is_error is False

    created = run(
        tools.call_tool(
            member,
            "codx_create_board",
            {"name": "Member board", "columns": ["Todo"]},
        )
    )
    assert created.is_error is False


def test_bound_credential_cannot_switch_project(tmp_path, monkeypatch, admin):
    first = _settings(tmp_path / "one", project_id="project-1", project_name="One")
    second = _settings(tmp_path / "two", project_id="project-2", project_name="Two")
    import codx.junior.project.project_discover as discover

    catalogue = {first.project_id: first, second.project_id: second}
    monkeypatch.setattr(
        discover, "find_all_projects", lambda *args, **kwargs: dict(catalogue)
    )
    monkeypatch.setattr(
        discover,
        "find_project_by_id",
        lambda project_id=None, **kwargs: catalogue.get(project_id),
    )

    bound = auth.McpPrincipal(
        credential=auth.CREDENTIAL_DELEGATION,
        user=CodxUser(username="alice", role="admin"),
        project_id="project-1",
    )
    with pytest.raises(McpToolError) as failure:
        run(tools.call_tool(bound, "codx_list_boards", {"project_id": "project-2"}))
    assert failure.value.code == "project_scope_denied"


def test_permission_is_inherited_from_a_parent_project(tmp_path, monkeypatch):
    """The project list climbs parents; the MCP server must do the same."""
    root = tmp_path / "root"
    child = root / "child"
    parent = _settings(root, project_id="parent", project_name="Parent")
    child_project = _settings(child, project_id="child", project_name="Child")
    # The parent path is a prefix of the child path.
    child_project.abs_project_path = str(child)
    import codx.junior.project.project_discover as discover

    catalogue = {parent.project_id: parent, child_project.project_id: child_project}
    monkeypatch.setattr(
        discover, "find_all_projects", lambda *args, **kwargs: dict(catalogue)
    )
    user = CodxUser(
        username="dave",
        role="user",
        projects=[ProjectPermission(project_id="parent", permissions="user")],
    )

    permissions = discover.find_user_project_permissions(user, child_project)

    assert permissions == "user"


# ---------------------------------------------------------------------------
# PAT scopes
# ---------------------------------------------------------------------------


def _pat_principal(project_id="project-1", scopes=None):
    return auth.McpPrincipal(
        credential=auth.CREDENTIAL_PAT,
        pat=pat.PATRecord(
            id="token-1",
            token_hash="x" * 64,
            scopes=list(scopes or []),
            project_id=project_id,
        ),
        project_id=project_id,
    )


def test_read_only_pat_cannot_mutate(project):
    principal = _pat_principal(scopes=[pat.SCOPE_API_READ])
    visible = {tool.name for tool in tools.visible_tools(principal)}
    assert "codx_list_boards" in visible
    assert "codx_create_board" not in visible

    with pytest.raises(McpToolError) as failure:
        run(
            tools.call_tool(
                principal, "codx_create_board", {"name": "Not allowed"}
            )
        )
    assert failure.value.code == "insufficient_scope"


def test_write_pat_can_create_a_board(project):
    principal = _pat_principal(scopes=[pat.SCOPE_API_WRITE])
    result = run(
        tools.call_tool(
            principal,
            "codx_create_board",
            {"name": "External board", "columns": ["Todo"]},
        )
    )
    assert result.is_error is False


def test_global_pat_without_project_binding_is_refused(project):
    principal = _pat_principal(project_id="", scopes=[pat.SCOPE_API_READ])
    with pytest.raises(McpToolError) as failure:
        run(tools.call_tool(principal, "codx_list_boards", {}))
    assert failure.value.code == "project_binding_required"


def test_real_pat_authenticates_the_mcp_server(project, monkeypatch, tmp_path):
    """The full auth path: a persisted PAT becomes a project-bound principal."""
    store = pat.PATStore(path=str(tmp_path / "pat_tokens.json"))
    monkeypatch.setattr(auth, "PATStore", lambda: store)
    token, _record = store.create(
        username="",
        name="External MCP app",
        scopes=[pat.SCOPE_API_READ],
        project_id=project.project_id,
        project_name=project.project_name,
    )
    request = SimpleNamespace(
        headers={"authorization": f"Bearer {token}"},
        state=SimpleNamespace(),
    )

    principal = auth.resolve_principal(request)

    assert principal.credential == auth.CREDENTIAL_PAT
    assert principal.user is None
    assert principal.project_id == project.project_id
    listed = run(tools.call_tool(principal, "codx_list_boards", {}))
    assert listed.is_error is False
    # A read token never sees a write tool in the catalogue.
    names = {tool.name for tool in tools.visible_tools(principal)}
    assert "codx_create_board" not in names


def test_revoked_pat_is_rejected_by_the_mcp_server(project, monkeypatch, tmp_path):
    store = pat.PATStore(path=str(tmp_path / "pat_tokens.json"))
    monkeypatch.setattr(auth, "PATStore", lambda: store)
    token, record = store.create(
        username="",
        scopes=[pat.SCOPE_API_READ],
        project_id=project.project_id,
    )
    store.revoke(record.id, allow_any=True)
    request = SimpleNamespace(
        headers={"authorization": f"Bearer {token}"},
        state=SimpleNamespace(),
    )

    with pytest.raises(HTTPException) as failure:
        auth.resolve_principal(request)
    assert failure.value.status_code == 401


# ---------------------------------------------------------------------------
# Delegation tokens
# ---------------------------------------------------------------------------

DELEGATION_SECRET = "test-secret-" + "x" * 40


def test_delegation_token_roundtrip(monkeypatch):
    monkeypatch.setattr(
        delegation, "_signing_secret", lambda: DELEGATION_SECRET
    )
    token = delegation.create_mcp_delegation_token(
        CodxUser(username="alice"), project_id="project-1", chat_id="chat-9"
    )
    grant = delegation.resolve_mcp_delegation_token(token)
    assert grant is not None
    assert grant.username == "alice"
    assert grant.project_id == "project-1"
    assert grant.chat_id == "chat-9"
    assert grant.expires_at > 0


def test_delegation_token_is_rejected_with_another_secret(monkeypatch):
    monkeypatch.setattr(
        delegation, "_signing_secret", lambda: DELEGATION_SECRET
    )
    token = delegation.create_mcp_delegation_token(
        CodxUser(username="alice"), project_id="project-1"
    )
    monkeypatch.setattr(
        delegation, "_signing_secret", lambda: "another-" + "y" * 40
    )
    assert delegation.resolve_mcp_delegation_token(token) is None


def test_delegation_authenticates_the_mcp_server(project, monkeypatch):
    """The MCP auth path consumes the delegation and exposes its binding."""
    monkeypatch.setattr(
        delegation, "_signing_secret", lambda: DELEGATION_SECRET
    )
    user = CodxUser(username="alice", role="admin")
    monkeypatch.setattr(auth, "_load_user", lambda username: user)
    token = delegation.create_mcp_delegation_token(
        user, project_id=project.project_id, chat_id="chat-7"
    )
    request = SimpleNamespace(
        headers={"authorization": f"Bearer {token}"},
        state=SimpleNamespace(),
    )

    principal = auth.resolve_principal(request)

    assert principal.credential == auth.CREDENTIAL_DELEGATION
    assert principal.username == "alice"
    assert principal.project_id == project.project_id
    assert principal.chat_id == "chat-7"
    # A delegation is not a PAT and carries no token scopes.
    assert principal.pat is None
    assert principal.has_scope(pat.SCOPE_API_WRITE) is True


def test_delegation_token_is_not_a_session_credential(monkeypatch):
    """A delegation must not authenticate the ordinary API endpoints."""
    from codx.junior.security.user_management import UserSecurityManager

    monkeypatch.setattr(
        delegation, "_signing_secret", lambda: DELEGATION_SECRET
    )
    manager = UserSecurityManager.__new__(UserSecurityManager)
    monkeypatch.setattr(manager, "_signing_secret", lambda: DELEGATION_SECRET)

    token = delegation.create_mcp_delegation_token(
        CodxUser(username="alice"), project_id="project-1"
    )

    assert manager.get_user_from_token(token) is None
    # A normal session token still works.
    assert manager.get_user_from_token(manager.get_user_token(CodxUser(username="alice")))


# ---------------------------------------------------------------------------
# MCP transport
# ---------------------------------------------------------------------------


def _http_client(monkeypatch, principal) -> TestClient:
    monkeypatch.setattr(auth, "resolve_principal", lambda request: principal)
    from codx.junior.api.mcp import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _initialize(client: TestClient):
    response = client.post(
        "/api/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        },
    )
    return response


def test_http_initialize_notification_and_tools_list(project, admin, monkeypatch):
    client = _http_client(monkeypatch, admin)

    response = _initialize(client)
    assert response.status_code == 200
    assert response.headers.get(server.SESSION_HEADER)
    result = response.json()["result"]
    assert result["serverInfo"]["name"] == "codx-junior"
    assert result["capabilities"]["tools"]["listChanged"] is False
    session_id = response.headers[server.SESSION_HEADER]

    notification = client.post(
        "/api/mcp",
        headers={server.SESSION_HEADER: session_id},
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )
    assert notification.status_code == 202
    assert notification.text == ""

    listed = client.post(
        "/api/mcp",
        headers={server.SESSION_HEADER: session_id},
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert listed.status_code == 200
    names = {tool["name"] for tool in listed.json()["result"]["tools"]}
    assert "codx_create_board" in names
    assert "codx_list_tasks" in names
    annotations = next(
        tool for tool in listed.json()["result"]["tools"]
        if tool["name"] == "codx_create_board"
    )["annotations"]
    assert annotations["readOnlyHint"] is False


def test_http_tools_call_creates_a_board(project, admin, monkeypatch):
    client = _http_client(monkeypatch, admin)
    session_id = _initialize(client).headers[server.SESSION_HEADER]

    called = client.post(
        "/api/mcp",
        headers={server.SESSION_HEADER: session_id},
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "codx_create_board",
                "arguments": {
                    "name": "Delivery",
                    "columns": ["Backlog", "Doing", "Done"],
                },
            },
        },
    )
    assert called.status_code == 200
    result = called.json()["result"]
    assert result["isError"] is False
    assert "Delivery" in result["content"][0]["text"]
    assert result["structuredContent"]["status"] == "created"


def test_http_unknown_tool_is_a_jsonrpc_error(project, admin, monkeypatch):
    client = _http_client(monkeypatch, admin)
    session_id = _initialize(client).headers[server.SESSION_HEADER]
    response = client.post(
        "/api/mcp",
        headers={server.SESSION_HEADER: session_id},
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "does_not_exist", "arguments": {}},
        },
    )
    assert response.status_code == 200
    assert response.json()["error"]["code"] == server.METHOD_NOT_FOUND


def test_http_rejects_a_non_json_request(project, admin, monkeypatch):
    client = _http_client(monkeypatch, admin)
    response = client.post(
        "/api/mcp",
        content="not json",
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 415


def test_http_get_and_delete(project, admin, monkeypatch):
    client = _http_client(monkeypatch, admin)
    get = client.get("/api/mcp")
    assert get.status_code == 405
    assert "POST" in get.headers["allow"]

    session_id = _initialize(client).headers[server.SESSION_HEADER]
    delete = client.delete("/api/mcp", headers={server.SESSION_HEADER: session_id})
    assert delete.status_code == 204


def test_http_info_reports_tools_and_identity(project, admin, monkeypatch):
    client = _http_client(monkeypatch, admin)
    response = client.get("/api/mcp/info")
    assert response.status_code == 200
    body = response.json()
    assert body["server"]["name"] == "codx-junior"
    assert body["user"] == "alice"
    assert {tool["name"] for tool in body["tools"]} >= {
        "codx_whoami",
        "codx_create_board",
    }


def test_http_without_credentials_is_401(project):
    from codx.junior.api.mcp import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    response = TestClient(app).post(
        "/api/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
    )
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "missing_credentials"


# ---------------------------------------------------------------------------
# codx_api agent tool (impersonation)
# ---------------------------------------------------------------------------


def test_codx_api_is_available_to_wildcard_profiles():
    """The codx-junior harness profile grants '*' and must receive codx_api."""
    from codx.junior.tools import TOOLS, expand_tool_allowlist

    assert "codx_api" in expand_tool_allowlist(["*"])
    entry = next(
        tool for tool in TOOLS
        if tool["tool_json"]["function"]["name"] == "codx_api"
    )
    assert entry["settings"]["inject_user"] is True
    assert entry["settings"]["session"] is True
    assert entry["settings"]["cache"] is False


def test_codx_api_impersonates_the_turn_user(project, monkeypatch):
    """The tool mints a delegation for the current user, never a model value."""
    from codx.junior.mcp_server import client as mcp_client
    from codx.junior.tools import codx_api_tool

    monkeypatch.setattr(
        delegation, "_signing_secret", lambda: DELEGATION_SECRET
    )
    seen = {}

    def fake_call_tool_result(token, name, arguments, **kwargs):
        seen["grant"] = delegation.resolve_mcp_delegation_token(token)
        seen["name"] = name
        seen["arguments"] = arguments
        return {
            "content": [{"type": "text", "text": "board created"}],
            "isError": False,
        }

    monkeypatch.setattr(
        mcp_client, "call_tool_result", fake_call_tool_result
    )

    user = CodxUser(username="alice", role="admin")
    session = SimpleNamespace(settings=project, user=user)
    response = run(
        codx_api_tool.codx_api(
            action="create_board",
            name="Delivery",
            columns=["Backlog", "Doing", "Done"],
            user=user,
            session=session,
            chat_id="chat-1",
        )
    )

    assert "board created" in response.user_response
    assert seen["name"] == "codx_create_board"
    assert seen["arguments"]["name"] == "Delivery"
    assert seen["grant"].username == "alice"
    assert seen["grant"].project_id == project.project_id
    assert seen["grant"].chat_id == "chat-1"


def test_codx_api_falls_back_to_the_in_process_dispatcher(project, monkeypatch):
    """A loopback connection failure must not break the user's request."""
    from codx.junior.mcp import client as mcp_client
    from codx.junior.tools import codx_api_tool

    def unavailable(*args, **kwargs):
        raise mcp_client.McpError("MCP request failed: connection refused")

    monkeypatch.setattr(
        "codx.junior.mcp_server.client.call_tool_result", unavailable
    )

    user = CodxUser(username="alice", role="admin")
    session = SimpleNamespace(settings=project, user=user)
    response = run(
        codx_api_tool.codx_api(
            action="create_board",
            name="Fallback",
            columns=["Todo"],
            user=user,
            session=session,
        )
    )

    assert "Fallback" in response.user_response
    from codx.junior.chat_manager import ChatManager

    assert "Fallback" in ChatManager(settings=project).load_kanban()["boards"]


def test_codx_api_refuses_an_anonymous_turn(project):
    from codx.junior.tools import codx_api_tool

    session = SimpleNamespace(settings=project, user=None)
    response = run(
        codx_api_tool.codx_api(
            action="create_board",
            name="Nope",
            user=None,
            session=session,
        )
    )

    assert "signed-in user" in response.llm_response
    assert "Nope" not in json.dumps(response.llm_response)


def test_codx_api_returns_tool_errors(project, monkeypatch):
    from codx.junior.mcp_server import client as mcp_client
    from codx.junior.tools import codx_api_tool

    def denied(token, name, arguments, **kwargs):
        return {
            "content": [{"type": "text", "text": "You do not have access"}],
            "isError": True,
        }

    monkeypatch.setattr(mcp_client, "call_tool_result", denied)

    user = CodxUser(username="alice", role="admin")
    session = SimpleNamespace(settings=project, user=user)
    response = run(
        codx_api_tool.codx_api(
            action="list_boards",
            user=user,
            session=session,
        )
    )

    assert "You do not have access" in response.user_response
    assert response.user_response.startswith("❌")


# Made with ❤️ by codx-junior
