"""Clerk session-token check for the owner dashboard routes.

Off unless one of CLERK_JWT_KEY, CLERK_JWKS_URL or CLERK_PUBLISHABLE_KEY is set, so local mock runs and the tests
need no Clerk account. Settings are read on every call, which lets tests switch them with monkeypatch.
"""
import base64, os
from functools import lru_cache

import jwt
from jwt import PyJWKClient

ROLES = ("owner", "staff")  # anyone else (no role, or "tenant") is refused everywhere


def _pk() -> str:  # the dashboard's NEXT_PUBLIC_ name is accepted too, so one .env line serves both
    return os.getenv("CLERK_PUBLISHABLE_KEY") or os.getenv("NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY", "")


def enabled() -> bool:
    return bool(os.getenv("CLERK_JWT_KEY") or os.getenv("CLERK_JWKS_URL") or _pk())


def _frontend_api() -> str:
    """The publishable key is pk_test_ or pk_live_ followed by base64 of '<frontend-api-domain>$'."""
    pk = _pk()
    if pk.count("_") < 2:
        return ""
    b64 = pk.split("_", 2)[2]
    return base64.b64decode(b64 + "=" * (-len(b64) % 4)).decode().rstrip("$")


@lru_cache(maxsize=4)
def _jwks(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True)  # keys are cached, so a request does not call Clerk each time


def verify(token: str) -> dict:
    """Return the verified claims, or raise jwt.PyJWTError."""
    pem = os.getenv("CLERK_JWT_KEY", "").replace("\\n", "\n")
    if pem:
        key = pem
    else:
        url = os.getenv("CLERK_JWKS_URL") or f"https://{_frontend_api()}/.well-known/jwks.json"
        key = _jwks(url).get_signing_key_from_jwt(token).key
    issuer = os.getenv("CLERK_ISSUER") or (f"https://{_frontend_api()}" if _frontend_api() else None)
    claims = jwt.decode(token, key, algorithms=["RS256"], issuer=issuer, leeway=5,
                        options={"require": ["exp", "sub"], "verify_iss": bool(issuer)})
    parties = [p.strip() for p in os.getenv("CLERK_AUTHORIZED_PARTIES", "").split(",") if p.strip()]
    if parties and claims.get("azp") not in parties:
        # tokens minted through Clerk's Backend API carry no azp; they are accepted only while CLERK_ALLOW_NO_AZP=1 (off by default, for scripted tests)
        if not (os.getenv("CLERK_ALLOW_NO_AZP") == "1" and "azp" not in claims):
            raise jwt.InvalidTokenError("azp not allowed")
    return claims


def role_of(claims: dict) -> str:
    """The role lives in the user's publicMetadata. Add it to the session token as the claim `metadata` (see CLERK_SETUP.md)."""
    return str((claims.get("metadata") or {}).get("role") or claims.get("role") or "")


def token_of(request) -> str:
    h = request.headers.get("authorization", "")
    return h[7:] if h.lower().startswith("bearer ") else request.cookies.get("__session", "")
