# v2_26 — Testing strategy: the suites as executable specifications

> `ikm/tests/*.py` (pytest) and `ikm/web/src/**/*.test.ts(x)` (Vitest).

---

## 1. What it is for

The tests are not decoration: they are the place where the design decisions are pinned so a future change cannot silently undo them. Every bug that was fixed in this project tends to leave a test behind.

Two suites:

- **Backend (pytest)**: contracts, content stages, release, verifier, LLM adapter, chat, service.
- **Frontend (Vitest)**: pure graph/search/exploration logic and route smoke tests.

---

## 2. When it runs

```powershell
# Backend
py -m pytest ikm/tests -q

# Frontend
cd ikm/web
npm test
```

`test_integration.py` runs the full release build against the real vault, so it is slower and environment-dependent than the rest.

---

## 3. How it is resolved

### 3.1 Backend inventory

Counts are `def test_` functions per file (each can have several assertions):

| Suite | Tests | What it pins |
|---|---|---|
| `test_l0_contracts.py` | 22 | contract round-trips, uid rules, config hash, generated schemas |
| `test_contracts.py` | 6 | additional contract validation |
| `test_l1_content.py` | 18 | C0 inventory and C1 parse behavior |
| `test_pipeline.py` | 5 | stage rules, cache, vault read-only, run log |
| `test_identity.py` | 4 | uid assignment, path reuse, rename detection, ambiguity |
| `test_graph.py` | 5 | wikilink resolution, cross-area, broken links |
| `test_relations_dedup.py` | 7 | reciprocal collapse, typed/explanation preservation |
| `test_release.py` | 4 | release loader: manifest, hashes, schema compatibility |
| `test_service.py` | 10 | service-level pieces (auth, limits, API helpers) |
| `test_verify.py` | 6 | verifier rules V1–V10 behaviors |
| `test_llm.py` | 5 | LLM adapter and prompt rendering |
| `test_chat.py` | 7 | orchestrator/chat behaviors |
| `test_integration.py` | 1 | end-to-end release build: manifest has concepts, relations, chunks, files |

Total: ~100 backend tests.

### 3.2 Frontend inventory

| Suite | Tests | What it pins |
|---|---|---|
| `search.test.ts` | 10 | normalization, tokenization, scoring, AND-soft, snippets |
| `graph.test.ts` | 9 | adjacency, neighbors, shortest path, subgraph, path edges |
| `chatBridge.test.ts` | 9 | entity linking, word boundaries, action priority, URLs |
| `wikilinks.test.ts` | 8 | parsing, target normalization, resolution, markdown conversion |
| `format.test.ts` | 7 | section keys, labels, area colors |
| `exploration.test.ts` | 6 | append/dedupe/cap, pruning, IndexedDB fallbacks |
| `forceLayout.test.ts` | 6 | heads, centroids, radii, deterministic initial positions |
| `obsidianGraph.test.ts` | 6 | hierarchy augmentation, degrees |
| `static-routes.test.tsx` | 3 | static pages render |
| `journey.test.tsx` | 1 | Journey empty state |

Total: ~65 frontend tests.

### 3.3 What the suites have in common

- **Pure functions first.** Graph math, search, wikilinks, exploration and layout are tested without a DOM or WebGL. The 2D/3D renderers are thin wrappers over those functions.
- **No network.** The backend tests use fixtures and local data; no LLM calls.
- **Regression-oriented.** The reciprocal dedup (913 → 472), the TS import generation, the vault-hash check: each fixed bug has a test.
- **Contracts round-trip.** Model → JSON → model, so serialization never loses fields silently.

### 3.4 Coverage gaps (honest list)

- `GraphCanvas` and `Graph3D` have no DOM/WebGL tests: the logic is tested, the rendering is not.
- `ikm/content/cli.py` has no dedicated tests (the `PYEOF` import bug that broke it is fixed, and CI now smoke-tests the import).
- `SessionManager` expiry/revocation and `CSRFValidator` have limited direct coverage.
- The orchestrator's concurrency release on degraded paths is regression-tested (the leak documented in `v2_21` is fixed).
- The eval golden set exists (`ikm/eval/chat.yml`, 12 cases; hard rules deterministic, recall@8 pending verified chunk ids).

