"""Nele agent for Nasiko: an A2A (JSON-RPC) server that reasons with Nasiko's LLM router and acts through the Nele backend's tools.

One file, two roles (NELE_ROLE = owner | tenant; the tenant agent also serves enquiries when the caller sends metadata role=enquiry); build.py copies it into each agent package.
The system prompt and tool schemas come from the backend (GET /voice-tools/schemas), so they live in one place."""
import json, os, re, time, uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ROLE = os.getenv("NELE_ROLE", "owner")
BACKEND = os.getenv("NELE_BACKEND_URL", "").rstrip("/")  # public URL of the Nele backend
KEY = os.getenv("NELE_TOOL_SECRET", "")  # same value as ELEVENLABS_TOOL_SECRET on the backend
# Your own OpenAI-compatible model (secrets NELE_LLM_URL and NELE_LLM_KEY in the Nasiko vault) wins over Nasiko's shared router, which can return 429.
LLM_URL = (os.getenv("NELE_LLM_URL") or os.getenv("OPENAI_BASE_URL", "")).rstrip("/")  # otherwise injected by Nasiko: its OpenAI-compatible router
LLM_KEY = os.getenv("NELE_LLM_KEY") or os.getenv("OPENAI_API_KEY", "")  # otherwise injected by Nasiko: the agent token
GW_URL, GW_TOKEN = os.getenv("MCP_GATEWAY_URL", ""), os.getenv("MCP_GATEWAY_TOKEN", "")  # injected by Nasiko: the MCP gateway the owner agent calls tools through
MODEL = os.getenv("NELE_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
CARD = json.loads((Path(__file__).parent / "AgentCard.json").read_text(encoding="utf-8"))

app = FastAPI(title=f"nele-{ROLE}")
_schemas = {}  # (role, tenant_id) -> (expires, payload)


@app.get("/.well-known/agent-card.json")
def card():
    return CARD


def rpc_error(rid, code, message):
    return JSONResponse({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})


async def backend_schemas(role, tenant_id):
    k = (role, tenant_id)
    if k in _schemas and _schemas[k][0] > time.time():
        return _schemas[k][1]
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{BACKEND}/voice-tools/schemas", params={"role": role, **({"tenant_id": tenant_id} if tenant_id else {})},
                        headers={"X-Voice-Key": KEY})
    r.raise_for_status()
    _schemas[k] = (time.time() + 300, r.json())
    return r.json()


async def run_tool(role, name, args, tenant_id, turn):
    params = {"role": role, **({"tenant_id": tenant_id} if tenant_id else {})}
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{BACKEND}/voice-tools/{name}", params=params, json=args,
                         headers={"X-Voice-Key": KEY, "X-Nele-Turn": turn or ""})
    return r.json() if r.status_code < 500 else {"error": f"backend error {r.status_code}"}


async def gateway(method, params, traceparent):
    """One JSON-RPC call to Nasiko's MCP gateway. tools/call needs the inbound traceparent: that is how the gateway knows the request and the user."""
    body = {"jsonrpc": "2.0", "id": uuid.uuid4().hex, "method": method, **({"params": params} if params is not None else {})}
    headers = {"Authorization": f"Bearer {GW_TOKEN}", **({"traceparent": traceparent} if traceparent else {})}
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(GW_URL, json=body, headers=headers)
    r.raise_for_status()
    return r.json()


