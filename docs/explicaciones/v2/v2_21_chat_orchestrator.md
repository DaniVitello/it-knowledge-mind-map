# v2_21 — Chat orchestrator: the L0–L11 request pipeline

> `ikm/api/chat/orchestrator.py`, `ikm/api/chat/scope.py`.

---

## 1. What it is for

This is where a user message becomes an answer. The orchestrator runs the full chat pipeline in a fixed order, so every request is checked the same way:

```
L0 auth (done by the endpoint)
L1 validation          length, non-empty
L2 cheap limits        interval, concurrency, hourly, IP
L3 scope               smalltalk / out / in_project / in_general_se / meta
L4 retrieval           entities + BM25 + graph expansion
L5 budget reservation  user/day, global/day, provider TPM
L6 prompt assembly     context + allowed uids + question
L7 model call          adapter (or degrade)
L8 verification        provenance and uid checks
L9 composition         (handled by verifier)
L10 accounting         real tokens, release concurrency
L11 response           ids, release id, limits, degraded flag
```

Analogy: an airport process for one passenger: document check, security, gate, flight, customs, baggage claim. Same order every time, each step can stop the journey.

---

## 2. When it runs

`POST /api/chat` calls `ChatOrchestrator.procesar_consulta(user_id, ip, message, release_id)`. The endpoint does HTTP; the orchestrator does logic.

---

## 3. How it is resolved

### 3.1 Scope classification (`scope.py`)

Before spending money, decide whether the question belongs.

- `SMALLTALK_TERMS` ("hola", "thanks", ...) count only if the question has ≤ 4 words.
- `meta` terms ("plataforma", "tour", "que es it knowledge map") → `meta`.
- If entity linking found project concepts → `in_project`.
- Else if any software/tech term appears → `in_general_se`.
- Else → `out`.

The term list is a union:

```python
SE_TERMS = SE_TERMS | OTHER_TERMS
```

So the classifier accepts software *and* every other area of the map (UX, product, AI, OS, networking...). That is intentional: the KB covers all ten areas, not only programming. In practice `out` means "no recognizable technical term at all".

The design says "deterministic first; in ambiguous cases the model declares `scope_verdict`". The current implementation is deterministic only.

### 3.2 The pipeline, step by step

```python
# L1
if len(message) > max_message_chars: return error(422)
message = message.strip()
if not message: return error(422)

# L2
try:
    self.quota.verificar_limites_baratos(user_id, ip, message)
except Exception as e:
    return error(str(e), 429, retry_after=e.detalle.get("retry_after"))

# L3
entidades = enlazar_entidades(message, self._get_conceptos())
scope = clasificar_alcance(message, entidades)
if scope == "smalltalk": return smalltalk_response()
if scope == "out":
    self.abuse.registrar_offtopic(user_id)
    return out_of_scope_response()

# L4
chunks_recuperados = buscar_bm25(message, self._chunks, top_k=20)
chunks_expandidos = expandir_por_grafo(entidades, self._get_relaciones(), self._chunks)

# L5
estimacion = self.budget.estimar_tokens(message, 2200)
try:
    reservation = self.budget.reservar_presupuesto(user_id, estimacion)
except Exception as e:
    return self._degraded_response(message, chunks_recuperados, str(e))

# L6
allowed_uids = entidades + [chunk.entity_uid for first 5]
contexto_str = self._armar_contexto(chunks_recuperados, chunks_expandidos)
prompt = render_p1(contexto_str, allowed_uids, "", message)

# L7
if self.llm is None: return degraded("no_llm")
try:
    llm_response = self.llm.chat_json([{"role": "user", "content": prompt}])
except Exception as e:
    self.budget.liberar_reserva(reservation)
    return degraded(str(e))

# L8
verified = verificar(llm_response, chunks_recuperados, self.release)

# L10
tokens_reales = llm_response.get("usage", {}).get("total_tokens", estimacion)
self.budget.contabilizar_uso_real(reservation, tokens_reales)
self.quota.release_concurrency(user_id)

# L11
verified["conversation_id"] = "stub"
verified["message_id"] = "stub"
verified["release_id"] = release_id
verified["degraded"] = False
return verified
```

### 3.3 Context assembly

```python
def _armar_contexto(self, chunks, expandidos):
    for ch in list(chunks[:10]) + list(expandidos[:5]):
        partes.append(f'<doc id="{cid}" class="{clase}">{texto}</doc>')
    return "\n".join(partes)
```

It builds exactly the `<doc>` format the prompt describes... but as documented in `v2_20`, `render_p1` never interpolates that string. The context is assembled and dropped.

### 3.4 Where the data comes from

- `_get_conceptos`: tries `concepts/index.json`; if absent (the release does not include it), builds `{uid, title, aliases}` from `graph.json` nodes.
- `_get_relaciones`: loads `relations.json` (list or `{relations: [...]}`).
- `_chunks`: injected by `main.py` from `chunks.json`.

### 3.5 Degraded responses

