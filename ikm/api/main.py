# -*- coding: utf-8 -*-
"""FastAPI app of the service plane (L5-L9): real chat over the release.

OPEN chat with a per-IP rate limit (QuotaManager). Google OIDC auth is available
as a base (flag IKM_REQUIRE_AUTH=0 for now: login is not required). The LLM is
Groq (openai/gpt-oss-120b) with the synthesis keys. Portable to HF Spaces.

Deployment limitation: sessions and pending OIDC attempts live in process memory
(SessionManager, _pending_oidc). That is right for ONE instance; with several
replicas or restarts, open sessions are lost. Multi-instance needs a shared
store (not implemented).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from ikm.contracts.config import Config
from ikm.api.release.loader import load_release, list_releases
from ikm.api.chat.orchestrator import ChatOrchestrator
from ikm.api.limits.quotas import QuotaManager
from ikm.api.limits.budget import BudgetManager
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.llm.adapter import LLMAdapter
from ikm.api.auth.sessions import SessionManager
from ikm.api.auth import oidc

log = logging.getLogger("ikm.api")

app = FastAPI(title="IT Knowledge Map API", version="2.0.0")

# --- Environment configuration ---------------------------------------------
_DEFAULT_ORIGINS = (
    "https://it-knowledge-map-v2.vercel.app,"
    "http://localhost:5173,http://localhost:3000,"
    "http://192.168.0.107:5173"
)
CORS_ORIGINS = [o.strip() for o in os.environ.get("IKM_CORS_ORIGINS", _DEFAULT_ORIGINS).split(",") if o.strip()]
REQUIRE_AUTH = os.environ.get("IKM_REQUIRE_AUTH", "0") == "1"
RELEASES_DIR = Path(os.environ.get(
    "IKM_RELEASE_DIR", str(Path(__file__).resolve().parents[1] / "web" / "public" / "release")))
FRONTEND_URL = os.environ.get("IKM_FRONTEND_URL", "https://it-knowledge-map-v2.vercel.app")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
SESSION_SECRET = os.environ.get("IKM_SESSION_SECRET", secrets.token_urlsafe(32))

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Global state -----------------------------------------------------------
_config: Optional[Config] = None
_release: Any = None
_orchestrator: Optional[ChatOrchestrator] = None
_sessions = SessionManager(SESSION_SECRET)
# Incomplete OIDC attempts, with a TTL: without expiration they grow forever,
# because they are only consumed in the callback.
PENDING_OIDC_TTL_SECONDS = 600
OIDC_COOKIE = "ikm_oidc_state"
_pending_oidc: Dict[str, Dict[str, Any]] = {}


def _pending_oidc_prune(now: Optional[float] = None) -> None:
    """Discards expired pending OIDC attempts (older than the TTL)."""
    current_time = time.monotonic() if now is None else now
    expired = [
        state for state, entry in _pending_oidc.items()
        if not isinstance(entry.get("created_at"), (int, float))
        or current_time - entry["created_at"] > PENDING_OIDC_TTL_SECONDS
    ]
    for state in expired:
        _pending_oidc.pop(state, None)


def _pending_oidc_put(state: str, nonce: str, verifier: str) -> None:
    """Records an OIDC attempt, pruning the expired ones first."""
    _pending_oidc_prune()
    _pending_oidc[state] = {
        "nonce": nonce, "verifier": verifier,
        "created_at": time.monotonic(),
    }


def _pending_oidc_pop(state: str) -> Optional[Dict[str, Any]]:
    """Consumes an OIDC attempt if it exists and has not expired; prunes the expired ones."""
    _pending_oidc_prune()
    return _pending_oidc.pop(state, None)


def get_config() -> Config:
    global _config
    if _config is None:
        _config = Config()
    return _config


def get_release() -> Any:
    global _release
    if _release is None:
        try:
            # IKM_RELEASE_DIR points to a release or to a folder with several.
            mp = RELEASES_DIR / "manifest.json"
            if mp.exists():
                rid = json.loads(mp.read_text(encoding="utf-8")).get("release_id")
                _release = load_release(rid, RELEASES_DIR)
            else:
                releases = list_releases(RELEASES_DIR)
                if releases:
                    _release = load_release(releases[-1], RELEASES_DIR / releases[-1])
                else:
                    log.error("no hay ningun release en %s", RELEASES_DIR)
        except Exception as exc:
            # Without a release the app stays up but /health reports it: never silently.
            log.error("no se pudo cargar el release de %s: %s", RELEASES_DIR, exc)
    return _release


def get_orchestrator() -> ChatOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        cfg = get_config()
        release = get_release()
        # Without a release nothing is cached: it may be available on the next attempt.
        adapter = LLMAdapter(cfg.plan_modelo)
        orch = ChatOrchestrator(
            cfg, release,
            QuotaManager(cfg.limites),
            BudgetManager(cfg.limites),
            AbuseTracker(cfg.limites),
            llm_adapter=adapter if adapter.is_available else None,
        )
        if release is not None:
            try:
                chunks = release.load_json("chunks.json")
                if isinstance(chunks, dict):
                    chunks = chunks.get("chunks", [])
                orch.set_chunks(chunks or [])
            except Exception:
                orch.set_chunks([])
        if release is None:
            return orch
        _orchestrator = orch
    return _orchestrator


_INTERNAL_NETWORKS = [ipaddress.ip_network(r) for r in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
    "100.64.0.0/10", "::1/128", "fc00::/7")]


def _is_valid_ip(value: str) -> Optional[str]:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def _is_internal_ip(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return any(addr in network for network in _INTERNAL_NETWORKS if network.version == addr.version)


def client_ip(request: Request) -> str:
    """Client IP for the per-IP limits.

    Headers are only read with IKM_TRUST_PROXY=1; without that flag the socket's
    IP is used. Order of trust:
    1. IKM_CLIENT_IP_HEADER: the header that the deployment's proxy overwrites.
    2. `X-Forwarded-For` from RIGHT to left, skipping internal hops: the proxy
       appends at the end; whatever is on the left was written by the client.
    """
    if os.environ.get("IKM_TRUST_PROXY", "0") == "1":
        header = os.environ.get("IKM_CLIENT_IP_HEADER", "")
        direct_ip = _is_valid_ip(request.headers.get(header.lower(), "")) if header else None
        if direct_ip:
            return direct_ip
        lines = request.headers.getlist("x-forwarded-for") if hasattr(request.headers, "getlist") \
            else [request.headers.get("x-forwarded-for") or ""]
        for part in reversed(",".join(lines).split(",")):
            ip = _is_valid_ip(re.sub(r"^\[(.+)\](:\d+)?$|^([\d.]+):\d+$", r"\1\3", part.strip()))
            if not ip:
                break  # a hop that cannot be parsed breaks the chain: before it there is only client data
            if not _is_internal_ip(ip):
                return ip
    return request.client.host if request.client else "unknown"


def session_user(request: Request) -> Optional[str]:
    sid = request.cookies.get("ikm_session")
    if not sid:
        return None
    return _sessions.get_user(sid)


# --- Health / release -------------------------------------------------------
@app.get("/health")
def health(response: Response) -> Dict[str, Any]:
    rel = get_release()
    orch = get_orchestrator()
    if rel is None:
        # The hosting health check must reject a deployment without content.
        response.status_code = 503
    return {
        "status": "ok" if rel else "degraded",
        "version": "2.0.0",
        "release_id": rel.release_id if rel else None,
        "llm_disponible": bool(orch.llm and orch.llm.is_available),
        "auth_configured": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET),
        "require_auth": REQUIRE_AUTH,
    }


@app.get("/api/release")
def get_release_info() -> Dict[str, Any]:
    release = get_release()
    if release is None:
        raise HTTPException(status_code=404, detail="no release available")
    return {"release_id": release.release_id, "manifest": release.manifest}


@app.get("/api/concepts/{uid}")
def get_concept(uid: str) -> Dict[str, Any]:
    release = get_release()
    if release is None:
        raise HTTPException(status_code=404, detail="no release")
    if not re.fullmatch(r"c_[0-9A-Za-z]+", uid):
        raise HTTPException(status_code=404, detail="concept not found")
    try:
        return release.load_json(f"concepts/{uid}.json")
    except Exception:
        raise HTTPException(status_code=404, detail=f"concept not found: {uid}")


@app.get("/api/graph")
def get_graph() -> Dict[str, Any]:
    release = get_release()
    if release is None:
        raise HTTPException(status_code=404, detail="no release")
    try:
        return release.load_json("graph.json")
    except Exception:
        raise HTTPException(status_code=404, detail="graph not found")


# --- Chat (open, per-IP rate limit) -----------------------------------------
@app.post("/api/chat")
def chat_endpoint(payload: Dict[str, Any], request: Request) -> Any:
    message = payload.get("message")
    message = message.strip() if isinstance(message, str) else ""
    if not message:
        raise HTTPException(status_code=422, detail="message required")

    ip = client_ip(request)
    user = session_user(request)
    if REQUIRE_AUTH and not user:
        raise HTTPException(status_code=401, detail="auth_required")
    user_id = user or f"anon:{ip}"

    orch = get_orchestrator()
    release = get_release()
    release_id = release.release_id if release else "unknown"
    result = orch.process_query(user_id, ip, message, release_id,
                                    history=payload.get("history"))

    if isinstance(result, dict) and result.get("error"):
        status = result.get("status", 429)
        resp = JSONResponse(status_code=status, content=result)
        if isinstance(result.get("retry_after"), (int, float)):
            resp.headers["Retry-After"] = str(max(1, round(result["retry_after"])))
        return resp
    return result


# --- Google OIDC auth (base, not required for now) --------------------------
def _redirect_uri(request: Request) -> str:
    explicit = os.environ.get("GOOGLE_REDIRECT_URI")
    if explicit:
        return explicit
    return str(request.base_url).rstrip("/") + "/api/auth/google/callback"


@app.get("/api/auth/google/login")
def google_login(request: Request) -> Any:
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET):
        raise HTTPException(status_code=503, detail="google_auth_not_configured")
    state = oidc.generate_state()
    nonce = oidc.generate_nonce()
    verifier = oidc.generate_pkce_verifier()
    challenge = oidc.generate_pkce_challenge(verifier)
    _pending_oidc_put(state, nonce, verifier)
    url = oidc.build_authorization_url(
        GOOGLE_CLIENT_ID, _redirect_uri(request), state, nonce, challenge
    )
    resp = RedirectResponse(url)
    # The attempt is bound to this browser: without the cookie, someone else's
    # callback link would open another person's session (login CSRF).
    resp.set_cookie(
        OIDC_COOKIE, state, httponly=True, secure=True, samesite="lax",
        max_age=PENDING_OIDC_TTL_SECONDS, path="/api/auth/google",
    )
    return resp


@app.get("/api/auth/google/callback")
def google_callback(request: Request, code: str = "", state: str = "") -> Any:
    own_origin = request.cookies.get(OIDC_COOKIE, "")
    if not state or not secrets.compare_digest(own_origin.encode(), state.encode()):
        raise HTTPException(status_code=400, detail="invalid_state")
    pending = _pending_oidc_pop(state)
    if not pending:
        raise HTTPException(status_code=400, detail="invalid_state")
    try:
        tokens = oidc.exchange_code(
            code, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
            _redirect_uri(request), pending["verifier"],
        )
        claims = oidc.verify_signed_id_token(tokens["id_token"], GOOGLE_CLIENT_ID, pending["nonce"])
    except Exception as exc:
        # Only the type: the message may carry data from the exchange.
        log.warning("fallo el login con Google: %s", type(exc).__name__)
        raise HTTPException(status_code=401, detail="auth_failed") from exc
    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="auth_failed")
    sess = _sessions.create_session(user_id, ip_hash=client_ip(request))
    resp = RedirectResponse(FRONTEND_URL + "/chat")
    resp.set_cookie(
        "ikm_session", sess["session_id"],
        httponly=True, secure=True, samesite="none", max_age=14 * 24 * 3600,
    )
    resp.delete_cookie(OIDC_COOKIE, path="/api/auth/google", secure=True, httponly=True)
    return resp


@app.get("/api/auth/me")
def auth_me(request: Request) -> Dict[str, Any]:
    user = session_user(request)
    return {"authenticated": bool(user), "user_id": user}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response) -> Dict[str, Any]:
    sid = request.cookies.get("ikm_session")
    if sid:
        _sessions.revoke_session(sid)
    response.delete_cookie("ikm_session", secure=True, httponly=True, samesite="none")
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)