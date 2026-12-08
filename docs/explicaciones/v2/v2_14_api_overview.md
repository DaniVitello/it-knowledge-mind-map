# v2_14 — API overview: the service plane

> `ikm/api/main.py` (FastAPI application) and how the modules under `ikm/api/`
> fit together.

---

## 1. What it is for

The content plane produces a release; the service plane answers questions
about it. The API is a small FastAPI application with two responsibilities:

1. **Serve release data** (read-only JSON endpoints).
2. **Run the chatbot** (retrieval + verification + optional LLM).

It is deliberately not the only way to consume the release: the static site
works without it. The API adds the chat and convenient endpoints.

---

## 2. When it runs

Started as a process (locally with uvicorn, or deployed), it lazily loads a
release and an orchestrator on first use:

```powershell
py -m uvicorn ikm.api.main:app --port 8000
```

The frontend calls it only for chat; everything else can come from the static
release.

---

## 3. How it is resolved

### 3.1 Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | status, release id, LLM availability, auth configuration |
| GET | `/api/release` | release id + manifest |
| GET | `/api/concepts/{uid}` | one concept file |
| GET | `/api/graph` | graph.json |
| POST | `/api/chat` | the chat pipeline |
| GET | `/api/auth/google/login` | starts OIDC (503 if not configured) |
| GET | `/api/auth/google/callback` | completes OIDC, sets the cookie |
| GET | `/api/auth/me` | whether the request has a session |
| POST | `/api/auth/logout` | revokes the session |

### 3.2 Lazy singletons

```python
_config = None
_release = None
_orchestrator = None
_sessions = SessionManager(SESSION_SECRET)
_pending_oidc = {}

def get_release():
    global _release
    if _release is None:
        ... try to load manifest or the latest release ...
    return _release
```

Why lazy: the server must start even if no release exists yet (then `/health`
reports `release_id: null`), and loading a release is expensive enough to do
once. The same for the orchestrator, which needs the release and the LLM
adapter.

`get_release` supports two layouts: `IKM_RELEASE_DIR` pointing directly at a
release (a `manifest.json` at the root), or a directory containing
`<release_id>/` subfolders (it picks the last one sorted, i.e. the newest by
name).

### 3.2.1 Release discovery pseudocode

```text
get_release():
    if cached: return cached
    if IKM_RELEASE_DIR/manifest.json exists:
        rid = read(manifest).release_id
        cached = cargar_release(rid, IKM_RELEASE_DIR)
    if not cached:
        releases = list subdirs with manifest.json, sorted
        if releases: cached = cargar_release(last, dir/last)
    return cached        # may still be None
```

### 3.3 Configuration by environment

```python
CORS_ORIGINS = os.environ.get("IKM_CORS_ORIGINS", _DEFAULT_ORIGINS).split(",")
REQUIRE_AUTH = os.environ.get("IKM_REQUIRE_AUTH", "0") == "1"
RELEASES_DIR = Path(os.environ.get("IKM_RELEASE_DIR", r"C:/Users/DGVit/..."))
FRONTEND_URL = os.environ.get("IKM_FRONTEND_URL", "https://it-knowledge-map-v2.netlify.app")
GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET
SESSION_SECRET = os.environ.get("IKM_SESSION_SECRET", secrets.token_urlsafe(32))
```

Everything has a default so the server runs with zero configuration on the
author's machine, and every value can be overridden in deployment.

### 3.4 Identity of the caller

```python
def client_ip(request):
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

def session_user(request):
    sid = request.cookies.get("ikm_session")
    if not sid:
        return None
    return _sessions.obtener_usuario(sid)
```

`X-Forwarded-For` is trusted when present: behind a proxy (Netlify, Render,
Cloudflare) the direct peer is the proxy, not the client. This is only safe if
the deployment strips client-supplied XFF headers at the edge; otherwise a
client can spoof its IP. Worth knowing for abuse limits.

### 3.5 The chat endpoint

```python
@app.post("/api/chat")
def chat_endpoint(payload, request):
    message = (payload.get("message") or "").strip()
    if not message:
        raise HTTPException(422, "message required")

    ip = client_ip(request)
    user = session_user(request)
    if REQUIRE_AUTH and not user:
        raise HTTPException(401, "auth_required")
    user_id = user or f"anon:{ip}"

    result = orch.procesar_consulta(user_id, ip, message, release_id)

    if isinstance(result, dict) and result.get("error"):
        resp = JSONResponse(status_code=result.get("status", 429), content=result)
        if result.get("retry_after") is not None:
            resp.headers["Retry-After"] = str(result["retry_after"])
        return resp
    return result
```