---

## 4. Why this way and not another

**Why test pure functions instead of components?** Rendering tests with WebGL are slow, flaky and hard to assert. The valuable logic (graph, search, layout) is pure and fully testable. The UI is verified manually and with a few route smoke tests.

**Why an integration test on the real vault?** Because fixtures cannot reproduce the real irregularities: nested zones, variant headings, empty sections. The real run is the proof that the pipeline handles the actual vault.

**Why no mocks of the LLM in backend tests?** The adapter is tested at its boundaries; the orchestrator can be exercised with a fake adapter. Actual model calls are non-deterministic and costly and belong to the evaluation, not the unit suite.

**Why keep counts modest?** Each test pins a behavior that matters. Volume is not the goal; regression protection is. (At the hardening pass: 124 backend + 67 frontend tests, all green.)

---

## 5. Pseudocode

```text
pytest ikm/tests:
    contracts: model -> json -> model equals original; ids valid; config hash changes
    content:   C0 classifies all private; C1 zones by specificity; sections normalised
    pipeline:  cache hit skips; vault change aborts; run log records
    identity:  same path keeps uid; rename by hash/title; ambiguous aborts
    graph:     [[Note#H]] resolves to Note; broken link reported; cross_area computed
    dedup:     A->B + B->A collapse to one, typed and quoted preserved
    release:   hash mismatch refuses; schema unsupported refuses
    verify:    fake source removed; documented without source downgraded
    chat:      limits order; degraded without LLM; provenance shape
    integration: release_build() -> manifest with counts > 0 and files

vitest:
    pure lib functions with fixed inputs
    route smoke: static pages render without crashing
```

---

## 6. Annotated real code

The integration test is short and honest about its dependency:

```python
# ikm/tests/test_integration.py
def test_release_build_end_to_end():
    """Verifica que release_build produce un manifest valido."""
    # Usar el vault real (ya existe)
    manifest = release_build()
    assert manifest is not None
    assert "release_id" in manifest
    assert manifest["counts"]["concepts"] > 0
    assert manifest["counts"]["relations"] > 0
    assert manifest["counts"]["chunks"] > 0
    assert len(manifest["files"]) > 0
```

It asserts the shape and non-emptiness, not exact numbers: the vault is allowed to grow.

The dedup regression lives in `test_relations_dedup.py`: the same pair in both directions must produce one relation, preserving a typed relation and its quoted explanation.

---

## 7. Edge cases and failure modes

- **`test_integration` is not hermetic**: it needs the real vault at the configured path and writes to the workdir. On another machine it may fail for environmental reasons.
- **Test order dependence**: the integration test mutates `workdir/`; unit tests do not.
- **No Windows/Linux matrix**: most development runs on the author's Windows machine, but CI (`.github/workflows/ci.yml`, job `test-v2`) now runs the v2 backend suite, import smoke tests, and the frontend suite/build on Ubuntu.
- **The suite was red, now green (verified)**: the 12 `test_l1_content.py` failures came from the missing `ikm/fixtures/vault` (restored in the hardening pass) and the stray `PYEOF` line in `ikm/content/cli.py` (removed). Backend suite: 124 passed (integration excluded).
- **Flaky potential**: anything touching IndexedDB in the browser tests depends on the jsdom/fake implementation.

---

## 8. How to verify it yourself

```powershell
# Backend
py -m pytest ikm/tests -q

# Frontend
cd ikm/web; npm test

# One suite at a time
py -m pytest ikm/tests/test_relations_dedup.py -q
```

---

## 9. What this means for the product

**What it protects:** the decisions. The tests encode "the vault is read-only", "relations are real", "the release is hashed", "the verifier strips unsupported claims".

**What to watch when changing it:**
- Every bug fix gets a test.
- When a test fails after a change, first ask whether the test or the design is right.
- Add a CLI smoke test: it would have caught a module that does not import.

**Known limits:**
- Rendering is untested.
- The CLI, sessions/CSRF and degraded-path concurrency leaks lack coverage.
- No CI matrix across operating systems.
