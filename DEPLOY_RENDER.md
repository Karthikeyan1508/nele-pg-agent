# Deploying the backend on Render

The backend runs as a Render web service, **nele-pg**, at https://nele-pg.onrender.com, built from the private GitHub repo `Karthikeyan1508/nele-pg-agent` (branch `main`, auto-deploys on every push). Python 3.11, build `pip install -r requirements.txt`, start `uvicorn app:app --host 0.0.0.0 --port $PORT`.

Why: ngrok's free plan shows a warning page to every phone browser instead of the tenant form. Render has no such page and a permanent address.

## Free plan limits (chosen for the demo)

- It sleeps after about 15 minutes without traffic. The first request after that takes up to a minute, so the first phone call or webhook after a quiet period can time out.
- The disk is wiped on every restart or deploy. The database starts again from the seed data (demo tenants and employees), and uploaded Aadhaar and photo files are lost. For real use, switch the service to Starter and add a disk mounted at `/opt/render/project/src` (set `DB_PATH` and the uploads folder on it), or move to Postgres.

## Environment variables

Already set on the service (not secret): `PYTHON_VERSION`, `PUBLIC_URL`, `PROPERTY_ADDRESS`, the ElevenLabs agent and phone-number ids, `ELEVENLABS_PHONE_PROVIDER`, `WHATSAPP_PHONE_ID`, `NASIKO_URL`, `CLERK_PUBLISHABLE_KEY`, `CLERK_AUTHORIZED_PARTIES`.

**You paste these in the Render dashboard** (service, Environment). Copy the values from your local `.env`; never put them in the repo:

| Variable | Purpose |
|---|---|
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | payment links and AutoPay |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_WEBHOOK_SECRET`, `ELEVENLABS_TOOL_SECRET` | voice, calls, webhooks |
| `WHATSAPP_TOKEN`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` | WhatsApp |
| `NASIKO_USERNAME`, `NASIKO_PASSWORD` | Nasiko agents |
| `OWNER_PHONE`, `PAYOUT_PIN`, `DAILY_PAYOUT_LIMIT` | owner number and payout safety |
| `TWILIO_SID`, `TWILIO_TOKEN`, `TWILIO_FROM` | only if Twilio calls are used |

Optional: `PAYROLL_AUTO=1`, `PAYROLL_PAYOUT_LIMIT`, `DEPOSIT_PAYOUT_LIMIT`.

## Moving everything to the new address

The public pages and webhooks must point at Render, not ngrok:

1. ElevenLabs: the `get_pg_facts` tool URL, the call-start (initiation) webhook URL, and the workspace post-call webhook URL.
2. Meta (WhatsApp) app: the webhook callback URL `https://nele-pg.onrender.com/webhooks/whatsapp` and the verify token.
3. Razorpay: the webhook URL `https://nele-pg.onrender.com/webhooks/razorpay` (same secret).
4. Nasiko: the agents read `NELE_BACKEND_URL` when they are built and deployed, so rebuild and redeploy `nasiko_agents` with the new address (see `NASIKO_SETUP.md`).
5. The local dashboard: set `BACKEND_URL=https://nele-pg.onrender.com` in `dashboard/.env.local` and restart it. Owner routes on Render answer only to a valid Clerk login (owner or staff role), so the dashboard works against it after you sign in.

Until step 1 to 4 are done the live phone and WhatsApp flows keep using your local backend through ngrok. Do not run both backends against the same webhooks at once: the two databases are separate.

## Cutover status (28 Nov 2026)

Done: the ElevenLabs tools (`get_pg_facts`, `ask_nele`, `ask_nele_owner`, `ask_nele_tenant`, `ask_nele_enquiry`), the call-start webhook of the enquiry agent, and the workspace post-call webhook (new webhook `nele-post-call-render`, the old ngrok one is disabled; its signing secret is `ELEVENLABS_WEBHOOK_SECRET` on Render) all point at https://nele-pg.onrender.com. The Nasiko vault secret `NELE_BACKEND_URL` points there too and the agents were re-uploaded as version 1.0.6. The local `.env` has `PUBLIC_URL` set to the Render address.

Still to do by hand: the Meta (WhatsApp) webhook callback URL, the Razorpay webhook URL, and renewing `NASIKO_TOKEN` on Render every 7 days (`nasiko auth login`, then copy the token again).

Known issue: Nasiko's platform language model returned `429 Too Many Requests` on 28 Nov, from both Render and the Nasiko command line, so Nasiko-driven chat and translation fail until that limit clears or you add your own model key in Nasiko (Settings, Secrets, LLM router).
