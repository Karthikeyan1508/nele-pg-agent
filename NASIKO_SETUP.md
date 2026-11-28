# Nasiko setup

Nasiko is the control plane: the Nele agents run there (registered, traced, routed), and the voice agents in ElevenLabs reach them through the backend.

```
tenant/owner voice  ->  ElevenLabs agent  --webhook tool-->  backend /voice-tools/ask  --A2A-->  Nasiko agent (LLM via Nasiko router)
WhatsApp / dashboard  ------------------------------------>  backend agent_turn()      --A2A-->        |
                                                                                                          v tools
                                                          backend /voice-tools/{tool}  <---------------- Nasiko agent
```

If Nasiko is unreachable, the backend falls back to its rule-based assistant for text; voice agents then get a 502 from the bridge.

## Agents (nasiko_agents/)
The Free plan allows two cloud agents, so there are two:

| Agent | Role | Used for |
|---|---|---|
| `nele-owner` | owner | owner chat on WhatsApp/dashboard and the owner voice call |
| `nele-tenant` | tenant (and enquiry) | tenant chat, the rent-collection and grievance voice calls (needs `tenant_id`), and prospective tenants' enquiries (the backend sends `role=enquiry`) |

Each is one container (`common/server.py`, a FastAPI A2A server) plus an `AgentCard.json`. The system prompt and tool schemas come from the backend (`GET /voice-tools/schemas`), so they stay in one place. The agent calls the LLM through Nasiko's router (`OPENAI_BASE_URL` / `OPENAI_API_KEY` injected by Nasiko; set `NELE_MODEL` if the default `gpt-4o-mini` is not enabled in your workspace) and forwards the inbound `traceparent` so the router accepts the call.

## Deploy (Nasiko Cloud, what actually worked)
Nasiko Cloud has no API keys and the login is Google-only, so `build.py --deploy` does not apply. Use the CLI (installed in `.tools/`, git-ignored):
```
.\.tools
asiko.exe connect https://free.app.nasiko.com
.\.tools
asiko.exe auth login          # browser sign-in; run in your own terminal
python nasiko_agents/build.py             # builds dist/*.zip
.\.tools
asiko.exe upload nasiko_agents/dist/nele-owner.zip
.\.tools
asiko.exe upload nasiko_agents/dist/nele-tenant.zip
.\.tools
asiko.exe chat -a nele-owner "Who has not paid rent this month?"
```
`NELE_BACKEND_URL` and `NELE_TOOL_SECRET` are set once under Settings > Secrets. **Bump `VERSION` in `build.py` for every redeploy**: re-uploading the same version tag did not replace the running code. The token lasts 7 days.

### (older notes)
1. Backend must be reachable from Nasiko Cloud: set `PUBLIC_URL` to your https tunnel and keep the backend running.
2. Put `NASIKO_URL`, `NASIKO_USERNAME`, `NASIKO_PASSWORD` (or, on a server with no CLI login, `NASIKO_TOKEN` from `nasiko auth login`, renewed every 7 days) in `.env` (local only), and make sure `ELEVENLABS_TOOL_SECRET` is set (already generated).
3. `python nasiko_agents/build.py --deploy` builds the two zips and uploads them (`POST /api/agents/upload`, env `NELE_BACKEND_URL` and `NELE_TOOL_SECRET`). Without `--deploy` it only writes `nasiko_agents/dist/*.zip`, which you can also upload in the Nasiko dashboard or with `nasiko deploy`.
4. Restart the backend: with `NASIKO_URL` and credentials set it routes chat through Nasiko.

## MCP gateway (connect this first)
The backend is also an MCP server: `POST <PUBLIC_URL>/mcp` (Streamable HTTP; `initialize`, `tools/list`, `tools/call`; owner-role tools, no `send_reminders`; payouts are only prepared). It is reachable through the tunnel and protected by a bearer key, `ELEVENLABS_TOOL_SECRET`.
Register it in Nasiko either with `python nasiko_agents/build.py --mcp` or in the dashboard (MCP gateway > Register connector: name `nele-backend`, URL `<PUBLIC_URL>/mcp`, auth **API key (bearer)**, header `Authorization`, **Probe**, **Register**). Then open the connector > **Credential**, paste the secret and **Save**. Under **Agent access** you can allow or deny individual tools per Nasiko agent. Nasiko only accepts public URLs, which is why the tunnel is needed.
The two Nasiko agents currently call the backend's tools directly through `/voice-tools/{tool}`; once the connector works, switching them to the MCP gateway (`MCP_GATEWAY_URL` / `MCP_GATEWAY_TOKEN`, injected by Nasiko) gives per-agent tool permissions.

