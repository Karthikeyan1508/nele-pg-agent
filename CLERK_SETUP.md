# Clerk login for the Nele dashboard

Clerk handles sign-up, sign-in and the user list. The dashboard (Next.js, `dashboard/`) signs people in; the FastAPI backend (`app.py`) checks every request's Clerk session token on the owner routes. With no Clerk keys set, login is off and everything runs open, which is how local mock runs and the tests work.

## What you need to do (keys)

The keys were never put in code or chat. Paste them into the files yourself.

1. In the Clerk dashboard open the **Nele** application, then **API keys**.
2. Create `dashboard/.env.local` (start from `dashboard/.env.local.example`) and set:
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_test_...`
   - `CLERK_SECRET_KEY=sk_test_...`
   - `BACKEND_URL=http://localhost:8001`
   - `NEXT_PUBLIC_CLERK_SIGN_IN_URL=/sign-in` and `NEXT_PUBLIC_CLERK_SIGN_UP_URL=/sign-up` (without these Clerk sends signed-out visitors to its hosted pages, not this app's)
   - Put each setting on its own line. Appending to a file whose last line has no newline glues two settings together and breaks the secret key.
3. In the root `.env` set the publishable key as `CLERK_PUBLISHABLE_KEY` or `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (the backend accepts either) and, to be strict, `CLERK_AUTHORIZED_PARTIES=http://localhost:3001`.
4. Restart the backend and the dashboard (`proxy.ts` and env files are read at start).
5. Install the new backend dependency: `pip install -r requirements.txt` (adds `PyJWT[crypto]`).

## Roles (owner and staff)

Roles live in each user's **public metadata**: `{"role": "owner"}` or `{"role": "staff"}`.

- `owner`: everything.
- `staff`: view only. The backend refuses any non-GET request.
- No role, or any other role (for example `tenant`): the backend refuses every owner route. Anyone can sign up, so this keeps strangers out by default.

One-time setup so the backend can see the role:

1. Clerk dashboard, **Sessions**, **Customize session token**, add the claim `{ "metadata": "{{user.public_metadata}}" }` and save. (Or ask Clerk's MCP server, tool `patch_instance_config`, or run `npx clerk@latest config patch`.)
2. Open yourself under **Users**, edit **Public metadata**, set `{ "role": "owner" }`. Do the same with `"staff"` for staff. Tokens refresh about every 60 seconds, so sign out and in, or wait a minute.

Signed-in people with no role see a notice in the dashboard. The sidebar shows who is signed in and their role. Consider turning on **Restricted** sign-up mode in Clerk (User & authentication, Restrictions) so only invited people can create accounts.

## How requests are checked

- `dashboard/proxy.ts` (Clerk middleware) redirects any signed-out visit to `/sign-in`, including the `/api/*` proxy. Only `/sign-in` and `/sign-up` are open.
- The browser sends Clerk's `__session` cookie through the `/api` proxy. `clerk_auth.py` accepts that cookie or an `Authorization: Bearer` token, verifies the RS256 signature against Clerk's public keys (fetched once from `https://<your-clerk-domain>/.well-known/jwks.json` and cached), and checks expiry and issuer (and `azp` if `CLERK_AUTHORIZED_PARTIES` is set). Missing or bad token gives 401; wrong role gives 403.
- Paths in `PUBLIC_PREFIXES` (`/webhooks/`, `/voice-tools/`, `/mcp`, `/pay/`, `/onboard*`, ...) are untouched: they stay reachable and keep their own keys and signatures.
- Local scripts that call owner routes directly, such as `call-tenant.ps1`, get 401 once Clerk is on. Run them with a session token or leave them for the Nasiko/WhatsApp path.

Optional env: `CLERK_JWT_KEY` (PEM public key, no network), `CLERK_JWKS_URL`, `CLERK_ISSUER` (default derived from the publishable key).

## Can tenant onboarding details live in Clerk?

Only the basic profile, and we have not wired it up.

Clerk users carry name, email, phone and three metadata blobs (public, private, unsafe), capped at 8 KB each, with about 1.2 KB if you want a value in the session token. That fits: name, phone, email, room, role, `tenant_id`.

It does not fit, and stays in the app database (`onboarding` and `tenants` tables): the Aadhaar file and photo, emergency contacts, health notes, bank details and the whole `form_json`. They are large or sensitive, belong to the owner's records, and the audit trail and move-out flows already read them from SQLite. Link the two by storing the Clerk user id on the tenant row (and `tenant_id` in Clerk private metadata).

Why not auto-create a Clerk user when the owner approves an onboarding: tenants have no screen in this product, so an account gains them nothing; it would send them a sign-in invite for a dashboard they cannot use; it needs the Clerk secret key inside the approve path, so a Clerk outage could block approvals; and a tenant account that gets a role by mistake would expose every tenant's data. If a tenant portal is built later, do it then: in `onboarding_approve`, after the tenant row exists, call Clerk's Backend API `POST /v1/users` (or an invitation) with `first_name`, `phone_number`, `email_address`, and `private_metadata: {"tenant_id": ..., "room": ...}`, role `tenant`, wrapped in try/except so approval never fails because of Clerk. The role check above already refuses `tenant` accounts on every owner route.

## Clerk MCP server

Added to this project's Claude Code config with `claude mcp add clerk --transport http https://mcp.clerk.com/mcp`. In a Claude Code session run `/mcp`, choose **clerk**, **Authenticate**, and sign in. It can then manage users and session-token claims for you.

## Verified (local, real Clerk development keys)

- A signed-out visit to `/tenants` or `/api/tenants` redirects to this app's `/sign-in` (checked in the browser pane and with curl).
- The sign-in page renders with Clerk's form, no console errors.
- Backend with the key loaded: no token gives 401, a garbage token gives 401.
- Through ngrok, owner routes (`/tenants`, `/overview`) still give 404, and the public prefixes are still reachable (`/onboard/...` 200, `/voice-tools/schemas` and `/webhooks/whatsapp` 403 for lacking their keys, `/mcp` 405 for GET, `/pay/<unknown>` 404).
- 58 tests pass.
- Signed in as the owner in the browser pane: every `/api/*` call from the dashboard (tenants, dues, overview, ledger, onboarding, config) returned 200, so the backend accepts the real Clerk session cookie and reads `metadata.role = owner`.
- The sidebar shows the signed-in name with the role "owner"; the no-role notice is hidden for an owner.

- Sign-out: the sidebar has a Sign out button (also in the Clerk user menu). It returns to `/sign-in`, and a signed-out visit to `/tenants` redirects there again.
- No-role user (a temporary test user, deleted afterwards, signed in with a one-time Clerk sign-in token): the dashboard shows the "no access yet" notice, and the backend answered every `/api` call with 403.

- Staff role with real Clerk tokens (a throwaway staff user, deleted afterwards): `GET /employees` and `GET /tenants` return 200, while `POST` check-in, `POST /payroll/run` and `POST /payouts/confirm` return 403. No token gives 401.

## Not verified

Sign-up with a new account through the form, and the staff view of the dashboard in the browser (the backend refusals above were checked with a real staff token, not through the UI).

Note: staff are view-only everywhere, so staff cannot mark attendance. Only the owner can.
