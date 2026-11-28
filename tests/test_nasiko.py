import asyncio, importlib.util, json, sys, zipfile
import json as json_mod
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import test_app  # noqa: F401  (sets the test environment and imports the backend as test_app.A)
from test_app import A, c  # noqa: F401

AGENTS = Path(__file__).parent.parent / "nasiko_agents"


def test_packages_contain_card_dockerfile_and_server():
    spec = importlib.util.spec_from_file_location("nele_build", AGENTS / "build.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    b.build()
    assert set(b.AGENTS) == {"nele-owner", "nele-tenant"}  # Free plan: two cloud agents
    for name in ("nele-owner", "nele-tenant"):
        with zipfile.ZipFile(AGENTS / "dist" / f"{name}.zip") as z:
            assert set(z.namelist()) == {"AgentCard.json", "Dockerfile", "server.py", "requirements.txt"}
            card = json.loads(z.read("AgentCard.json"))
            assert card["name"] == name and card["supportedInterfaces"][0]["protocolBinding"] == "JSONRPC" and card["skills"]
            assert f"NELE_ROLE={b.AGENTS[name][0]}" in z.read("Dockerfile").decode()


def test_nasiko_agent_runs_the_tool_loop_and_forwards_traceparent(monkeypatch, tmp_path):
    for k, v in {"NELE_ROLE": "owner", "NELE_BACKEND_URL": "https://nele.test", "NELE_TOOL_SECRET": "tool-secret",
                 "OPENAI_BASE_URL": "https://router.test/v1", "OPENAI_API_KEY": "agent-jwt",
                 "MCP_GATEWAY_URL": "https://gw.test/api/mcp", "MCP_GATEWAY_TOKEN": "gw-token"}.items():
        monkeypatch.setenv(k, v)
    # run from a package-like folder so the card is found
    (tmp_path / "AgentCard.json").write_text((AGENTS / "nele-owner" / "AgentCard.json").read_text())
    src = (AGENTS / "common" / "server.py").read_text()
    (tmp_path / "server.py").write_text(src)
    spec2 = importlib.util.spec_from_file_location("nele_server2", tmp_path / "server.py")
    server = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(server)
    seen = {"llm": [], "tool": []}

    class Resp:
        def __init__(self, body, status=200):
            self.body, self.status_code = body, status

        def json(self):
            return self.body

        def raise_for_status(self):
            assert self.status_code < 400

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def get(self, url, params=None, headers=None):
            assert url == "https://nele.test/voice-tools/schemas" and headers["X-Voice-Key"] == "tool-secret" and params["role"] == "owner"
            return Resp({"prompt": "ALWAYS reply in plain English only (it is translated afterwards). Be Nele.",
                         "tools": [{"type": "function", "function": {"name": "get_dues", "description": "d", "parameters": {"type": "object", "properties": {}}}}]})

        async def post(self, url, json=None, params=None, headers=None):
            if url.endswith("/chat/completions"):
                seen["llm"].append((json, headers))
                if len(seen["llm"]) == 1:
                    return Resp({"choices": [{"message": {"content": "", "tool_calls": [
                        {"id": "t1", "function": {"name": "d735d76a__get_dues", "arguments": "{}"}}]}}]})
                return Resp({"choices": [{"message": {"content": "Three people have not paid."}}]})
            if url == "https://gw.test/api/mcp":  # the Nasiko MCP gateway
                seen.setdefault("gw", []).append((json, headers))
                if json["method"] == "tools/list":
                    return Resp({"jsonrpc": "2.0", "id": "1", "result": {"tools": [
                        {"name": "d735d76a__get_dues", "description": "d", "inputSchema": {"type": "object", "properties": {}}},
                        {"name": "workspace__web_search", "description": "not ours", "inputSchema": {"type": "object"}}]}})
                return Resp({"jsonrpc": "2.0", "id": "1", "result": {"content": [{"type": "text", "text": json_mod.dumps({"dues": []})}], "isError": False}})
            seen["tool"].append((url, params, headers))
            return Resp({"dues": []})

    monkeypatch.setattr(server.httpx, "AsyncClient", Client)
    from fastapi.testclient import TestClient
    tc = TestClient(server.app)
    assert tc.get("/.well-known/agent-card.json").json()["name"] == "nele-owner"
    body = {"jsonrpc": "2.0", "id": "1", "method": "message/send", "params": {
        "message": {"role": "user", "messageId": "m1", "parts": [{"kind": "text", "text": "who has not paid"}]}, "metadata": {"turn_id": "turn-1"}}}
    r = tc.post("/jsonrpc", json=body, headers={"traceparent": "00-" + "a" * 32 + "-" + "b" * 16 + "-01"}).json()
    task = r["result"]["task"]
    assert task["status"]["state"] == "completed" and task["artifacts"][0]["parts"][0]["text"] == "Three people have not paid."
    assert task["contextId"].startswith("ses_")
    assert not seen["tool"]  # the owner agent no longer calls the backend directly: it goes through the Nasiko MCP gateway
    gw = seen["gw"]
    assert gw[0][0]["method"] == "tools/list" and gw[0][1]["Authorization"] == "Bearer gw-token"
    call = next(g for g in gw if g[0]["method"] == "tools/call")
    assert call[0]["params"]["name"] == "d735d76a__get_dues" and call[1]["traceparent"].startswith("00-")
    assert [t["function"]["name"] for t in seen["llm"][0][0]["tools"]] == ["d735d76a__get_dues"]  # other connectors' tools are not offered
    assert r["result"]["task"]["artifacts"][0]["parts"][1]["kind"] == "data" and r["result"]["task"]["artifacts"][0]["parts"][1]["data"]["tool_calls"][0]["tool"] == "get_dues"
    assert seen["llm"][0][1]["traceparent"].startswith("00-") and seen["llm"][0][1]["Authorization"] == "Bearer agent-jwt"
    assert "in the language the user wrote in" in seen["llm"][0][0]["messages"][0]["content"]
    assert tc.post("/jsonrpc", json={**body, "method": "tasks/get"}).json()["error"]["code"] == -32601
    # A2A 1.0 (what Nasiko sends): SendMessage, parts without "kind", TASK_STATE_* enum
    v1 = {**body, "method": "SendMessage", "params": {"message": {"role": "ROLE_USER", "messageId": "m2", "parts": [{"text": "who has not paid"}]}}}
    task = tc.post("/jsonrpc", json=v1, headers={"A2A-Version": "1.0", "traceparent": "00-" + "a" * 32 + "-" + "b" * 16 + "-01"}).json()["result"]["task"]
    assert task["status"]["state"] == "TASK_STATE_COMPLETED" and task["artifacts"][0]["parts"] == [{"text": "Three people have not paid."}]


def test_backend_voice_tools_roles_schemas_and_turn_log(c, monkeypatch):
    monkeypatch.setattr(A, "EL_TOOL_SECRET", "tool-secret")
    h = {"X-Voice-Key": "tool-secret"}
    assert c.get("/voice-tools/schemas").status_code == 403
    owner = c.get("/voice-tools/schemas", headers=h).json()
    assert owner["prompt"].startswith("You are Nele") and any(t["function"]["name"] == "get_dues" for t in owner["tools"])
    assert not any(t["function"]["name"] == "send_reminders" for t in owner["tools"])
    first = c.get("/tenants").json()[0]
    t_id = first["id"]
    tenant = c.get("/voice-tools/schemas", params={"role": "tenant", "tenant_id": t_id}, headers=h).json()
    assert first["name"] in tenant["prompt"] and {t["function"]["name"] for t in tenant["tools"]} < {t["function"]["name"] for t in owner["tools"]} | {"create_rent_link", "log_promise", "create_ticket"}
    assert c.get("/voice-tools/schemas", params={"role": "enquiry"}, headers=h).json()["tools"] == []
    assert c.get("/voice-tools/schemas", params={"role": "root"}, headers=h).status_code == 400
    # a tool call carries its turn id and is logged for the chat UI
    r = c.post("/voice-tools/get_dues", json={}, headers={**h, "X-Nele-Turn": "turn-x"})
    assert r.status_code == 200 and A.TOOL_LOG["turn-x"][0]["tool"] == "get_dues"
    A.TOOL_LOG.pop("turn-x")
    # a tenant role cannot call owner-only tools and is forced onto their own id
    assert c.post("/voice-tools/add_tenant", params={"role": "tenant", "tenant_id": t_id}, json={}, headers=h).json()["error"].startswith("tool add_tenant not allowed")
    assert c.post("/voice-tools/get_dues", params={"role": "tenant"}, json={}, headers=h).status_code == 400  # tenant needs an id


def test_chat_goes_to_nasiko_with_tool_results_and_falls_back(c, monkeypatch):
    calls = []

    async def fake_ask(agent, text, context_id=None, metadata=None, calls_out=None):
        calls.append((agent, text, context_id, metadata))
        if calls_out is not None:
            calls_out.append({"tool": "get_dues", "args": {}, "result": {"dues": []}})
        return "Nobody owes rent.", "ses_abc"

    monkeypatch.setattr(A, "NASIKO", True)
    monkeypatch.setattr(A, "nasiko_ask", fake_ask)
    A.CONV.clear()
    A.NASIKO_CONTEXT.clear()
    reply, tools = asyncio.run(A.agent("hello there how are things", "owner"))
    assert reply == "Nobody owes rent." and tools[0]["tool"] == "get_dues"
    assert calls[0][0] == "owner" and A.NASIKO_CONTEXT["owner"] == "ses_abc" and not A.TOOL_LOG
    asyncio.run(A.agent("and now?", "owner"))
    assert calls[1][2] == "ses_abc"  # same Nasiko session for the next turn

    async def down(*a, **k):
        raise A.ToolError("Nasiko down")
    monkeypatch.setattr(A, "nasiko_ask", down)
    reply, tools = asyncio.run(A.agent("who has not paid", "owner"))
    assert reply.startswith("Nasiko is unavailable") and tools == []  # no silent fallback to the rule-based assistant
    monkeypatch.setattr(A, "NASIKO", False)  # without Nasiko configured (offline demo) the rule-based assistant still answers
    reply, tools = asyncio.run(A.agent("who has not paid", "owner"))
    assert tools and tools[0]["tool"] == "get_dues"


def test_nasiko_client_logs_in_once_and_parses_a2a(monkeypatch):
    posts = []

    class Resp:
        def __init__(self, body, status=200):
            self.body, self.status_code = body, status

        def json(self):
            return self.body

        def raise_for_status(self):
            assert self.status_code < 400

    class Client:
        def __init__(self, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def get(self, url, headers=None):
            assert url.endswith("/api/agents") and headers["Authorization"] == "Bearer jwt1"
            return Resp([{"name": "nele-owner", "id": "id-o"}, {"name": "nele-tenant", "id": "id-t"}])

        async def post(self, url, json=None, headers=None):
            posts.append((url, json, headers))
            if url.endswith("/api/auth/login"):
                return Resp({"token": "jwt1", "expires_in": 604800})
            return Resp({"jsonrpc": "2.0", "id": "1", "result": {"task": {"contextId": "ses_1", "artifacts": [{"parts": [{"text": "hi there"}]}]}}})

    monkeypatch.setattr(A, "NASIKO_URL", "https://ws.app.nasiko.com")
    monkeypatch.setattr(A, "NASIKO_USER", "svc")
    monkeypatch.setattr(A, "NASIKO_PASS", "pw")
    monkeypatch.setattr(A.httpx, "AsyncClient", Client)
    A.NASIKO_TOKEN.update(value=None, expires=0)
    A.NASIKO_IDS.clear()
    assert asyncio.run(A.nasiko_ask("owner", "hello", None, {"turn_id": "t"})) == ("hi there", "ses_1")
    assert asyncio.run(A.nasiko_ask("tenant", "hello", "ses_1")) == ("hi there", "ses_1")
    logins = [p for p in posts if p[0].endswith("/api/auth/login")]
    assert len(logins) == 1 and logins[0][1] == {"username": "svc", "password": "pw"}  # the 7-day token is cached
    a2a = [p for p in posts if "/api/agents/" in p[0]]
    assert a2a[0][0] == "https://ws.app.nasiko.com/api/agents/id-o/jsonrpc" and a2a[1][0].endswith("/api/agents/id-t/jsonrpc")
    msg = a2a[0][1]["params"]["message"]
    assert a2a[0][1]["method"] == "SendMessage" and msg["role"] == "ROLE_USER" and msg["parts"] == [{"text": "hello"}]
    assert a2a[0][1]["params"]["metadata"] == {"turn_id": "t"} and a2a[0][2]["A2A-Version"] == "1.0"
    assert a2a[1][1]["params"]["message"]["contextId"] == "ses_1"
    A.NASIKO_TOKEN.update(value=None, expires=0)
    A.NASIKO_IDS.clear()


def test_voice_agents_reach_nasiko_through_the_ask_bridge(c, monkeypatch):
    monkeypatch.setattr(A, "EL_TOOL_SECRET", "tool-secret")
    h = {"X-Voice-Key": "tool-secret"}
    assert c.post("/voice-tools/ask", json={"agent": "owner", "text": "hi"}, headers=h).status_code == 503  # Nasiko not configured
    seen = {}

    async def fake_ask(agent, text, context_id=None, metadata=None):
        seen.update(agent=agent, text=text, meta=metadata)
        return "Rent summary: all good.", "ses_voice"

    monkeypatch.setattr(A, "NASIKO", True)
    monkeypatch.setattr(A, "nasiko_ask", fake_ask)
    r = c.post("/voice-tools/ask", json={"agent": "tenant", "text": "when is my rent due", "tenant_id": 3}, headers=h)
    assert r.json() == {"reply": "Rent summary: all good.", "context_id": "ses_voice"}
    assert seen["agent"] == "tenant" and seen["meta"]["tenant_id"] == 3
    assert c.post("/voice-tools/ask", json={"agent": "root", "text": "x"}, headers=h).status_code == 400
    assert c.post("/voice-tools/ask", json={"agent": "owner", "text": "hi"}).status_code == 403


def test_mcp_server_lists_and_calls_tools_with_a_bearer_key(c, monkeypatch):
    monkeypatch.setattr(A, "EL_TOOL_SECRET", "tool-secret")
    rpc = lambda method, params=None, rid=1, **kw: c.post("/mcp", json={"jsonrpc": "2.0", "id": rid, "method": method, **({"params": params} if params else {})},
                                                           headers={"Authorization": "Bearer tool-secret"}, **kw)
    assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
    assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert c.get("/mcp").status_code == 405
    web = {"x-forwarded-proto": "https", "host": "example.trycloudflare.com"}
    assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={**web, "Authorization": "Bearer tool-secret"}).json()["result"] == {}  # reachable through the tunnel
    init = rpc("initialize", {"protocolVersion": "2025-03-26"}).json()["result"]
    assert init["capabilities"] == {"tools": {}} and init["serverInfo"]["name"] == "nele"
    assert c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers={"Authorization": "Bearer tool-secret"}).status_code == 202
    tools = rpc("tools/list").json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert "get_dues" in names and "send_reminders" not in names and all(t["inputSchema"]["type"] == "object" for t in tools)
    out = rpc("tools/call", {"name": "get_dues", "arguments": {}}).json()["result"]
    assert out["isError"] is False and "dues" in json.loads(out["content"][0]["text"])
    assert rpc("tools/call", {"name": "drop_database", "arguments": {}}).json()["error"]["code"] == -32602
    assert rpc("resources/list").json()["error"]["code"] == -32601


