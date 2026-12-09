# v1_02 — Sources and research: from question to raw material

> `it-concept-map/sources/backend.py`, `sources/notebook.py`,
> `research/research.py`.

---

## 1. What it is for

Research is the phase that gathers material for a concept. It has three parts:

- **the interface** (`ResearchBackend`): `research(concept, context)` and `cleanup()`. The pipeline never imports NotebookLM directly; it talks to this contract.
- **two implementations**: `FakeBackend` (deterministic, no network, for tests) and `NotebookLMBackend` (the real adapter over `notebooklm-py`).
- **the phase** (`ResearchPhase`): builds the questions, calls the backend, persists `sources.json` and `raw_research.json`, updates the state machine.

Analogy: the interface is the library's request form, the fake backend is a rehearsal library, NotebookLM is the real library, and the phase is the librarian who files the returned pages.

---

## 2. When it runs

```
runner
  └─ ResearchPhase.run(concept)
      ├─ load state, transition to researching
      ├─ backend.research(...)  (Fake or NotebookLM)
      ├─ persist sources.json + raw_research.json
      └─ transition to researched
```

---

## 3. How it is resolved

### 3.1 The contract

`ResearchRequest` carries the concept id/title/area/volatility, the question
plan (groups `a` = stable foundation, `b` = modern practice, `c` = relations/use
cases), the sources to upload, manual notes, and strategy parameters
(freshness window, minimum sources, coverage threshold).
`ResearchResult` carries the answers (each with traceable `claims`), the
sources, failed sources, coverage flags and provider.

### 3.2 The FakeBackend

Deterministic by construction:

- no credentials, no network;
- canned answers per question group, or fixtures from `<concept_id>.json`;
- sequential ids (`fake-nb-1`, `src-1`...);
- records every call (`was_called`, `calls_of`) so tests can assert behavior;
- optional `latency_ms` to exercise timeouts and backoff.

This is what allows the whole pipeline to be tested without NotebookLM.

### 3.3 The NotebookLMBackend

- Lazy import of `notebooklm`; a missing package is a clear `BackendConfigError`.
- One async client per research run (`from_storage()` with an auth file).
- **Mandatory timeouts** per operation (`asyncio.wait_for`): create 30 s, add
  source 60 s, ask 120 s, delete 30 s.
- **Typed errors**: `BackendTimeout`, `BackendAuthError`, `BackendNetworkError`,
  `BackendRateLimitError`, `BackendNotFoundError`, `BackendConfigError`,
  `BackendCircuitOpenError`. `_map_library_error` translates the library's
  exceptions, checking the most specific first.
- **Retry only transient errors** with backoff `[2, 4, 8]`
  (`_retry_op`); auth/config/not-found fail immediately.
- **Circuit breaker**: 3 consecutive network failures → fail fast until the
  process restarts.
- **Semaphore** limiting concurrent notebooks (default 2).
- **Account rotation**: multiple auth files; a rate-limited account moves to the next.
- **Notebook hygiene**: reuse a previous notebook (`notebook_id.txt`), guard
  against the ~100-notebook account cap (stops at 90), register in
  `notebooks.json`, best-effort delete after research, `cleanup()` retries pending deletes.

### 3.4 The phase

```python
questions = self._questions(concept)      # 3 questions a1/b1/c1, key ideas injected in a1
plan = self._build_research_plan(concept)  # dimensions, relation questions, queries, requirements
request = {"questions": questions, "sources": concept.seed_urls, "delete_notebook_after": False}
res = await self.backend.research(concept, request)
```

Then it:

- scores each source locally (`_evaluate_source`: authority from level,
  relevance from covered dimensions, currentness from a date, context fit from
  preferred domain/seed),
- persists `sources.json` (validated against the artifact schema) and the
  metadata of each source under `sources_raw/<source_id>.txt`,
- detects gaps against `source_requirements` (level 1/2 count, context sources)
  and records them,
- persists `raw_research.json` (validated),
- transitions to `researched`.

Idempotency: if the state is already researched (or further) and
`raw_research.json` exists, it returns the cached result instead of researching
again.

---

## 4. Why this way and not another