The endpoint is thin: validation, identity, delegation, HTTP mapping. The logic
lives in the orchestrator (`v2_21`).

### 3.6 Auth endpoints

`/api/auth/google/login` generates `state`, `nonce` and PKCE verifier/challenge,
remembers them in `_pending_oidc[state]`, and redirects to Google.
`/callback` validates the state, exchanges the code, verifies the ID token,
creates a session and sets the cookie:

```python
resp.set_cookie("ikm_session", sess["session_id"],
                httponly=True, secure=True, samesite="none", max_age=14 * 24 * 3600)
```

`SameSite=None` is required for a cross-site frontend (Netlify) calling the API
(Render/HF). It only works over HTTPS.

---

## 4. Why this way and not another

**Why is the chat open by default (`IKM_REQUIRE_AUTH=0`)?** To be usable as a demo without a login wall, while the auth machinery is already in place to turn on. The rate limits are the protection while auth is optional.

**Why lazy singletons instead of app startup hooks?** Simplicity: the server can start without a release, report its state honestly in `/health`, and recover if a release appears later. It also keeps tests able to construct the app without side effects.

**Why a thin endpoint?** So the pipeline is testable without HTTP. The orchestrator is a plain class; FastAPI is only the transport.

**Why keep the static site separate?** Availability: if the API is down, the site still works. `FailClosed` (503) only affects chat.

---

## 5. Pseudocode

```text
POST /api/chat(payload, request):
    message = trim(payload.message)
    if empty: 422
    ip = first X-Forwarded-For or socket peer
    user = session cookie -> SessionManager.obtener_usuario
    if REQUIRE_AUTH and not user: 401
    identity = user or "anon:" + ip

    orchestrator = get_orchestrator()   # lazy: release + limits + adapter
    result = orchestrator.procesar_consulta(identity, ip, message, release_id)

    if result.error:
        HTTP status = result.status (default 429)
        header Retry-After = result.retry_after if present
    return result
```

---

## 6. Annotated real code

The default that keeps the demo open:

```python
# ikm/api/main.py
REQUIRE_AUTH = os.environ.get("IKM_REQUIRE_AUTH", "0") == "1"
```

The degraded-orchestrator decision: the LLM adapter is passed only if available,
so the orchestrator can degrade instead of crashing:

```python
llm_adapter=adapter if adapter.disponible else None,
```

The chat chunks load, tolerant of a missing file:

```python
try:
    chunks = release.load_json("chunks.json")
    ...
except Exception:
    orch.set_chunks([])
```

---

## 7. Edge cases and failure modes

- **No release**: data endpoints return 404; chat still answers with no context (the orchestrator handles an empty release).
- **`SESSION_SECRET` unset**: a random secret per process. Sessions survive a restart only if the env var is fixed.
- **Sessions in memory**: a restart logs everyone out; multiple instances do not share sessions.
- **`_pending_oidc` grows unbounded**: each login attempt adds an entry that is only removed on callback. A cleanup/expiry is missing.
- **X-Forwarded-For spoofing**: if the edge proxy does not sanitize it, IP-based limits can be bypassed.
- **CORS**: the default list includes localhost, the LAN dev host and the Netlify site. A new frontend origin needs an env update.
- **`SameSite=None` cookie**: useless without HTTPS; browsers reject it on plain HTTP.

---

## 8. How to verify it yourself

```powershell
# Start the API
py -m uvicorn ikm.api.main:app --port 8000

# In another terminal
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/release
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body '{"message":"que es HTTP?"}'
```

`/health` should show the release id and `llm_disponible` true/false depending
on the Groq key.

---

## 9. What this means for the product

**What it protects:** availability and honesty. The site does not depend on the API; the API reports what it actually has.

**What to watch when changing it:**
- Keep the endpoint thin; put logic in testable modules.
- Do not add authorization logic to the frontend; the API decides.
- When auth becomes mandatory, flip `IKM_REQUIRE_AUTH` and fix the cookie/CSRF flow first.

**Known limits:**
- In-memory sessions and pending OIDC state.
- IP-based identity when anonymous.
- Some endpoints duplicate static release data; the site may not need them.