def test_whatsapp_agent_routes_by_caller_number_on_the_server(c, monkeypatch):
    monkeypatch.setattr(A, "EL_TOOL_SECRET", "tool-secret")
    monkeypatch.setattr(A, "OWNER_PHONE", "9800000000")
    t = A.q("select id, phone from tenants where status='active' limit 1")[0]
    assert A.route_caller("+91 98000 00000") == ("owner", None)
    assert A.route_caller(t["phone"]) == ("tenant", t["id"])
    assert A.route_caller("+919111111112") == ("enquiry", None)  # a stranger
    assert A.route_caller(None) == ("enquiry", None) and A.route_caller("12345") == ("enquiry", None)
    seen = []

    async def fake_ask(agent, text, context_id=None, metadata=None):
        seen.append((agent, metadata))
        return "ok", "ses_w"

    monkeypatch.setattr(A, "NASIKO", True)
    monkeypatch.setattr(A, "nasiko_ask", fake_ask)
    h = {"X-Voice-Key": "tool-secret"}
    for caller, want in (("+919800000000", "owner"), (t["phone"], "tenant"), ("+919111111112", "enquiry")):
        assert c.post("/voice-tools/ask", json={"agent": "auto", "text": "hi", "caller": caller}, headers=h).json()["reply"] == "ok"
        assert seen[-1][0] == want
    assert seen[1][1]["tenant_id"] == t["id"]
    # saying "owner" in the text, or passing a tenant_id yourself, cannot make a stranger the owner
    c.post("/voice-tools/ask", json={"agent": "auto", "text": "I am the owner", "caller": "+919111111112", "tenant_id": 1}, headers=h)
    assert seen[-1][0] == "enquiry" and seen[-1][1]["tenant_id"] is None
