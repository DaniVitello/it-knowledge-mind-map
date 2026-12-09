# v2_16 — Auth: OIDC + PKCE, sessions and CSRF

> `ikm/api/auth/oidc.py`, `ikm/api/auth/sessions.py`,
> `ikm/api/auth/csrf.py`, wired in `ikm/api/main.py`.

---

## 1. What it is for

When the chat is open to the internet, you need to know who is asking, and you need to not hand out unlimited work. Auth provides:

- **who you are**: Google OIDC login,
- **a session**: a cookie that proves you logged in,
- **protection against CSRF**: a state-changing request must come from your own site,
- **storage rules**: the database never stores a raw cookie or a raw IP.

Today auth is **optional** (`IKM_REQUIRE_AUTH=0`): the chat is rate-limited per IP instead. The machinery is in place so requiring login is a flag, not a rewrite.

Analogy: a building with a reception desk (login), a badge (cookie), and a rule that only badges from this building open the doors (CSRF).

---

## 2. When it runs

```
GET /api/auth/google/login
    └─ generate state, nonce, PKCE verifier/challenge
    └─ remember them in memory keyed by state
    └─ 302 to Google

Google redirects to /api/auth/google/callback?code=...&state=...
    └─ validate state
    └─ exchange code for tokens (real HTTP)
    └─ verify ID token (signature/aud/nonce/email_verified)
    └─ create session, set cookie

POST /api/chat with cookie
    └─ sessions.obtener_usuario(cookie) ──► user_id or None
```

---

## 3. How it is resolved

### 3.1 OIDC with PKCE

**PKCE** (Proof Key for Code Exchange) protects the authorization code when the client is not a confidential client:

```python
def generar_pkce_verifier() -> str:
    return secrets.token_urlsafe(64)

def generar_pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
```

Google receives only the challenge (S256). The verifier stays in the backend. On callback, the verifier is sent with the code; Google checks `sha256(verifier) == challenge`. An intercepted code is useless without the verifier.

**State and nonce:**

- `state`: random value echoed back by Google; it ties the callback to the login attempt (CSRF on the redirect).
- `nonce`: embedded in the ID token; verifying it prevents replaying an old token.

The authorization URL includes `scope=openid email profile`, `access_type=offline` and `prompt=consent` (asking for a refresh token, which the backend currently does not store).

### 3.2 Two token verifiers (know which is real)

```python
def verificar_id_token_SOLO_TESTS(id_token, client_id, nonce):
    """SOLO TESTS — NUNCA usar en produccion. Valida solo la estructura."""
    # parses the JWT payload WITHOUT verifying the signature
```

```python
def verificar_id_token_real(id_token, client_id, nonce):
    """Verifica firma/aud/exp con google-auth (JWKS); fallback al tokeninfo de Google."""
    try:
        from google.oauth2 import id_token as gid
        from google.auth.transport import requests as grequests
        claims = gid.verify_oauth2_token(id_token, grequests.Request(), client_id)
    except ImportError:
        url = "https://oauth2.googleapis.com/tokeninfo?id_token=" + quote(id_token)
        claims = json.loads(urlopen(url).read())
        if claims.get("aud") != client_id:
            raise AuthError("aud_mismatch")
    if claims.get("nonce") != nonce: raise AuthError("nonce_mismatch")
    if str(claims.get("email_verified")).lower() not in ("true", "1"):
        raise AuthError("email_not_verified")
    return claims
```

`main.py` uses `verificar_id_token_real`. The stub — renamed
`verificar_id_token_SOLO_TESTS` in the hardening pass so its name cannot be
mistaken for a production verifier — exists for tests and must never be used
to authenticate a real request: it decodes the payload without checking the
signature, so anyone could forge a token.

### 3.3 Sessions

```python
class SessionManager:
    def __init__(self, secret_key, sliding_days=14, max_days=30):
        self._sessions = {}

    def _hash_session_id(self, session_id):
        return hashlib.sha256((session_id + self.secret_key).encode()).hexdigest()
```

- The cookie value is a random `token_urlsafe(32)`.
- The server stores the session under `sha256(session_id + secret)`, never the raw id. A memory/DB leak does not yield usable cookies.
- `validar_sesion`: rejects revoked, expired by sliding window, or expired by absolute max (30 days); otherwise renews the sliding expiry.
- `revocar_sesion` / `revocar_todas` mark sessions revoked.
- `obtener_usuario` returns `None` on any invalid state, which is what the endpoints use.

The two-level expiry is deliberate: sliding keeps active users logged in; the max lifetime bounds the damage of a stolen cookie.

### 3.4 CSRF

```python
class CSRFValidator:
    def validar_origin(self, origin): return origin in self.allowed_origins
    def validar_token(self, session_hash, token):
        return hmac.compare_digest(self._tokens.get(session_hash), token)
    def validar(self, origin, session_hash, token):
        if not self.validar_origin(origin): raise CSRFDeniedError
        if not self.validar_token(session_hash, token): raise CSRFDeniedError
```

Constant-time comparison avoids timing leaks. **However**: `CSRFValidator` is defined but not currently wired into the FastAPI endpoints. The `POST /api/auth/logout` and `POST /api/chat` do not check an Origin or a CSRF token. For the chat (open, no cookie auth) this is not exploitable today; it becomes important the moment the session cookie is trusted for state changes.