`_degraded_response` returns the first 5 retrieved passages truncated to 300 chars, labeled `documented` with no sources, `degraded: true` and a `degraded_reason`. It is the "retrieval without model" mode: less capable, not less honest about being degraded.

---

## 4. Why this way and not another

**Why this order?** Cheap and decisive checks first: a too-long message or a rate limit must not reach retrieval or the model. Scope comes before retrieval because an off-topic question should not spend a search. Budget comes before the model because you must not start what you cannot afford.

**Why deterministic scope?** Reproducible, free and explainable. A model-based scope would cost a call to decide whether to make a call.

**Why reserve before the call and account after?** Concurrency: two requests could pass a simple check and overspend. A reservation makes the decision atomic in-process; accounting charges the real cost.

**Why degrade instead of failing?** A user asking about the KB still gets the relevant passages when the model is down. The response says `degraded: true`; the site stays useful.

**Why verify after the model?** Because the model's output is untrusted: it can cite a chunk that was not retrieved or an action that does not exist. The verifier is the deterministic gate.

---

## 5. Pseudocode

```text
process(user, ip, message, release_id):
    if too long or empty: 422
    check_cheap_limits(user, ip, message) or 429(retry_after)
        # acquires concurrency slot
    entities = link_entities(message, concepts)
    scope = classify(message, entities)
    if smalltalk: return greeting
    if out: record_offtopic; return redirect

    lexical = bm25(message, chunks, 20)
    graph = expand_graph(entities, relations, chunks)

    estimate = len(message)/4 + 2200 + max_output
    reservation = reserve(user, estimate) or return degraded(lexical)

    context = render_docs(lexical[:10] + graph[:5])
    prompt = render_p1(context, allowed_uids, "", message)

    # Everything below runs inside try/finally (slot acquired above):
    if no llm: return degraded(lexical, "no_llm")
    try: answer = llm.chat_json(prompt)
    catch: release(reservation); return degraded(lexical, error)

    verified = verify(answer, lexical, release)

    account(reservation, answer.usage.total or estimate)
    return verified + {ids, release_id, degraded: false}
finally:
    release(reservation) if not accounted
    release_concurrency(user)
```

---

## 6. Annotated real code

The scope short-circuit before retrieval:

```python
# ikm/api/chat/orchestrator.py
if scope == "smalltalk":
    return self._smalltalk_response()
if scope == "out":
    self.abuse.registrar_offtopic(user_id)
    return self._out_of_scope_response()
```

The budget reservation:

```python
estimacion = self.budget.estimar_tokens(message, contexto_tokens)
try:
    reservation = self.budget.reservar_presupuesto(user_id, estimacion)
except Exception as e:
    return self._degraded_response(message, chunks_recuperados, str(e))
```

The release of the concurrency slot, in a `finally` covering every return
after the cheap limits (smalltalk, out-of-scope, budget, no-LLM, LLM error,
success):

```python
finally:
    if reservation is not None and not reservation.released:
        self.budget.liberar_reserva(reservation)
    self.quota.release_concurrency(user_id)
```

---

## 7. Edge cases and failure modes

- **Concurrency leak (fixed)**: the slot used to be released only on the success path, so every early return locked the user out (`user_concurrency = 1`) until restart. The request now runs in `try/finally`, and `verificar_limites_baratos` rolls the slot back if the hourly/IP check fails after the increment.
- **Context dropped (fixed)**: `render_p1` interpolates `contexto_str` now (see `v2_20`).
- **`meta` scope is not handled**: it falls through to retrieval like a normal question.
- **`_error_response(str(e))`**: the reason is the exception message, not the structured reason enum; the frontend gets `retry_after` only from `detalle`.
- **Reservation accounting**: charged with real tokens on success; released on the LLM-error path explicitly and on any other unaccounted path by the `finally` (including if `verificar` raises).
- **`verified["limits"] = self.quota and {} or {}`**: always `{}`; a leftover with no effect.
- **Conversation/message ids are `"stub"`**: nothing is persisted.
- **No history**: each request is independent; `historial` is empty in the prompt.
- **No `scope_verdict` from the model**: the design's ambiguous-zone fallback is not implemented.
- **Degraded answers labeled `documented` with no sources**: they bypass the verifier, so the label is not checked.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_chat.py -q

# Start the API and send three messages:
# 1) "hola"             -> smalltalk
# 2) "hola" again       -> smalltalk again (the concurrency slot is released in a finally)
# 3) "que es HTTP?"     -> in_project/general path
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/chat `
  -ContentType "application/json" -Body '{"message":"hola"}' -SkipHttpErrorCheck
```

---

## 9. What this means for the product

**What it protects:** cost and trust. Every answer is limited, scoped, verified and labeled.

**What to watch when changing it:**
- Always release concurrency in a `finally`.
- Pass the retrieved context to the model; otherwise the whole retrieval plane is decorative.
- Keep the order: cheap checks → scope → retrieval → budget → model → verify.
- Add the model-based `scope_verdict` only if the deterministic classifier proves insufficient.

**Known limits:**
- No conversation persistence or history.
- Scope is a keyword heuristic.
- Degraded responses are not verified.