async def gateway_tools(wanted, traceparent):
    """The backend tools this agent may use through the gateway: the gateway's namespaced names, restricted to the tool names the backend defines for the role."""
    listed = (await gateway("tools/list", None, traceparent)).get("result", {}).get("tools", [])
    out, names = [], {}
    for t in listed:
        base = t["name"].rsplit("__", 1)[-1]
        if base in wanted:
            safe = re.sub(r"[^a-zA-Z0-9_-]", "_", t["name"])[:64]
            names[safe] = t["name"]
            out.append({"type": "function", "function": {"name": safe, "description": t.get("description", ""), "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}}})
    return out, names


def gateway_result(resp):
    if "error" in resp:
        code = resp["error"].get("code")
        why = {-32000: "this tool is blocked for the agent in Nasiko", -32001: "this tool needs a human approval in Nasiko first", -32002: "the tool's connection needs to be re-authorised in Nasiko"}.get(code, resp["error"].get("message"))
        return {"error": str(why)}
    res = resp.get("result") or {}
    text = " ".join(c.get("text", "") for c in res.get("content") or [] if isinstance(c, dict))
    try:
        return json.loads(text)
    except ValueError:
        return {"error": text} if res.get("isError") else {"text": text}


async def think(text, meta, traceparent, calls):
    tenant_id = meta.get("tenant_id")
    role = "enquiry" if ROLE == "tenant" and meta.get("role") == "enquiry" else ROLE  # the tenant agent also answers prospective tenants (Free plan: 2 cloud agents)
    spec = await backend_schemas(role, tenant_id)
    via_gateway = role == "owner"  # owner tools go through the Nasiko MCP gateway; tenant tools stay bound to one tenant id on the backend
    gw_names = {}
    if via_gateway:
        if not (GW_URL and GW_TOKEN):
            raise RuntimeError("MCP gateway is not available to this agent: redeploy it with the gateway enabled")
        tools, gw_names = await gateway_tools({t["function"]["name"] for t in spec["tools"]}, traceparent)
        spec = {**spec, "tools": tools}
    system = spec["prompt"].replace("ALWAYS reply in plain English only (it is translated afterwards)", "Reply in the language the user wrote in")
    msgs = [{"role": "system", "content": system}, {"role": "user", "content": text}]
    for _ in range(5):
        body = {"model": MODEL, "messages": msgs, "temperature": 0.2, **({"tools": spec["tools"]} if spec["tools"] else {})}
        keys = [k.strip() for k in LLM_KEY.split(",") if k.strip()] or [""]  # several keys may be given, comma separated: the next one is tried after a 429
        async with httpx.AsyncClient(timeout=90) as c:
            bad_calls = 0
            for i, key in enumerate(keys):
                headers = {"Authorization": f"Bearer {key}", **({"traceparent": traceparent} if traceparent else {})}  # the router needs the live flow
                while True:
                    r = await c.post(f"{LLM_URL}/chat/completions", json=body, headers=headers)
                    if r.status_code == 400 and bad_calls < 2:  # the model sometimes writes a malformed tool call (tool_use_failed): asking again usually works
                        bad_calls += 1
                        print("model returned 400, retrying:", r.text[:300])
                        continue
                    break
                if r.status_code != 429 or i == len(keys) - 1:
                    break
        r.raise_for_status()
        m = r.json()["choices"][0]["message"]
        if not m.get("tool_calls"):
            return (m.get("content") or "").strip() or "Done."
        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": m["tool_calls"]})
        for tc in m["tool_calls"]:
            args = json.loads(tc["function"].get("arguments") or "{}")
            fname = tc["function"]["name"]
            if via_gateway:
                res = gateway_result(await gateway("tools/call", {"name": gw_names.get(fname, fname), "arguments": args}, traceparent))
            else:
                res = await run_tool(role, fname, args, tenant_id, meta.get("turn_id"))
            calls.append({"tool": fname.rsplit("__", 1)[-1], "args": args, "result": res})
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(res, ensure_ascii=False, default=str)})
    return "Done."


@app.post("/jsonrpc")
async def jsonrpc(request: Request):
    body = await request.json()
    rid = body.get("id")
    if body.get("method") not in ("message/send", "SendMessage"):  # A2A 0.3 and 1.0 names
        return rpc_error(rid, -32601, f"unsupported method {body.get('method')}: only message/send and SendMessage")
    v1 = request.headers.get("a2a-version", "").startswith("1")  # 1.0: parts without "kind", TASK_STATE_* enums
    params = body.get("params") or {}
    msg = params.get("message") or {}
    text = " ".join(p.get("text", "") for p in msg.get("parts") or [] if p.get("kind", "text") == "text" and p.get("text")).strip()
    if not text:
        return rpc_error(rid, -32602, "empty message")
    try:
        reply = await think(text, params.get("metadata") or {}, request.headers.get("traceparent"), calls := [])
    except Exception as e:  # the backend reports Nasiko as unavailable: there is no silent fallback
        return rpc_error(rid, -32000, f"{type(e).__name__}: {str(e)[:200]}")
    ctx = msg.get("contextId") or f"ses_{uuid.uuid4().hex[:16]}"
    part = {"text": reply} if v1 else {"kind": "text", "text": reply}
    return {"jsonrpc": "2.0", "id": rid, "result": {"task": {
        "id": uuid.uuid4().hex, "contextId": ctx, "status": {"state": "TASK_STATE_COMPLETED" if v1 else "completed"},
        "artifacts": [{"artifactId": uuid.uuid4().hex, "name": "reply", "parts": [part] + (
            [{"data": {"tool_calls": calls}} if v1 else {"kind": "data", "data": {"tool_calls": calls}}] if calls else [])}]}}}


@app.get("/health")
def health():
    return {"ok": True, "role": ROLE}
