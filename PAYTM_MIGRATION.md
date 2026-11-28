> Superseded: payments now run on Razorpay. See RAZORPAY_SETUP.md. This file is kept only as history of the Paytm work.

# Cashfree → Paytm migration

Sources: Paytm docs (paytmpayments.com/docs, checksum utility paytm/Paytm_Python_Checksum). Everything runs in mock mode with no keys; the 44 tests use fakes for Paytm HTTP.

## Mapping

| Area | Cashfree (before) | Paytm (now) |
|---|---|---|
| Rent link | `POST /pg/links`, `link_id` | `POST {PAYTM_BASE}/link/create` (`linkType FIXED`, `linkOrderId`=our `link_id`, `statusCallbackUrl`), response `shortUrl` |
| Rent webhook | `/webhooks/cashfree/payment`, HMAC header | `/webhooks/paytm/payment`, form fields + `CHECKSUMHASH`; `ORDERID`, `TXNID`, `TXNAMOUNT`, `STATUS=TXN_SUCCESS` |
| Refund payout | Payouts v2: beneficiary + `/payout/transfers` | `POST {PAYTM_PAYOUT_BASE}/bpay/api/v1/disburse/order/bank` (`x-mid`, `x-checksum`), IMPS, from `PAYTM_SUBWALLET_GUID` |
| Payout status | `GET /payout/transfers` + webhook | `POST /bpay/api/v1/disburse/order/query`; `/webhooks/paytm/payout` only triggers this query |
| Wallet balance | Payouts `getBalance` | none documented: shown "unavailable" live |
| Bank verification | Secure ID bank-account verify | none documented: format check only |
| AutoPay | `/pg/subscriptions`, Cashfree JS SDK | `POST /subscription/create?mid&orderId` (`NATIVE_SUBSCRIPTION`, UPI) + Paytm JS Checkout with `txnToken`; callbacks at `/webhooks/paytm/subscription` |
| Mock flags | `MOCK_CF`, `CASHFREE_PAYOUT_MOCK`, `MOCK_VERIFY` | `MOCK_PAYTM`, `PAYTM_PAYOUT_MOCK` (MOCK_VERIFY removed) |
| DB columns | `payouts.cf_transfer_id`, `autopay.cf_subscription_id/session_id` | `transfer_id`, `paytm_subs_id`, `txn_token` (+ `token_ts`); renamed automatically at startup on an existing DB |
| API/UI | `mock_cashfree`, `cashfree_transfer_id` | `mock_paytm`, `paytm_transfer_id` |

Checksum (`paytm_sign` / `paytm_verify`): AES-128-CBC, IV `@@@@&&&&####$$$$`, of `sha256(params|salt)+salt`; params = exact JSON body string, or sorted field values joined by `|`. Cross-checked against Paytm's official Python source. Merchant key must be 16 characters.

## Needs live Paytm credentials (not verified against real Paytm)

1. **Staging MID + merchant key** (`PAYTM_MID`, `PAYTM_MERCHANT_KEY`, `PAYTM_WEBSITE`). Then create a link and pay it; confirm the callback fields (`ORDERID` echoing `linkOrderId`, `TXNID`, `TXNAMOUNT`) match what the code reads. Docs show the link id as `MERC_UNQ_REF` ("LI_...") in the callback; we rely on `ORDERID` = `linkOrderId`. A `linkOrderId` link allows only one payment attempt (failed counts), so a failed attempt needs a fresh link.
2. **Link request**: docs mark `partialPayment` mandatory (only value `true` listed). We omit it and partial payments are not offered. Check the sandbox accepts that.
3. **Payouts**: needs Payouts enabled, a disbursal sub-wallet GUID, funded sub-wallet, and our server IP whitelisted in the Payouts dashboard (DE_405). The Paytm bank-transfer doc carries a note that bank transfer / UPI payouts were "not available as of now": confirm with Paytm that IMPS-to-bank is enabled on the account. The `callbackUrl` must be whitelisted by Paytm. Checksum is computed over the exact JSON body string (docs say "all request parameters"; confirm in staging).
4. **No balance API / no beneficiary-name verification** found in Paytm payout docs. Ask Paytm support if a balance API and a penny-drop/name-match API exist; then restore `paytm_wallet` and `t_verify_payee` live paths.
5. **UPI AutoPay**: subscriptions + UPI AutoPay must be enabled on the merchant (write to Paytm support). The subscription status callback URL is set by Paytm on request, not self-serve. Confirm `subscriptionGraceDays`, start date and amount rules in staging.
6. **Monthly renewal is not built.** Cashfree charged automatically; with Paytm the merchant must call Pre-notify and Renew Subscription each cycle (UPI AutoPay requires a pre-debit notification). Add a scheduled job once staging access exists; the debit result then arrives at `/webhooks/paytm/subscription` as `STATUS=TXN_SUCCESS` with amount = rent, which the code already books. Also verify that renewal callbacks really carry `ORDERID` of the subscription (else match on `SUBS_ID`, supported).
7. **Payout callback is unauthenticated by design**: no signature scheme is documented, so it only triggers a status query. If Paytm documents one, verify it too.
8. Webhook content type for link and subscription callbacks is assumed form-encoded (documented as key-value pairs).
9. Public URL: `.env` still points `PUBLIC_URL` at the original project's ngrok domain; set it to a tunnel for this copy (port 8001) before registering callbacks.

## Not changed
`.mcp.json` and `.codex/config.toml` still list the Cashfree MCP server (developer tooling, not runtime). Remove if not wanted.
