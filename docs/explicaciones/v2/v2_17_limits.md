# v2_17 — Limits: keeping the chatbot cheap, fair and hard to abuse

> `ikm/api/limits/quotas.py`, `ikm/api/limits/budget.py`,
> `ikm/api/limits/abuse.py`.

---

## 1. What it is for

An open chatbot with a paid model behind it is an invitation to spend money. The limits layer answers three different questions, in increasing cost order:

1. **Cheap limits** (before doing anything): is the message too long? Too soon after the last one? Too many concurrent requests? Too many this hour from this user or IP?
2. **Budgets** (before calling the model): does this user have tokens left today? Does the deployment? Is the provider's per-minute capacity available?
3. **Abuse control**: is this a new account? Are they spamming off-topic questions? Should the whole chatbot be switched off?

Analogy: a club with a doorman (length/interval), a cashier with a daily tab (budget), and a manager who can close the bar (global switch).

---

## 2. When it runs

Inside the chat orchestrator, in order:

```
request
  └─ quotas: length, interval, concurrency, hourly user, hourly IP   (cheap)
      └─ retrieval (BM25 + graph)                                     (medium)
          └─ budget: reserve user/global/provider tokens              (before the model)
              └─ LLM call
                  └─ budget: account real tokens / release on error
                      └─ abuse: record offtopic, new-account factor
```

The exact order in the orchestrator is documented in `v2_21`.

---

## 3. How it is resolved

### 3.1 `QuotaManager` (cheap limits)

In-memory state:

```python
self._user_last_request: Dict[str, float]      # monotonic timestamp
self._user_concurrency: Dict[str, int]
self._ip_requests: Dict[str, List[float]]       # sliding 1h window
self._user_requests_hour: Dict[str, List[float]]
```

- `check_length`: `len(message) > max_message_chars` (800) → error.
- `check_interval`: less than `min_interval_seconds` (4) since the last request → error with `retry_after`.
- `check_concurrency`: at most `user_concurrency` (1) in flight; `release_concurrency` must be called after the request.
- `check_hourly` / `check_ip`: sliding one-hour windows (20 per user, 120 per IP). The window is pruned on each check.

Using `time.monotonic()` instead of wall clock is deliberate: it cannot jump backwards when the system clock adjusts.

### 3.2 `BudgetManager` (tokens)

```python
def estimar_tokens(self, message, contexto_tokens=2200):
    input_tokens = len(message) // 4 + contexto_tokens
    output_tokens = self.config.max_output_tokens
    return input_tokens + output_tokens
```

The estimate is intentionally pessimistic: ~4 chars per token for the message, the full retrieval context budget, plus the maximum output. Better to reserve too much than to overspend.

`reservar_presupuesto` checks:

- user/day: `used + estimate > user_tokens_per_day` (40 000) → `user_budget_exceeded`.
- global/day: `used + estimate > int(global_tokens_per_day_ratio * global_tokens_per_day)` → `global_budget_exceeded`. Both factors are explicit `LimitsConfig` fields (defaults 0.8 × 100000); the base is an estimate to calibrate against the real provider plan.
- provider TPM: real tokens accounted in the last 60s + estimate over `provider_tokens_per_minute × (1 − provider_tpm_margin)` → `provider_tpm_exceeded`.

If accepted, it returns a reservation. After the call:

- `contabilizar_uso_real(reservation, real_tokens)` adds the actual usage to the user and global counters;
- `liberar_reserva` drops it if the call failed.

Why reserve before and account after? Because you must not start an expensive call you cannot afford, and you must charge what it actually cost, not what you guessed.

### 3.3 `AbuseTracker`

- Events: `{user_id, ip_hash, kind, created_at}` in memory.
- New accounts: a registered account is "new" for 24 h and gets a `0.5` factor (half quota).
- Off-topic: counted per user per day; `>= offtopic_per_day` (2) marks the limit as exceeded.
- Global switch: a boolean that can disable the chatbot entirely.

---

## 4. Why this way and not another

**Why check cheap things first?** Because the expensive step (the model) must never run for a request that will be rejected. Length and interval are O(1).

**Why count per user *and* per IP?** A user can create accounts; an IP can be shared. Neither is trusted alone. The design says IP limits are complementary, never the only control.

