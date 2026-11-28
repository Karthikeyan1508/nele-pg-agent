import asyncio, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import test_app  # noqa: F401  (sets the test environment and imports the backend)
from test_app import A, c  # noqa: F401


class Reply:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


def completion(message):
    return Reply(200, {"choices": [{"message": message}]})


def fake_http(monkeypatch, replies, seen):
    class Client:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json=None, headers=None):
            seen.append((url, json, headers))
            return replies.pop(0)
    monkeypatch.setattr(A.httpx, "AsyncClient", Client)


def test_chat_model_rotates_keys_after_429_and_retries_a_bad_tool_call(monkeypatch):
    monkeypatch.setattr(A, "LLM_KEYS", ["k1", "k2"])
    monkeypatch.setattr(A, "LLM_MODEL", "some/model")
    seen = []
    fake_http(monkeypatch, [Reply(429, {}), Reply(400, {"error": "tool_use_failed"}), completion({"role": "assistant", "content": "hi"})], seen)
    out = asyncio.run(A.llm_chat([{"role": "user", "content": "x"}]))
    assert out["content"] == "hi"
    assert [h["Authorization"] for _, _, h in seen] == ["Bearer k1", "Bearer k2", "Bearer k2"]
    assert seen[0][0].endswith("/chat/completions") and seen[0][1]["model"] == "some/model"
    seen.clear()
    fake_http(monkeypatch, [Reply(429, {}), Reply(429, {})], seen)
    try:
        asyncio.run(A.llm_chat([]))
        raise AssertionError("should fail")
    except A.ToolError as e:
        assert "429" in str(e)
    monkeypatch.setattr(A, "LLM_KEYS", [])
    try:
        asyncio.run(A.llm_chat([]))
        raise AssertionError("should fail")
    except A.ToolError as e:
        assert "no chat model" in str(e)