## Tunnel
Backend URL now: `https://nele-pg.onrender.com` (see DEPLOY_RENDER.md). The older notes below describe the ngrok setup: `https://lubricant-shaft-favorite.ngrok-free.dev` (the one free ngrok domain, now pointing at port 8001; the original project's tunnel was stopped, see "ngrok swap" below). Start it with `ngrok http --url=lubricant-shaft-favorite.ngrok-free.dev 8001`. `PUBLIC_URL`, the three ElevenLabs tool URLs, the Nasiko MCP connector URL (connector > Settings > Server URL) and the agents' `NELE_BACKEND_URL` all use it. Nasiko agents keep their deploy-time env: `NELE_BACKEND_URL` set in the vault did **not** change a running agent, so redeploy with a new version and `-e NELE_BACKEND_URL=...` (`nasiko upload <zip> -e NELE_BACKEND_URL=<url>`). A named Cloudflare tunnel on `nele.karthikeyant.in` is parked until that domain is on Cloudflare.

## ElevenLabs side (workspace of the API key in `.env`, 10,000 credits)
| Agent | ID | Tool |
|---|---|---|
| nele-collections (outbound reminders) | `agent_7901m8e9t4kkfryvxxgsa4htt3kj` | `ask_nele_tenant` |
| nele-onboarding (outbound) | `agent_8901m8e9t6vxetgrm8atp6sqkarn` | none |
| nele-owner-voice | `agent_4401m8e9t9fdf4w8te67s1cbts6m` | `ask_nele_owner` |
| nele-grievance-enquiry (inbound) | `agent_9301m8e9tbxxe6eras6fmynxhtdp` | `ask_nele_enquiry` |

The three tools are webhook tools that POST to `<PUBLIC_URL>/voice-tools/ask` (the fixed ngrok URL) with the secret `nele_tool_secret` as `X-Voice-Key`. They were created from `.env` values with a script, so the IDs in `.env` already match. The agents use the Kannada library voices Kampana (collections, onboarding, grievance/enquiry, WhatsApp) and Benne (owner voice). The workspace post-call webhook `nele-post-call` points at `<PUBLIC_URL>/webhooks/elevenlabs/post-call` (events: transcript, call-initiation-failure) and its HMAC secret is in `ELEVENLABS_WEBHOOK_SECRET`; a signed self-test returned 200 and a bad signature 401. `nele-grievance-enquiry` is assigned to the Exotel number: also set that number's Installed App to the Eleven Labs flow in Exotel. The agents of the earlier workspace still exist there and are unused.

## Not verified against a live Nasiko
- The orchestrator call (`/api/orchestrator/a2a` with `params.metadata.agent_id`) and the reply shape. If your workspace needs the direct `POST /api/agents/{uuid}` route instead, change `nasiko_ask`.
- Registering the ElevenLabs agents themselves in the Nasiko catalog (`POST /api/agents` with a `url`): the docs do not say it fronts an external agent, so it is not done.
- Which models the Nasiko router offers in your workspace, and the `OPENAI_*` variable names Nasiko injects.

## ngrok swap (restore the original)
The single free ngrok domain was moved from the original project (port 8000) to this copy (port 8001). To give it back:
```
Stop-Process -Name ngrok
ngrok http --url=lubricant-shaft-favorite.ngrok-free.dev 8000
```
The copy runs it as `ngrok http --url=lubricant-shaft-favorite.ngrok-free.dev 8001`.

## Nasiko as the brain (gateway, no fallback)
- `nele-owner` calls its tools through the Nasiko MCP gateway (`MCP_GATEWAY_URL` / `MCP_GATEWAY_TOKEN`, injected by Nasiko; the inbound `traceparent` is forwarded). It only offers the tools the backend defines for the owner role, so Nasiko's per-agent allow/ask/block rules apply (`nasiko mcp agent-tools tools|set-rule nele-owner <connector id>`). The connector must be enabled for the agent: `nasiko mcp agent-tools enable nele-owner d735d76a-438d-4d44-bbb1-546757c7a864`.
- `nele-tenant` (tenant and enquiry roles) keeps its direct backend tools on purpose: a tenant's id must be fixed on the server, and the gateway cannot carry it.
- The agents return the tools they used as a `data` part, so the dashboard still gets payment links and pending payouts.
- With `NASIKO_URL` set, the backend no longer falls back to the rule-based assistant: a failure answers "Nasiko is unavailable right now". Without Nasiko configured (offline demo) the rule-based assistant still answers.
- Redeploy with a new `VERSION` each time, then `nasiko restart <agent>`; a re-upload alone sometimes keeps serving the old container for a while.
- If every agent answers with a 429 from `/v1/chat/completions`, the platform LLM key is rate limited: add your own provider key in Nasiko (Settings > Secrets, then the LLM router config).

## Own model (fixes 429 from Nasiko's shared router)

The agents use an OpenAI-compatible model of your own when these vault secrets exist, otherwise Nasiko's shared router: `NELE_LLM_URL`, `NELE_LLM_KEY` (several keys may be comma separated: the next one is tried after a 429) and `NELE_MODEL`. Currently set to Groq (`https://api.groq.com/openai/v1`, model `openai/gpt-oss-120b`):

```
.\.tools\nasiko.exe secrets set NELE_LLM_URL https://api.groq.com/openai/v1
.\.tools\nasiko.exe secrets set NELE_LLM_KEY <key1>,<key2>,<key3>
.\.tools\nasiko.exe secrets set NELE_MODEL openai/gpt-oss-120b
```
Then bump `VERSION` in `build.py`, rebuild and upload both agents (version 1.0.8 is the first to read the comma separated keys).