**Why reserve then account?** Concurrency means two requests could both pass a "check" and then overspend. A reservation serializes the decision (in a single process).

**Why in-memory?** Simplicity for a single instance. The design calls for Postgres with atomic updates at scale; the code is structured so that swapping the store is a contained change.

**Why degrade rather than always reject?** If the model is unavailable or the budget is spent, the orchestrator can still answer from retrieval (`DegradeResponse`) instead of failing. Limits decide *when* to degrade.

---

## 5. Pseudocode

```text
check_cheap(user, ip, message):
    if len(message) > 800: reject(message_too_long)
    if now - last[user] < 4s: reject(min_interval, retry_after)
    last[user] = now
    if concurrent[user] >= 1: reject(user_concurrency)
    concurrent[user] += 1
    prune hourly[user]; if count >= 20: reject(user_requests_per_hour)
    hourly[user].append(now)
    prune ip[ip]; if count >= 120: reject(ip_requests_per_hour)
    ip[ip].append(now)

reserve(user, estimate):
    if user_today[user] + estimate > 40000: reject(user_budget)
    if global_today + estimate > ratio * cap: reject(global_budget)
    if tokens_last_minute + estimate > tpm_cap * (1 - margin): reject(provider_tpm, retry_after=60)
    return Reservation(user, estimate)

account(reservation, real):
    user_today[today] += real
    global_today[today] += real
    provider_window.append(now)
```

---

## 6. Annotated real code

Sliding window pruning, the core of the hourly limits:

```python
# ikm/api/limits/quotas.py
now = time.monotonic()
window = self._user_requests_hour.setdefault(user_id, [])
cutoff = now - 3600
window[:] = [t for t in window if t > cutoff]
if len(window) >= self.config.user_requests_per_hour:
    raise RateLimitError("user_requests_per_hour", etapa="limits",
                         detalle={"retry_after": 3600 - (now - window[0])})
window.append(now)
```

`window[:]` mutates the list in place, keeping the reference stored in the dict valid.

The pessimistic estimate:

```python
# ikm/api/limits/budget.py
input_tokens = len(message) // 4 + contexto_tokens
output_tokens = self.config.max_output_tokens
```

The global cap, with both factors explicit in config (the `100000` used to be
a bare placeholder literal; it is now the documented `global_tokens_per_day`
default):

```python
global_limit = int(self.config.global_tokens_per_day_ratio
                   * self.config.global_tokens_per_day)
```

---

## 7. Edge cases and failure modes

- **Global concurrency is not enforced**: `LimitsConfig.global_concurrency` exists, but `QuotaManager` only tracks per-user concurrency.
- **Provider TPM counts real tokens** accounted in the last 60s against `provider_tokens_per_minute` (default 30000, margin 20%). Both numbers are estimates to calibrate against the real provider plan.
- **Global budget cap**: `ratio × global_tokens_per_day`, both explicit config fields. The base default (100000) is still an estimate, not the provider's verified allowance.
- **State is per process**: restart resets every counter; two instances do not share quotas.
- **Concurrency slot**: released in a `finally` in the orchestrator, and rolled back inside `verificar_limites_baratos` if the hourly/IP check fails after the increment.
- **Dicts grow**: user/IP keys are never evicted; fine for a small demo, not for millions of IPs.
- **Clock**: monotonic for windows (good); `datetime.now` for daily buckets (a clock jump could misbucket a day).
- **New-account factor**: only applies if `registrar_cuenta_nueva` was called; auth does not call it yet.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_service.py ikm/tests/test_chat.py -q

# Send two chat requests faster than 4 seconds and expect a 429
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body '{"message":"hola"}' -SkipHttpErrorCheck
```

The second response should carry a `reason` and a `Retry-After` header.

---

## 9. What this means for the product

**What it protects:** the wallet and the service. Without limits, one script can burn the month's budget in minutes.

**What to watch when changing it:**
- Keep cheap checks before retrieval and budget checks before the model.
- Always release concurrency and reservations on failure.
- Move counters to a shared store before scaling to multiple instances.

**Known limits:**
- In-memory only.
- Global concurrency is not enforced; provider TPM is token-based but its cap is a calibrated estimate.
- Some counters never expire.