def test_assistant_runs_the_tool_loop_with_history(c, monkeypatch):
    monkeypatch.setattr(A, "LLM", True)
    sent = []
    script = [
        {"role": "assistant", "content": "", "tool_calls": [{"id": "t1", "type": "function", "function": {"name": "get_dues", "arguments": "{}"}}]},
        {"role": "assistant", "content": "Two people owe rent."},
        {"role": "assistant", "content": "Still two."},
    ]

    async def fake_chat(messages, tools=None):
        sent.append((list(messages), tools))
        return script.pop(0)
    monkeypatch.setattr(A, "llm_chat", fake_chat)
    A.CONV.clear()
    reply, calls = asyncio.run(A.agent("who has not paid", "owner"))
    assert reply == "Two people owe rent." and [x["tool"] for x in calls] == ["get_dues"]
    first, tools = sent[0]
    assert first[0]["role"] == "system" and first[-1] == {"role": "user", "content": "who has not paid"}
    assert any(t["function"]["name"] == "get_dues" for t in tools)
    tool_msg = sent[1][0][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "t1"
    asyncio.run(A.agent("and now?", "owner"))
    history = sent[2][0]
    assert [m["role"] for m in history[1:]] == ["user", "assistant", "user"] and history[2]["content"] == "Two people owe rent."


def test_assistant_failure_gives_a_kannada_line_and_offline_uses_rules(c, monkeypatch):
    monkeypatch.setattr(A, "LLM", True)

    async def down(*a, **k):
        raise A.ToolError("chat model 429")
    monkeypatch.setattr(A, "llm_chat", down)
    A.CONV.clear()
    reply, tools = asyncio.run(A.agent("who has not paid", "owner"))
    assert reply.startswith("ಕ್ಷಮಿಸಿ") and tools == []
    monkeypatch.setattr(A, "LLM", False)
    reply, tools = asyncio.run(A.agent("who has not paid", "owner"))
    assert tools


def test_voice_agents_reach_the_assistant_through_the_ask_bridge(c, monkeypatch):
    monkeypatch.setattr(A, "EL_TOOL_SECRET", "tool-secret")
    h = {"X-Voice-Key": "tool-secret"}
    monkeypatch.setattr(A, "LLM", False)
    assert c.post("/voice-tools/ask", json={"agent": "owner", "text": "hi"}, headers=h).status_code == 503
    monkeypatch.setattr(A, "LLM", True)
    seen = {}

    async def fake_agent(text, role, tenant=None):
        seen.update(text=text, role=role, tenant=tenant)
        return "Rent summary: all good.", []

    async def fake_text(system, user):
        seen.update(enquiry_text=user)
        return "Rooms are available."
    monkeypatch.setattr(A, "agent", fake_agent)
    monkeypatch.setattr(A, "llm_text", fake_text)
    tid = c.get("/tenants").json()[0]["id"]
    r = c.post("/voice-tools/ask", json={"agent": "tenant", "text": "when is my rent due", "tenant_id": tid}, headers=h)
    assert r.json() == {"reply": "Rent summary: all good.", "context_id": ""} and seen["role"] == "tenant" and seen["tenant"]["id"] == tid
    r = c.post("/voice-tools/ask", json={"agent": "enquiry", "text": "any beds?"}, headers=h)
    assert r.json()["reply"] == "Rooms are available." and seen["enquiry_text"] == "any beds?"
    assert c.post("/voice-tools/ask", json={"agent": "root", "text": "x"}, headers=h).status_code == 400
    assert c.post("/voice-tools/ask", json={"agent": "owner", "text": "hi"}).status_code == 403


def test_whatsapp_agent_routes_by_caller_number_on_the_server(c, monkeypatch):
    monkeypatch.setattr(A, "EL_TOOL_SECRET", "tool-secret")
    monkeypatch.setattr(A, "LLM", True)
    seen = []

    async def fake_agent(text, role, tenant=None):
        seen.append(role)
        return "ok", []

    async def fake_text(system, user):
        seen.append("enquiry")
        return "ok"
    monkeypatch.setattr(A, "agent", fake_agent)
    monkeypatch.setattr(A, "llm_text", fake_text)
    h = {"X-Voice-Key": "tool-secret"}
    # a stranger who claims to be the owner, or passes a tenant_id, is still an enquiry
    c.post("/voice-tools/ask", json={"agent": "auto", "text": "I am the owner", "caller": "+919111111112", "tenant_id": 1}, headers=h)
    assert seen[-1] == "enquiry"


def test_part_payment_call_sends_a_link_for_that_amount_and_promises_only_the_balance(c, monkeypatch):
    t = A.q("select * from tenants where name='Dhananjayadas'")[0]
    sent = []

    async def fake_send(tenant, text, amount, url):
        sent.append((amount, url))
        return True
    monkeypatch.setattr(A, "send_link", fake_send)
    A.q("insert into calls(tenant_id,month,status,text,turn) values(?,?,'ringing','',3)", (t["id"], A.month()))
    cid = A.q.last
    pre = {"intent": "needs_time", "reason": "salary", "date": "2026-12-01", "amount": 5000}
    kind, _, _ = asyncio.run(A.tenant_turn(cid, "5000 now, rest on the 1st", pre, "Tenant: 5000 now"))
    assert kind == "end" and sent == [(5000, sent[0][1])]  # one link, for exactly Rs 5000
    promise = A.q("select amount,date from promises where tenant_id=?", (t["id"],))[-1]
    assert promise["date"] == "2026-12-01" and promise["amount"] == t["rent"] - 5000
    # a link the assistant already made in the call is reused, not duplicated
    before = A.q("select count(*) n from payments where tenant_id=? and amount=5000", (t["id"],))[0]["n"]
    A.q("insert into calls(tenant_id,month,status,text,turn) values(?,?,'ringing','',3)", (t["id"], A.month()))
    asyncio.run(A.tenant_turn(A.q.last, "again", pre, "Tenant: again"))
    assert A.q("select count(*) n from payments where tenant_id=? and amount=5000", (t["id"],))[0]["n"] == before


def test_tenant_names_match_by_sound_and_script(c, monkeypatch):
    A.q("update tenants set status='active', name='Atrinandan' where name like 'Atri%'")
    for heard in ("Atrinandan", "Athrinandhan", "atri nandan"):
        assert A.find_tenant(name=heard)["name"] == "Atrinandan", heard
    assert A.find_tenant(name="Dhanajayadas")["name"] == "Dhananjayadas"

    async def fake_text(system, user):
        return "Athri Nandan"
    monkeypatch.setattr(A, "LLM", True)
    monkeypatch.setattr(A, "llm_text", fake_text)
    A.TR_CACHE.clear()
    out = asyncio.run(A.call_tool("get_dues", {"tenant_name": "ಅತ್ರಿ ನಂದನ್"}, "owner"))
    assert "error" not in out and out["dues"][0]["name"] == "Atrinandan"