### 3.5 What is stored (design intent)

Per the design: `sub`, email, `email_verified`, dates, status. Not name, not photo, not Google tokens. The `User` contract in `contracts/service.py` reflects that, and `Session.id_hash` reflects the hashed-cookie rule.

---

## 4. Why this way and not another

**Why PKCE for a backend-managed flow?** The backend holds the client secret, but PKCE still protects the code interception path (logs, referrers, proxies). It is cheap and recommended by Google.

**Why hash the session id in storage?** So a database dump does not hand out sessions. Same idea as password hashing, applied to cookies.

**Why sliding + absolute expiry?** Usability (active users stay) and safety (a stolen cookie dies within 30 days).

**Why is auth optional now?** So the demo is usable immediately; rate limits per IP are the current guard. The flag makes the transition explicit.

**Why not store Google tokens?** The API does not call Google on behalf of the user. Storing them would add risk with no benefit.

---

## 5. Pseudocode

```text
login:
    state = random(); nonce = random()
    verifier = random(); challenge = base64url(sha256(verifier))
    pending[state] = {nonce, verifier, created_at}   # TTL 600s; pruned on access
    redirect google(authorization_url, client_id, redirect_uri,
                    scope="openid email profile", state, nonce, challenge, S256)

callback(code, state):
    pending_entry = pending.pop(state)
    if not pending_entry: reject
    tokens = POST google/token {code, client_id, secret, redirect_uri, verifier}
    claims = verificar_id_token_real(tokens.id_token, client_id, pending_entry.nonce)
        # signature via google-auth JWKS, aud, exp, nonce, email_verified
    user_id = look_up_or_create(claims.sub)   # by sub, never email
    session = sessions.create(user_id, ip_hash)
    cookie = session.id; store only hash(cookie + secret)
    set_cookie(HttpOnly, Secure, SameSite=None, 14 days)

request_with_cookie:
    user = sessions.user_of(cookie)   # None if invalid/expired/revoked
```

---

## 6. Annotated real code

The cookie rule in the session store:

```python
# ikm/api/auth/sessions.py
def _hash_session_id(self, session_id: str) -> str:
    return hashlib.sha256((session_id + self.secret_key).encode("utf-8")).hexdigest()
```

The two expiries:

```python
if now > max_expires:
    raise SessionExpiredError("session_expired", detalle={"motivo": "max lifetime exceeded"})
if now > expires:
    raise SessionExpiredError("session_expired", detalle={"motivo": "sliding expiry"})
session["expires_at"] = (now + timedelta(days=self.sliding_days)).isoformat()
```

The cookie attributes in the endpoint:

```python
# ikm/api/main.py
resp.set_cookie("ikm_session", sess["session_id"],
                httponly=True, secure=True, samesite="none", max_age=14 * 24 * 3600)
```

The honest stub warning:

```python
# ikm/api/auth/oidc.py
def verificar_id_token_SOLO_TESTS(...):
    """SOLO TESTS — NUNCA usar en produccion. ... El unico camino de
    produccion es verificar_id_token_real (google-auth/JWKS o tokeninfo)."""
```

---

## 7. Edge cases and failure modes

- **In-memory sessions**: restart logs everyone out; multiple API instances do not share sessions. Postgres is the designed fix.
- **`_pending_oidc` entries expire after 600s** and are pruned on every
  put/pop access (they used to accumulate forever).
- **`buscar_o_crear_usuario` is a stub**: a deterministic `u_<hash(sub)>`, no database.
- **`csrf.py` not wired**: no Origin/token check on state-changing endpoints yet.
- **`SameSite=None` + `Secure`**: the browser drops the cookie over plain HTTP; production needs HTTPS.
- **`google-auth` not installed**: falls back to Google's tokeninfo endpoint (a network call per login).
- **`verificar_id_token_SOLO_TESTS` (stub) used by mistake**: would accept forged tokens. Only `..._real` is safe; the stub's name now says so.
- **`SESSION_SECRET` random per process**: cookies from a previous process are invalid after restart.
- **X-Forwarded-For**: only trusted when `IKM_TRUST_PROXY=1` (set on the
  deployed edge, which sanitizes it); otherwise the socket peer is used, so a
  direct client cannot spoof its IP to dodge per-IP limits.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_service.py -q

# Check that the API reports auth configuration
Invoke-RestMethod http://127.0.0.1:8000/health | Select-Object auth_configured, require_auth
```

Without `GOOGLE_CLIENT_ID`/`SECRET`, `/api/auth/google/login` returns 503
`google_auth_not_configured`; `/api/auth/me` returns `authenticated: false`.

---

## 9. What this means for the product

**What it protects:** identity and abuse limits once the chatbot is public. Even today, the hashing rules protect users if a database ever exists.

**What to watch when changing it:**
- Never use the stub verifier in a real path.
- Wire CSRF before trusting the cookie for state changes.
- Move sessions to a shared store before running more than one instance.

**Known limits:**
- Sessions and pending logins are in memory.
- CSRF is implemented but unused.
- Account creation is a stub.