**Why a provider interface?** So research, synthesis and validation depend on a
contract, not on NotebookLM. Tests use the fake; production uses the real one;
swapping providers touches one file.

**Why a fake backend instead of mocking?** A real in-memory implementation
exercises the same protocol, produces realistic artifacts, and records calls
for assertions. Mocks would test the mock, not the pipeline.

**Why mandatory timeouts?** A network call without a timeout is a hang
waiting to happen. The spec treats it as a bug.

**Why retry only transient errors?** Retrying an auth failure just hammers the
service. The error taxonomy decides what is retryable.

**Why clean up notebooks?** Each notebook consumes an account slot (~100 cap).
Leaked notebooks eventually block all research. Cleanup is best-effort and
idempotent because it must never break the main flow.

**Why persist raw answers + sources?** They are the evidence for synthesis and validation. Losing them would force expensive re-research.

---

## 5. Pseudocode

```text
ResearchPhase.run(concept):
    state = load or new
    if state in (researched..completed) and raw_research.json exists and not force:
        return cached result

    transition(state, researching)   # if stuck in researching: failed -> researching

    questions = [a1: what is it, b1: how it works in area, c1: current state & relations]
    plan = build_plan(concept)        # dimensions, connection questions, queries
    write research_plan.json

    try:
        result = backend.research(concept, {questions, seed sources, keep notebook})
    catch BackendError:
        transition(state, failed); record failed_phase/reason; save; raise

    for source in result.sources:
        source.evaluation = evaluate(source, plan)

    validate(sources_payload, "sources"); atomic_write(sources.json)
    for source: write sources_raw/<id>.txt (metadata)

    gaps = requirement checks
    validate(raw_payload, "raw_research"); atomic_write(raw_research.json)
    transition(state, researched); save
```

---

## 6. Annotated real code

The contract that the pipeline depends on:

```python
# sources/backend.py
@runtime_checkable
class ResearchBackend(Protocol):
    async def research(self, concept: ConceptMeta,
                       context: Mapping[str, Any] | ResearchRequest | None = None) -> ResearchResult: ...
    async def cleanup(self) -> None: ...
```

Retry only transient errors:

```python
# sources/notebook.py
except BaseException as exc:
    if not isinstance(exc, Exception):
        raise
    if not isinstance(exc, retryable):
        raise
    ...
    await self._sleep(delay)
```

The local source score (no network, explainable):

```python
# research/research.py
authority = max(1, 6 - int(level))      # level 1 -> 5, level 4 -> 2
relevance = min(5, max(1, len(covers) + 1))
currentness = 4 if pub else 2
context_fit = 2 + (2 if preferred_domain else 0) + (1 if seed else 0)
```

---

## 7. Edge cases and failure modes

- **notebooklm-py not installed**: config error; use the fake backend.
- **auth file missing**: `BackendAuthError` before any concept is processed (fail-fast).
- **quota exhausted**: rate-limit error; rotate account or wait.
- **notebook cap near 100**: research refuses to create more and asks for cleanup.
- **source upload fails**: recorded in `failed_sources`, the rest continues.
- **notebook delete fails**: tracked in `_pending`, retried by `cleanup()`.
- **process killed mid-research**: state stays `researching`; the next run moves it to `failed` and restarts.
- **stale cache**: research is reused regardless of freshness here; the runner has a freshness check based on `researched_at`.
- **`sources_raw` files contain only metadata** (URL, title, hash), not the source text.

---

## 8. How to verify it yourself

```powershell
cd it-concept-map
py -m pytest test/test_sources.py -q

# Force the fake backend
$env:BACKEND_PROVIDER="fake"
py -m pytest test/test_pipeline.py -q
```

---

## 9. What this means for the product

**What it protects:** the pipeline can be developed and tested offline, and real notebooks do not leak.

**What to watch when changing it:**
- Keep timeouts on every network call.
- Keep the error taxonomy → retryable mapping correct.
- Never skip cleanup.

**Known limits:**
- NotebookLM is a single provider.
- Research questions are generic (3 per concept), not tailored per area beyond the title.
- The real backend depends on cookies/auth files that expire.
