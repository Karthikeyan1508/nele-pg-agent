import os, tempfile, time

os.environ.setdefault("DB_PATH", os.path.join(tempfile.mkdtemp(), "c.db"))
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import jwt, pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

import app as A

ISS = "https://nele.clerk.accounts.dev"


def keypair():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    return k, pub


PRIV, PUB = keypair()
OTHER_PRIV, _ = keypair()


def token(role="owner", key=PRIV, exp=300, iss=ISS, **extra):
    claims = {"sub": "user_1", "iss": iss, "iat": int(time.time()), "exp": int(time.time()) + exp, "azp": "http://localhost:3001", **extra}
    if role:
        claims["metadata"] = {"role": role}
    return jwt.encode(claims, key, algorithm="RS256")


@pytest.fixture
def c(monkeypatch):
    for k in ("CLERK_PUBLISHABLE_KEY", "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY", "CLERK_JWKS_URL", "CLERK_AUTHORIZED_PARTIES"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLERK_JWT_KEY", PUB)
    monkeypatch.setenv("CLERK_ISSUER", ISS)
    with TestClient(A.app) as c:
        yield c


def bearer(t):
    return {"Authorization": f"Bearer {t}"}


def test_off_without_keys(monkeypatch):
    for k in ("CLERK_JWT_KEY", "CLERK_JWKS_URL", "CLERK_PUBLISHABLE_KEY", "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY"):
        monkeypatch.delenv(k, raising=False)
    with TestClient(A.app) as c:
        assert c.get("/tenants").status_code == 200


def test_missing_and_bad_tokens_are_401(c):
    assert c.get("/tenants").status_code == 401
    assert c.get("/tenants", headers=bearer("garbage")).status_code == 401
    assert c.get("/tenants", headers=bearer(token(key=OTHER_PRIV))).status_code == 401  # signed by someone else
    assert c.get("/tenants", headers=bearer(token(exp=-60))).status_code == 401  # expired
    assert c.get("/tenants", headers=bearer(token(iss="https://evil.example"))).status_code == 401
    alg_none = jwt.encode({"sub": "user_1", "iss": ISS, "exp": int(time.time()) + 300, "metadata": {"role": "owner"}}, None, algorithm="none")
    assert c.get("/tenants", headers=bearer(alg_none)).status_code == 401


def test_valid_token_header_or_cookie(c):
    assert c.get("/tenants", headers=bearer(token())).status_code == 200
    c.cookies.set("__session", token())
    assert c.get("/tenants").status_code == 200


def test_roles(c):
    assert c.get("/tenants", headers=bearer(token(role=None))).status_code == 403  # signed up, no role yet
    assert c.get("/tenants", headers=bearer(token(role="tenant"))).status_code == 403
    staff = bearer(token(role="staff"))
    assert c.get("/tenants", headers=staff).status_code == 200
    assert c.post("/offboarding/start", headers=staff, json={}).status_code == 403
    assert c.post("/tools/get_dues", headers=bearer(token(role="owner")), json={}).status_code != 403


def test_authorized_party(c, monkeypatch):
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "https://other.example")
    assert c.get("/tenants", headers=bearer(token())).status_code == 401


def test_public_paths_stay_open(c):
    assert c.get("/onboard/nope").status_code != 401
    assert c.get("/voice-tools/schemas").status_code != 401
    assert c.post("/webhooks/razorpay", data={}).status_code != 401
    assert c.get("/pay/nope").status_code != 401


def test_public_host_serves_owner_routes_only_with_a_valid_login(c, monkeypatch):
    web = {"x-forwarded-proto": "https", "host": "nele.onrender.com"}
    assert c.get("/tenants", headers=web).status_code == 401  # Clerk on: a token is needed, not a hidden 404
    assert c.get("/tenants", headers={**web, **bearer(token())}).status_code == 200
    assert c.get("/tenants", headers={**web, **bearer(token(role="tenant"))}).status_code == 403
    assert c.get("/tenants", headers={**web, **bearer("garbage")}).status_code == 401
    for k in ("CLERK_JWT_KEY", "CLERK_JWKS_URL", "CLERK_PUBLISHABLE_KEY", "NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert c.get("/tenants", headers=web).status_code == 404  # no login configured: owner routes stay hidden on the public host


def test_token_without_azp_is_refused_unless_explicitly_allowed(c, monkeypatch):
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:3001")
    no_azp = jwt.encode({"sub": "user_1", "iss": ISS, "exp": int(time.time()) + 300, "metadata": {"role": "owner"}}, PRIV, algorithm="RS256")
    assert c.get("/tenants", headers=bearer(no_azp)).status_code == 401
    monkeypatch.setenv("CLERK_ALLOW_NO_AZP", "1")
    assert c.get("/tenants", headers=bearer(no_azp)).status_code == 200
    assert c.get("/tenants", headers=bearer(token(azp="http://evil.example"))).status_code == 401  # a wrong azp is still refused
