"""Build the Nele agent packages for Nasiko and optionally deploy them.

    python nasiko_agents/build.py            # writes dist/<agent>.zip (AgentCard.json + Dockerfile + server.py)
    python nasiko_agents/build.py --deploy   # also logs in and uploads each zip to your Nasiko workspace

Deploy reads NASIKO_URL, NASIKO_USERNAME/NASIKO_PASSWORD (or NASIKO_ACCESS_KEY/NASIKO_ACCESS_SECRET), PUBLIC_URL and
ELEVENLABS_TOOL_SECRET from the environment or the project's .env. Secrets are sent as the agent's env, never written to the zips."""
import json, os, shutil, sys, zipfile
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
DIST = HERE / "dist"
VERSION = "1.0.8"
AGENTS = {
    "nele-owner": ("owner", "Assistant for the PG owner: dues, rooms, tickets, onboarding, move-outs and payouts (payouts are only prepared; the owner confirms with a PIN).",
                   [("rent-dues", "Rent dues", "Who has not paid, monthly summary, payment links and reminders.", ["rent"]),
                    ("move-out", "Move-out and refunds", "Start a move-out, add deductions, send settlements, prepare deposit refunds.", ["deposit"]),
                    ("tenants-tickets", "Tenants and tickets", "Tenant list, rooms, complaints and onboarding review.", ["tenants"])]),
    "nele-tenant": ("tenant", "Assistant for one tenant (pending rent, payment links, promises to pay, complaints) that also answers prospective tenants about rent, vacancies, deposit and the address.",
                    [("pay-rent", "Pay rent", "Create a payment link, split a payment, log a promise date.", ["rent"]),
                     ("complaints", "Complaints", "Log a maintenance ticket and tell the owner.", ["tickets"]),
                     ("pg-enquiry", "PG enquiry", "Rent per sharing type, vacant beds, deposit and address for prospective tenants.", ["enquiry"])]),
}  # two agents: the Free plan allows two cloud agents


def card(name, desc, skills):
    return {"name": name, "description": desc, "version": VERSION,
            "supportedInterfaces": [{"url": "http://localhost:8000/jsonrpc", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
            "capabilities": {"streaming": False, "pushNotifications": False},
            "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain"],
            "skills": [{"id": i, "name": n, "description": d, "tags": t} for i, n, d, t in skills]}


def build():
    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir()
    for name, (role, desc, skills) in AGENTS.items():
        pkg = HERE / name
        (pkg / "AgentCard.json").write_text(json.dumps(card(name, desc, skills), indent=2), encoding="utf-8")
        (pkg / "Dockerfile").write_text((HERE / "common" / "Dockerfile.template").read_text().replace("__ROLE__", role), encoding="utf-8")
        with zipfile.ZipFile(DIST / f"{name}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.write(pkg / "AgentCard.json", "AgentCard.json")
            z.write(pkg / "Dockerfile", "Dockerfile")
            z.write(HERE / "common" / "server.py", "server.py")
            z.write(HERE / "common" / "requirements.txt", "requirements.txt")
        print("built", DIST / f"{name}.zip")


def load_env():
    env = dict(os.environ)
    f = ROOT / ".env"
    if f.exists():
        for ln in f.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                env.setdefault(k.strip(), v.split(" #")[0].strip())
    return env


def deploy():
    import httpx
    env = load_env()
    base = env.get("NASIKO_URL", "").rstrip("/")
    creds = ({"username": env["NASIKO_USERNAME"], "password": env["NASIKO_PASSWORD"]} if env.get("NASIKO_USERNAME")
             else {"access_key": env.get("NASIKO_ACCESS_KEY", ""), "access_secret": env.get("NASIKO_ACCESS_SECRET", "")})
    backend, secret = env.get("PUBLIC_URL", "").rstrip("/"), env.get("ELEVENLABS_TOOL_SECRET", "")
    if not (base and backend.startswith("https://") and secret and all(creds.values())):
        sys.exit("need NASIKO_URL, Nasiko credentials, an https PUBLIC_URL (Nasiko Cloud must reach the backend) and ELEVENLABS_TOOL_SECRET")
    with httpx.Client(timeout=120) as c:
        r = c.post(base + "/api/auth/login", json=creds)
        r.raise_for_status()
        auth = {"Authorization": "Bearer " + r.json()["token"]}
        for name in AGENTS:
            with open(DIST / f"{name}.zip", "rb") as fh:
                r = c.post(base + "/api/agents/upload", headers=auth, files={"source": (f"{name}.zip", fh, "application/zip")},
                           data={"name": name, "version_tag": VERSION, "parking_policy": "auto",
                                 "env": json.dumps({"NELE_BACKEND_URL": backend, "NELE_TOOL_SECRET": secret})})
            print(name, r.status_code, r.text[:200])


def register_mcp():
    """Register the backend's /mcp endpoint as a connector in Nasiko's MCP gateway (bearer key = ELEVENLABS_TOOL_SECRET).
    The key itself is saved in the dashboard (connector > Credential), where it is write-only."""
    import httpx
    env = load_env()
    base, backend = env.get("NASIKO_URL", "").rstrip("/"), env.get("PUBLIC_URL", "").rstrip("/")
    creds = ({"username": env["NASIKO_USERNAME"], "password": env["NASIKO_PASSWORD"]} if env.get("NASIKO_USERNAME")
             else {"access_key": env.get("NASIKO_ACCESS_KEY", ""), "access_secret": env.get("NASIKO_ACCESS_SECRET", "")})
    if not (base and backend.startswith("https://") and all(creds.values())):
        sys.exit("need NASIKO_URL, Nasiko credentials and an https PUBLIC_URL")
    with httpx.Client(timeout=60) as c:
        r = c.post(base + "/api/auth/login", json=creds)
        r.raise_for_status()
        auth = {"Authorization": "Bearer " + r.json()["token"]}
        body = {"name": "nele-backend", "url": backend + "/mcp", "transport": "streamable_http", "auth_type": "bearer",
                "description": "Nele PG backend tools: dues, tenants, rooms, tickets, onboarding, move-outs, payouts (prepare only)."}
        print("probe", c.post(base + "/api/mcp/connectors/probe", headers=auth, json={"url": body["url"]}).text[:200])
        r = c.post(base + "/api/mcp/connectors", headers=auth, json=body)
        print("register", r.status_code, r.text[:200])
    print("Next: in the Nasiko dashboard open MCP gateway > nele-backend > Credential, paste ELEVENLABS_TOOL_SECRET, Save.")


if __name__ == "__main__":
    if "--mcp" in sys.argv:
        register_mcp()
        sys.exit()
    build()
    if "--deploy" in sys.argv:
        deploy()
