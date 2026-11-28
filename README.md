# Nele

Voice agent for PG owners: collect rent, chase late payers, pay vendors, settle deposits. ElevenLabs (Scribe, text-to-speech, Agents) + Razorpay (Payment Links, Subscriptions/UPI AutoPay, RazorpayX Payouts).

## Architecture
- **Owner <-> WhatsApp voice agent**: owner sends voice notes (Kannada/English); Scribe transcribes (no translation, so English works best), the rule-based assistant calls tools, ElevenLabs text-to-speech replies as a voice note + text. Doubts, analytics, vendor payouts, cash entries. Payout PIN is typed (`CONFIRM 1234`), never spoken.
- **Owner <-> realtime voice agent**: the dashboard's **Call my agent** action asks a dedicated ElevenLabs agent to call the owner. The live agent uses protected HTTP tools, while payout confirmation and PIN entry remain in the dashboard.
- **Move-out refunds**: the owner asks to offboard a tenant, gives deposit deductions, then confirms the refund with the payout PIN; a RazorpayX payout (IMPS) pays the tenant's bank account.
- **Payout balance**: the dashboard shows the RazorpayX current-account balance (`GET /banking_balances`) and refuses a payout that the balance cannot cover.
- **UPI AutoPay**: tenants can opt in on the move-in form. After owner approval, the tenant gets a link to Razorpay's hosted Subscriptions page to approve a UPI mandate; Razorpay then debits the rent every month by itself and signed webhooks reconcile the rent ledger.
- **Tenants <-> phone calls**: reminders are outbound calls (Twilio) in the tenant's language. Keypad: 1 = link by SMS, 2 = half now + rest Friday, 3 = pay in 3 days. Outcome is reported to the owner on WhatsApp.
- **Employees** (`/employees` in the dashboard): staff list, daily attendance (check in/out or mark absent, half day, paid leave) and monthly salary. Salary = monthly pay minus a day's pay per absent day (half day counts 0.5; unmarked days and paid leave are paid). Payroll prepares one payout per employee for the previous month and each is released with the owner's PIN, like every other payout. It runs by itself on the 1st when `PAYROLL_AUTO=1` (and catches up if the server was down that day), and the **Run payroll now** button does the same on demand. Payouts are simulated until the Razorpay keys (RazorpayX) are set. Limit: `PAYROLL_PAYOUT_LIMIT` (default 500000 a day).
- **Dashboard** (`dashboard/`, Next.js + shadcn): overview, tenants, per-tenant detail, month-wise rent ledger, activity/audit log, WhatsApp chat simulator.

## Run
```
# backend (http://localhost:8000)
pip install -r requirements.txt
python -m uvicorn app:app --port 8000
# dashboard (http://localhost:3000, proxies /api to the backend)
cd dashboard && npm install && npm run dev
```
**Login (optional):** the dashboard and the backend's owner routes can require a Clerk sign-in. With no Clerk keys set, everything runs open as before. Setup, roles and key list: `CLERK_SETUP.md`.

Meta webhook: `PUBLIC_URL/webhooks/whatsapp`. Twilio uses `PUBLIC_URL/calls/*` (set by the app per call). Schedule `POST /cron/reminders` to call late tenants automatically.

## Run (old notes)
```
pip install -r requirements.txt
python -m uvicorn app:app --port 8000      # open http://localhost:8000
python -m pytest tests -q
```
No keys = **mock mode** (rule-based agent, built-in fake pay page, browser TTS). Copy `.env.example` to `.env` and fill keys for live ElevenLabs + Razorpay test mode. Run `ngrok http 8001`, set `PUBLIC_URL`, and point the Razorpay webhooks at `PUBLIC_URL/webhooks/razorpay`. Full steps and the key list: `RAZORPAY_SETUP.md`.

For business-initiated WhatsApp payment links outside the 24-hour customer-service window, approve a utility template with body variables `{{1}}` tenant name, `{{2}}` amount, and `{{3}}` payment URL, then set `WA_LINK_TEMPLATE` and `WA_TEMPLATE_LANG` in `.env`.

### Realtime owner agent

Create a separate ElevenLabs agent for the owner and put its ID in `ELEVENLABS_OWNER_AGENT_ID` (see `ELEVENLABS_SETUP.md`). Add only the required backend actions as ElevenLabs webhook tools: `POST {PUBLIC_URL}/voice-tools/{tool_name}` with JSON arguments and header `X-Voice-Key: {ELEVENLABS_TOOL_SECRET}`. Use the names and schemas in `TOOLS` in `app.py`; the usual set is `get_dues`, `tenant_info`, `monthly_summary`, `send_reminders`, `record_payment`, `start_onboarding`, `start_offboarding`, `finish_offboarding`, and `prepare_payout`. Never expose `/payouts/confirm` to the voice agent.

The agent should speak Kannada/English, identify itself as Nele for the configured property, use a tool for every factual or mutating answer, read back prepared payouts, and tell the owner to confirm them in the dashboard. The post-call webhook is the workspace-wide `/webhooks/elevenlabs/post-call`.

## Demo
Owner chips: "Yaaru innu kottilla?" -> "Ellarigu reminder kalsi" -> tenant (Ankit 204) "Half now, half Friday" -> open link, pay -> owner screen turns green + Kannada announcement -> "Electrician Raju ge 800 kodi" -> enter PIN `1234`, Confirm.

## Safety (enforced in backend)
Payouts only to verified saved payees; LLM can only *prepare* a payout, money moves only via `/payouts/confirm` with PIN; daily limit; tenants can only act on their own id; audit_log table records every tool call.

## Not built
ID scan, dashboard login/auth, tenant move-out UI. Voice replies from tenants on calls (keypad only for now).

## Where Razorpay plugs in
Everything money-related goes through a few functions in `app.py`; each runs in mock mode until `RAZORPAY_KEY_ID` + `RAZORPAY_KEY_SECRET` (links, AutoPay) or those plus `RAZORPAYX_ACCOUNT_NUMBER` (payouts) are set. One signed webhook, `/webhooks/razorpay`, carries payment-link, subscription and payout events.
| Function | Used for | Razorpay product |
|---|---|---|
| `make_link` | rent, deposit and part-payment links | Payment Links: `POST /payment_links` |
| `webhook_razorpay` → `apply_payment` | marks rent paid, sends receipts | `payment_link.paid` / `partially_paid`, HMAC-SHA256 signature |
| `t_verify_payee` | format check of the refund bank account; the owner's PIN readback is the control | none |
| `t_prepare_payout` + `confirm_payout` | vendor payments, deposit refunds and salaries; money moves only after the owner's PIN | RazorpayX: contacts, fund accounts, `POST /payouts` (idempotent), status via `payout.*` webhooks and `GET /payouts/{id}` |
| `setup_autopay` + `/autopay/{token}` + `handle_subscription_event` | monthly rent UPI AutoPay mandate | Subscriptions: plan + subscription, hosted `short_url`, `subscription.*` webhooks |
| payroll (`run_payroll`) | monthly salaries | RazorpayX payouts with purpose `salary` |
Move-outs (`/offboarding`) call `t_verify_payee` when the tenant submits bank details and `t_prepare_payout` / `confirm_payout` (kind `deposit`) for the refund, so nothing in the move-out flow needs to change when these go live. Deposit refunds have their own daily cap, `DEPOSIT_PAYOUT_LIMIT` (default 100000).

## Chat model
The chat assistant calls an OpenAI-compatible model (Groq by default, `GROQ_API_KEYS`, `LLM_MODEL`) directly from the backend, with the same tools. ElevenLabs agents reach it through `/voice-tools/ask`.
