# Razorpay setup

Payments run on Razorpay: **Payment Links** for rent, **Subscriptions** for UPI AutoPay, and **RazorpayX payouts** for deposit refunds, vendors and monthly salaries. With no keys set everything runs in mock mode (fake pay page, simulated payouts), which is how the tests run.

## What you need to put in `.env` (never in chat or code)

| Variable | Where to get it |
|---|---|
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Razorpay dashboard, Account & Settings, API keys. Start with **test** keys (`rzp_test_...`). The secret is shown once. |
| `RAZORPAY_WEBHOOK_SECRET` | You choose it when you create the webhook below. Use the same value in `.env`. |
| `RAZORPAYX_ACCOUNT_NUMBER` | RazorpayX dashboard, your current account number (test mode has its own). Payouts are paid from it. |
| `RAZORPAY_PAYOUT_MOCK=1` | Optional: simulate payouts for a demo even with keys set. |

RazorpayX has its own API keys (My Profile, Developer Controls). If your RazorpayX keys differ from the Payment Gateway keys, tell the maintainer: the code currently uses one key pair for both.

Restart the backend after editing `.env`.

## Webhook

1. Run `ngrok http 8001` and set `PUBLIC_URL` to the https URL.
2. In the Razorpay dashboard, Account & Settings, Webhooks, add `PUBLIC_URL/webhooks/razorpay` with your secret and these events: `payment_link.paid`, `payment_link.partially_paid`, `subscription.authenticated`, `subscription.activated`, `subscription.charged`, `subscription.pending`, `subscription.halted`, `subscription.cancelled`, `subscription.completed`, `subscription.expired`.
3. In RazorpayX, add the same URL and secret under its webhooks with: `payout.processed`, `payout.reversed`, `payout.failed`, `payout.initiated`, `payout.updated`.
4. Razorpay's test mode refuses some tunnel domains (it lists `ngrok.io`). If it rejects the URL, use another tunnel such as zrok.
5. Webhooks must answer within 5 seconds and are retried for 24 hours; repeats are harmless (each payment is counted once).

Every request is checked with `X-Razorpay-Signature` (HMAC-SHA256 of the raw body). A wrong or missing signature gets 401.

## How each part works

- **Payment link**: `make_link` creates a link with `reference_id` = our link id; the tenant gets the `short_url` on WhatsApp. `payment_link.paid` or `partially_paid` updates the rent ledger and sends receipts.
- **AutoPay**: after the owner approves an onboarding that asked for it, the backend creates a monthly plan for the tenant's rent and a subscription starting on the first due date, and sends the tenant `PUBLIC_URL/autopay/<token>`, a page with a button to Razorpay's hosted approval page. Razorpay then debits every month by itself. A `subscription.charged` equal to the rent is recorded as rent; a small authorisation is ignored. Limit: ₹15,000 per debit (Razorpay's default UPI AutoPay cap).
- **Payouts**: the owner confirms with the payout PIN. The backend creates a Razorpay contact and fund account once per payee, then `POST /payouts` (IMPS) with an idempotency key. Purposes: `refund` for deposits, `salary` for payroll, `payout` for vendors. `queue_if_low_balance` is off: an underfunded payout is refused rather than left waiting. The balance shown on the dashboard comes from `GET /banking_balances`.
- **Payroll**: the Employees page prepares one payout per employee for the month (manually with **Run payroll now**, or on the 1st with `PAYROLL_AUTO=1`). Each is released with the PIN.

## Testing in Razorpay test mode

- Pay a test link with UPI `success@razorpay` (or `failure@razorpay`), or card 4100 2800 0000 1007 with any future expiry and CVV.
- Subscriptions: authorise on the hosted page, then use "Charge this now" in the dashboard to simulate a monthly debit. The UPI AutoPay test method is not documented by Razorpay; try a test card if UPI does not work.
- Payouts in test mode do not advance by themselves: move each one to the next state in the RazorpayX dashboard, then the webhook updates us.

## Razorpay MCP server

Added to this project with `claude mcp add --transport http razorpay https://mcp.razorpay.com/mcp`. In a Claude Code session run `/mcp`, choose **razorpay**, **Authenticate** (OAuth, read-only scope). Its tools cover payment links, payments, orders, refunds, QR codes, settlements and reading payouts; it has **no** subscription tools and **no** create-payout tool, which is why the backend calls the REST API itself. To give it write access use a Basic token instead: `claude mcp add --transport http razorpay https://mcp.razorpay.com/mcp --header "Authorization: Basic <base64 key_id:key_secret>"`, which stores your secret in your Claude config, so only do that with test keys.

## Not verified here

No Razorpay keys were available, so nothing was run against Razorpay. The request and webhook shapes follow Razorpay's documentation and are covered by tests with the API calls replaced. Things to confirm on the first real test: the UPI AutoPay first-debit behaviour with a future start date, whether RazorpayX needs its own key pair, the IP allow-list RazorpayX asks for before live payouts, and bank-account verification (a RazorpayX feature that may not be open to new accounts; the code only checks the account format).
