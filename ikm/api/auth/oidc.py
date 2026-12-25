# -*- coding: utf-8 -*-
"""OIDC flow with PKCE, handled by the backend (L2, layer 14)."""
from __future__ import annotations

import base64
import hashlib
import secrets
from typing import Any, Dict
from urllib.parse import urlencode

from ikm.contracts.errors import AbortStage


class AuthError(AbortStage):
    pass


class InvalidTokenError(AuthError):
    pass


class UserNotFoundError(AuthError):
    pass


def generate_state() -> str:
    """Generates a random state for CSRF protection."""
    return secrets.token_urlsafe(32)


def generate_nonce() -> str:
    """Generates a nonce for the ID token."""
    return secrets.token_urlsafe(32)


def generate_pkce_verifier() -> str:
    """Generates the PKCE code_verifier (43-128 chars)."""
    return secrets.token_urlsafe(64)


def generate_pkce_challenge(verifier: str) -> str:
    """Generates the code_challenge (S256) from the verifier."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_authorization_url(client_id: str, redirect_uri: str,
                                state: str, nonce: str,
                                code_challenge: str) -> str:
    """Builds the Google authorization URL."""
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"


def verify_id_token_TESTS_ONLY(id_token: str, client_id: str, nonce: str) -> Dict[str, Any]:
    """TESTS ONLY — NEVER use in production.

    Stub that checks only the structure and claims of the JWT WITHOUT verifying
    the signature: it would accept tokens forged by anyone. The only production
    path is verify_signed_id_token (google-auth/JWKS or tokeninfo).
    """
    # TESTS ONLY stub: in production, verify with google.oauth2.id_token
    # Here we only check that it is not empty
    if not id_token:
        raise InvalidTokenError("token_vacio", stage="auth",
                                detail={"motivo": "id_token vacio"})
    # Parse the JWT (the stub does not verify the signature)
    try:
        parts = id_token.split(".")
        if len(parts) != 3:
            raise InvalidTokenError("token_malformado", stage="auth")
        import base64 as b64
        payload = b64.urlsafe_b64decode(parts[1] + "==")
        data = __import__("json").loads(payload)
    except Exception as exc:
        raise InvalidTokenError("token_invalido", stage="auth",
                                detail={"motivo": str(exc)}) from exc

    # Validate the basic claims
    if data.get("aud") != client_id:
        raise InvalidTokenError("aud_invalido", stage="auth",
                                detail={"aud": data.get("aud"), "expected": client_id})
    if data.get("nonce") != nonce:
        raise InvalidTokenError("nonce_invalido", stage="auth")
    if not data.get("email_verified"):
        raise InvalidTokenError("email_no_verificado", stage="auth")
    iss = data.get("iss")
    if iss not in ("https://accounts.google.com", "accounts.google.com"):
        raise InvalidTokenError("iss_invalido", stage="auth", detail={"iss": iss})

    return data


def find_or_create_user(sub: str, email: str, email_verified: bool) -> str:
    """Finds or creates a user by sub (not by email). Returns user_id."""
    # Stub: in production, query Postgres
    # For now, derive a deterministic user_id from the sub
    return f"u_{hashlib.sha256(sub.encode()).hexdigest()[:12]}"


def start() -> Dict[str, Any]:
    """GET /api/auth/google/start: generates state, nonce and PKCE verifier."""
    state = generate_state()
    nonce = generate_nonce()
    verifier = generate_pkce_verifier()
    challenge = generate_pkce_challenge(verifier)
    return {
        "state": state,
        "nonce": nonce,
        "code_verifier": verifier,
        "code_challenge": challenge,
    }


def callback(code: str, state: str, expected_state: str, nonce: str,
            client_id: str) -> Dict[str, Any]:
    """GET /api/auth/google/callback: verifies and creates the session."""
    if state != expected_state:
        raise AuthError("state_mismatch", stage="auth")
    # In production: exchange the code for tokens with Google
    # id_token = exchange_code(code, client_id, code_verifier)
    # data = verify_signed_id_token(id_token, client_id, nonce)
    # user_id = find_or_create_user(data["sub"], data["email"], data["email_verified"])
    return {"user_id": "stub", "session_token": secrets.token_urlsafe(32)}

def exchange_code(code: str, client_id: str, client_secret: str,
                      redirect_uri: str, verifier: str) -> Dict[str, Any]:
    """Exchanges the authorization code for tokens (Google OAuth2 + PKCE)."""
    import urllib.request, urllib.parse, json
    data = urllib.parse.urlencode({
        "code": code, "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect_uri, "grant_type": "authorization_code",
        "code_verifier": verifier,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token", data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def verify_signed_id_token(id_token: str, client_id: str, nonce: str) -> Dict[str, Any]:
    """Verifies signature/aud/exp with google-auth (JWKS); falls back to Google's tokeninfo."""
    try:
        from google.oauth2 import id_token as gid
        from google.auth.transport import requests as grequests
        claims = gid.verify_oauth2_token(id_token, grequests.Request(), client_id)
    except ImportError:
        import urllib.request, urllib.parse, json
        url = "https://oauth2.googleapis.com/tokeninfo?id_token=" + urllib.parse.quote(id_token)
        with urllib.request.urlopen(url, timeout=20) as resp:
            claims = json.loads(resp.read().decode("utf-8"))
        if claims.get("aud") != client_id:
            raise AuthError("aud_mismatch", stage="auth")
    if claims.get("nonce") != nonce:
        raise AuthError("nonce_mismatch", stage="auth")
    if str(claims.get("email_verified")).lower() not in ("true", "1"):
        raise AuthError("email_not_verified", stage="auth")
    return claims
