# HANDOFF SPEC — IT Knowledge Map v2 hardening

> **Audience:** a coding agent with no prior context of this repository.
> **Purpose:** execute the planned fixes by reading *only this document* and the
> files it names. Do not explore the rest of the project.
> **Author of the spec:** the documentation pass that produced
> `docs/explicaciones/v2/` (you may consult those docs only if a step says so).

---

## 0. How to use this document (token discipline)

1. Read this document completely once.
2. For each step, open **only** the files listed in that step.
3. Never read: the Obsidian vault (`IT-Mind-Map/`), `ikm/workdir/`,
   `ikm/releases/`, `node_modules/`, `.venv/`, `__pycache__/`, generated JSON,
   or the whole `ikm/` tree.
4. When you need a symbol, use `grep`/`Select-String` on the file instead of
   reading entire large files.
5. Run only the commands in each step. Do not run full-project scans.
6. If a step's reproduction does not match this document, stop and report
   instead of improvising.

Estimated cost: this document (~8k tokens) + ~10 small files. That is far
cheaper than loading the repository.

---

## 1. System orientation (theory you need)

### 1.1 What the product is

IT Knowledge Map turns a private Obsidian vault (`IT-Mind-Map/`, ~255 notes
about IT concepts) into a public, navigable website plus a chatbot that answers
questions about the notes. The vault is the source of truth and is **read-only**.

### 1.2 Two generations

- **v1 `it-concept-map/`** (legacy): a Python pipeline that researched concepts
  (NotebookLM), synthesized notes with an LLM (Groq), validated and wrote them
  into the vault. It already did its job: the vault exists. Treat it as
  legacy; touch it only if a step explicitly says so.
- **v2 `ikm/`** (current): the system around the content.

### 1.3 The five planes of v2

```
L0 CONTRACTS  ikm/contracts/   data schemas (Pydantic) -> JSON Schema + TS types
L1 CONTENT    ikm/content/    vault -> C0..C9 -> release (immutable JSON bundle)
L2-L3 SERVICE ikm/api/        FastAPI: release loader, auth, limits,
                              retrieval, verify, LLM, chat orchestrator
L4 WEB        ikm/web/        React/Vite/TS site: KB, graph (2D/3D), chat client
L5 EVAL       ikm/eval/ + ikm/tests/
```

### 1.4 The central design idea: the release

The content pipeline never serves the site directly. It produces a **release**:
a folder of deterministic JSON files (`manifest.json`, `release.json`,
`graph.json`, `relations.json`, `chunks.json`, `concepts/<uid>.json`, ...) with
a content-derived id. The website reads the release as static files (works with
the backend off); the API loads the same release to answer chat questions.
Publishing means pointing consumers at a new release folder, never editing one
in place.

### 1.5 Invariants you must never break

| Invariant | Meaning |
|---|---|
| Vault read-only | The pipeline hashes the vault before/after; any change aborts. Never write inside `IT-Mind-Map/`. |
| Determinism | Same vault + config => same release. No timestamps, randomness or filesystem-order dependence in content. |
| Idempotency | A stage is skipped when input + stage version + config hash did not change. |
| Atomic writes | Write a temp file on the same filesystem, then `os.replace`. No half-written JSON. |
| Fail-closed | When in doubt, abort; never publish a doubtful artifact. |
| Provenance | The chatbot distinguishes *documented* (from the release), *general* (model knowledge) and *inferred*. |
| Degrade, don't invent | If the model is unavailable, answer from retrieval; if context is missing, say so. |
| Stable identity | A concept is identified by an opaque `uid` (`c_...`), assigned once, never by title or path. |

### 1.6 Vocabulary

- **concept**: one vault note (e.g. "HTTP"); **relation**: directed link between concepts.
- **release**: immutable JSON bundle produced by the pipeline.
- **chunk**: section-sized text fragment used for retrieval.
- **gate (C7)**: blocking safety/quality checks before packaging.
- **journey**: curated records about the author's learning history.
- **quoted explanation**: literal fragment of the vault attached to a relation.
- **degraded**: the chat answers from retrieval without the LLM.

---

## 2. Environment and commands

- OS: Windows 11, shell PowerShell.
- Python: always the launcher `py` (never `python`/`python3`).
- Node: `npm` (frontend in `ikm/web/`).
- Repository root: `C:\Users\DGVit\Proyectos\IT Career`.

Canonical commands (run from the repo root unless stated):

```powershell
# backend tests
py -m pytest ikm/tests -q

# one suite
py -m pytest ikm/tests/test_l1_content.py -q

# import smoke test
py -c "import ikm.content.cli; print('cli ok')"

# frontend
cd ikm/web
npm test
npm run build
```

---

## 3. Repository map (only what matters here)

```
docs/explicaciones/v2/          Documentation of every area (English).
docs/explicaciones/v2/README.md Index of that documentation.
ikm/
  contracts/                   L0 schemas, ids, hashes, config, errors.
  content/                     L1 pipeline: inventory, parse, identity, graph,
                               relations, journey, links, gate, derivados,
                               package, release_files, release_build, cli.
  api/                         FastAPI service:
    main.py                    App, endpoints, lazy singletons.
    release/loader.py          Loads + hash-verifies a release.
    auth/                      oidc.py, sessions.py, csrf.py.
    limits/                    quotas.py, budget.py, abuse.py.
    retrieval/                 entities.py, bm25.py, graph_expand.py, journey_expand.py.
    verify/verifier.py         Deterministic answer checks (V1-V10).
    llm/                       adapter.py, prompts.py.
    chat/                      orchestrator.py, scope.py.
  web/                         React frontend (src/lib, src/components, src/routes).
  eval/                        run.py, retrieval.py.
  tests/                       pytest suites.
  fixtures/                    Fixture vault used by tests. CURRENTLY MISSING.
it-concept-map/                Legacy v1 pipeline.
IT-Mind-Map/                   The vault. READ-ONLY. Never open while working.
```

Files named in this spec are the only ones you need.

---

## 4. Current verified state (baseline)

Verified on the author's machine at the time of writing:

```
py -m pytest ikm/tests -q --ignore=ikm/tests/test_integration.py
  -> 12 failed, 87 passed
  (all failures are in test_l1_content.py, caused by the missing fixture vault)

py -c "import ikm.content.cli"
  -> NameError: name 'PYEOF' is not defined   (ikm/content/cli.py line 285)

py -c "import ikm.api.main"          -> ok
py -c "import ikm.content.release_build" -> ok
py -c "import ikm.eval.run"          -> ok
```

If your baseline differs, report it and continue only where it matches.

---

## 5. Work plan

Execute in order. Each step is independent enough to be committed separately
(commits only if the user asks).

### Step 0 — Baseline

```powershell
py -m pytest ikm/tests -q --ignore=ikm/tests/test_integration.py
py -c "import ikm.content.cli"
```

Record the numbers. Expected: 12 failed / 87 passed and the `PYEOF` NameError.
Do not start fixing before you reproduce.

---

### Step 1 (P0) — Remove the stray `PYEOF` marker

**Theory.** `PYEOF` is a heredoc terminator that leaked into files written by a
script. At module level it is a bare name expression: valid syntax, but it
raises `NameError` when the module is imported. That is why the CLI is dead
even though `pytest` mostly passes.

**Where.**
- `ikm/content/cli.py` line 285 (last line).
- `ikm/config.example.yaml` line 43 (last line).

**Reproduce.**

```powershell
py -c "import ikm.content.cli"
# NameError: name 'PYEOF' is not defined
```

**Required behavior.** The CLI imports and prints help.

**Implementation.** Delete the single line in each file. Change nothing else.

**Acceptance.**

```powershell
py -c "import ikm.content.cli; print('cli ok')"
py -m ikm.content.cli --help
py -c "import yaml; yaml.safe_load(open('ikm/config.example.yaml', encoding='utf-8'))"
```

All three succeed.

**Pitfalls.** Do not "fix" it by defining `PYEOF = None`; that hides the bug.

---

### Step 2 (P0) — Restore the test fixture vault

**Theory.** `ikm/tests/test_l1_content.py` tests C0 inventory and C1 parsing
against a small synthetic vault at `ikm/fixtures/vault`. That folder is missing,
so 12 tests fail with `FileNotFoundError` / empty inventory. Tests are
specifications: the fix is to restore the fixture (or generate it), not to
weaken the assertions.

**Where.**
- `ikm/tests/test_l1_content.py` (read this one extra file; it is the spec of
  the fixture: note names, expected totals, expected wikilinks, marks, sources).
- Target: `ikm/fixtures/vault/01 - Area A/...`

**Reproduce.**

```powershell
py -m pytest ikm/tests/test_l1_content.py -q
```

**Required behavior.** Green suite with the original assertions intact.

**Two acceptable implementations (choose one, state why):**
- **A (preferred):** create the fixture notes the tests describe
  (`01 - Alpha.md`, `02 - Beta.md`, `03 - Gamma.md`, `04 - Ideas.md`, index
  notes, ...) exactly satisfying the assertions (6 markdown after excluding
  indices, Gamma contains scan signals, Alpha has zones/links/marks/sources...).
- **B:** rewrite the tests to build the same fixture in `tmp_path` with a
  helper, keeping every assertion semantically identical.

**Acceptance.**

```powershell
py -m pytest ikm/tests/test_l1_content.py -q
# all pass, 0 skipped for missing fixtures
```

**Pitfalls.**
- Never change `== 6` to `== 0` or delete a test.
- The fixture must be deterministic (no timestamps).
- Do not point the tests at the real vault: it is private and huge.

---

### Step 3 (P0) — Put the retrieved context into the prompt

**Theory.** The chat orchestrator retrieves chunks and builds `<doc>` blocks,
but the prompt renderer drops them. The model then answers with no context and
may label blocks `documented` without evidence. This is the single biggest
functional gap in the chatbot.

**Where.**
- `ikm/api/llm/prompts.py`, function `render_p1` (parameter `contexto`).
- Caller: `ikm/api/chat/orchestrator.py` (builds `contexto_str` and calls
  `render_p1(contexto_str, allowed_uids, "", message)`).

**Reproduce.**

```powershell
py -c "from ikm.api.llm.prompts import render_p1; p=render_p1('<doc id=\"x\">HOLA</doc>', ['c_AAAA'], '', 'que es http?'); print('HOLA' in p)"
# prints False today
```

**Required behavior.** The rendered prompt contains the actual context.
Keep the existing rule that `<doc>` content is DATA and never instructions
(prompt-injection defense), and keep the JSON output format.

**Implementation.** Interpolate `contexto` in the CONTEXTO section, e.g.
`CONTEXTO:\n{contexto}` instead of the literal example. Do not change the
signature.

**Acceptance.** Add a test (in `ikm/tests/test_llm.py`) asserting:

```python
def test_render_p1_incluye_contexto():
    p = render_p1('<doc id="x">HOLA</doc>', [], "", "q")
    assert "HOLA" in p
```

And the manual check above prints True.

**Pitfalls.** Do not double-escape the context; it is already formatted as
`<doc id="..." class="...">text</doc>` lines.

---

### Step 4 (P0) — Stop leaking the concurrency slot

**Theory.** `QuotaManager.check_concurrency` increments a per-user counter;
`release_concurrency` decrements it. The orchestrator releases only on the
success path. Every early return (smalltalk, out-of-scope, budget exceeded, no
LLM, LLM error) leaves the counter at 1. With `user_concurrency = 1`, the user
is locked out until the process restarts. The budget reservation has the same
problem on non-success paths.

**Where.** `ikm/api/chat/orchestrator.py`, `procesar_consulta`.

**Reproduce (read the code).**

```powershell
Select-String -Path ikm/api/chat/orchestrator.py -Pattern "release_concurrency|return self._"
# release_concurrency appears once; several early returns happen after limits
```

**Required behavior.** Every request that acquired a concurrency slot releases
it, whatever happens. Every reservation is either accounted or released.

**Implementation.** Wrap the body after `verificar_limites_baratos` in
`try: ... finally: self.quota.release_concurrency(user_id)`. Track the
reservation in a variable and release it in the failure paths (or in a
`finally` if not accounted).

**Acceptance.** A unit test (in `ikm/tests/test_chat.py`) that calls
`procesar_consulta` twice with a smalltalk message and asserts neither call is
rejected by `user_concurrency`.

**Pitfalls.**
- Do not release twice (guard with a flag if the success path also releases).
- Keep the order: cheap limits before retrieval and budget.
- Do not change the 429 response shape (`reason`, `retry_after`).

---

### Step 5 (P1) — Make the verifier's uid sets real

**Theory.** The verifier corrects model answers: V4 downgrades a documented
relation claim to `inferred` unless the relation uid exists; V6 removes Journey
claims with unknown record uids; V7 filters UI actions. But
`valid_relation_uids` and `valid_record_uids` are never populated, so V4 always
downgrades and V6 always removes. Also, two loops remove items from a list while
iterating it, skipping elements.

**Where.** `ikm/api/verify/verifier.py`: `_load_valid_uids`, `verificar`
(the `blocks.remove` and `journey_claims.remove` loops).

**Required behavior.**

- Load concept uids from `graph.json` nodes (already done).
- Load relation uids from `relations.json`.
- Load record uids from the Journey data available in the release (if any;
  otherwise leave the set empty and the behavior is honest).
- Replace remove-while-iterating with list comprehensions.

**Acceptance.** Add tests in `ikm/tests/test_verify.py`: a documented relation
claim with a real uid stays `documented`; a Journey claim with a real record uid
is kept; an unknown uid is downgraded/removed.

**Pitfalls.** Loading must tolerate a release without Journey (empty set is
correct, not an error).

---

### Step 6 (P1) — Make forwarded-IP trust explicit

**Theory.** `client_ip` trusts `X-Forwarded-For` when present. Behind a proxy
that is right; without a sanitizing edge, a client can spoof its IP and bypass
per-IP limits. The fix is not to remove the header (it is needed in
deployment) but to make the trust decision explicit.

**Where.** `ikm/api/main.py::client_ip`.

**Required behavior.** Default: trust the header only when
`IKM_TRUST_PROXY=1` is set; otherwise use the socket peer. Document the env var
in `ikm/config.example.yaml` (comment) and in the docstring.

**Acceptance.** A small test (or a documented manual check) showing that with
the flag off, a spoofed header is ignored, and with it on, the first forwarded
address is used.

**Pitfalls.** Keep the existing behavior for the deployed setup by setting the
flag there; do not silently change production.

---

### Step 7 (P1) — Bound auth state

**Theory.** `_pending_oidc` in `main.py` stores login attempts keyed by state
and only removes them on callback. Uncompleted attempts grow forever. Sessions
live in memory: correct for one instance, wrong for several.

**Where.** `ikm/api/main.py` (`_pending_oidc`), `ikm/api/auth/sessions.py`.

**Required behavior.**
- Each pending OIDC entry expires (e.g. 10 minutes) and is pruned.
- The single-instance limitation of `SessionManager` is stated in its docstring
  and in the API overview doc.

**Acceptance.** A test that inserts an expired entry and asserts it is pruned
on the next access.

**Pitfalls.** Do not build a database for this; a timestamp + prune is enough.

---

### Step 8 (P1) — Neutralize the insecure token verifier

**Theory.** `oidc.py` has two verifiers: `verificar_id_token` (decodes the JWT
without checking the signature) and `verificar_id_token_real` (google-auth or
Google's tokeninfo). The first is a footgun: calling it by mistake would accept
forged tokens.

**Where.** `ikm/api/auth/oidc.py`.

**Required behavior.** Rename the stub to something explicit such as
`verificar_id_token_SOLO_TESTS` (or move it into the tests), keep the real one
as the only production path, and add a comment/docstring warning.

**Acceptance.** `grep` shows no production call to the stub; tests pass.

**Pitfalls.** Do not delete the real path's fallback behavior.

---

### Step 9 (P1, optional) — Legacy v1 entry points

**Theory.** v1 is legacy, but some entry points are misleading: `exe/*.py`
import a `main/` package that no longer exists, and `cli.py::cmd_validate` uses
a relative import (`from . import validation`) that fails when the file is run
as a script.

**Where.** `it-concept-map/exe/run_pipeline.py` (and siblings),
`it-concept-map/cli.py::cmd_validate`.

**Required behavior.** Either fix them (absolute imports consistent with the
flat layout) or mark them deprecated with a clear message. Ask the user before
investing; v1 is not the current target.

**Acceptance.** `py cli.py validate --help` does not crash; a stale `exe/`
script either works or fails with an explicit "deprecated" message.

---

### Step 10 (P2) — Add v2 to CI

**Theory.** The existing CI only covers v1 on Ubuntu. v2 and the frontend have
no automated checks, which is how a `PYEOF` got merged.

**Where.** `.github/workflows/ci.yml`.

**Required behavior.** Add a job (Ubuntu is fine) that:
- installs Python 3.11+ and `pydantic`, `pytest`, `pyyaml`;
- runs `py -m pytest ikm/tests -q` (exclude the integration test or make it
  hermetic);
- runs an import smoke test for `ikm.api.main`, `ikm.content.cli`,
  `ikm.content.release_build`, `ikm.eval.run`;
- for `ikm/web`: `npm ci`, `npm test`, `npm run build`.

**Acceptance.** The workflow file is valid YAML and every command works locally.

**Pitfalls.** Do not make the v2 job depend on the private vault; the
integration test should be excluded or use a fixture.

---

### Step 11 (P2) — Honest budget numbers

**Theory.** `budget.py` uses a placeholder global cap (`ratio * 100000`) and
counts *requests* for provider TPM instead of tokens. That is a guess dressed
as a limit.

**Where.** `ikm/api/limits/budget.py`.

**Required behavior.** Either compute the provider cap from configuration
(an explicit `provider_tokens_per_minute` in `LimitsConfig`) and track real
token usage in the TPM window, or rename/comment the values clearly as
estimates. Do not silently keep a magic number.

**Acceptance.** Tests in `ikm/tests/test_service.py` still pass; the config
field (if added) has a documented default.

---

### Step 12 (P2) — Separate content hash from release id

**Theory.** `release_id = date + hash(content)[:8]`. The hash excludes the
date, but the id includes it, so the same content rebuilt tomorrow gets a new
id. That breaks "same input => same release id" comparisons.

**Where.** `ikm/content/package.py` (`calcular_release_id`,
`_hash_contenido_release`), `manifest` construction.

**Required behavior.** Keep the human-readable `release_id`, but add
`content_hash` (the full stable hash) to the manifest. Consumers that compare
releases use `content_hash`.

**Acceptance.** Two builds with unchanged content produce the same
`content_hash` (even if the date differs) and the release still loads.

**Pitfalls.** Adding a manifest field changes the release payload hash; that is
expected. Do not include `content_hash` of the manifest in itself (avoid the
circular reference).

---

### Step 13 (P2) — Preserve text in chunking and accept models

**Theory.** `_dividir_en_chunks` tokenizes with `\w+` and rejoins with spaces:
punctuation and formatting are lost. Also, `generar_chunks` only accepts a
`sections` dict; a Pydantic `ConceptSections` model is silently treated as
empty, producing zero chunks.

**Where.** `ikm/content/derivados.py` (`_dividir_en_chunks`, `generar_chunks`).

**Required behavior.**
- Split by paragraphs/sentences, preserving the original text and adding
  overlap, instead of re-joining tokens.
- Accept both dicts and Pydantic models (`model_dump()` when available).
- Keep determinism and the chunk id format `{uid}#{section}#{n}`.

**Acceptance.** Existing tests pass; add one test that a model-based section
produces chunks, and one that punctuation survives.

---

### Step 14 (P2) — Reuse the lexical index

**Theory.** `BM25Index` is rebuilt from all chunks on every request (O(chunks)
per question). The release already ships a precomputed BM25 index.

**Where.** `ikm/api/retrieval/bm25.py`, consumer `ikm/api/chat/orchestrator.py`.

**Required behavior.** Load the precomputed index once per release (lazy
singleton or passed in), and score against it. Keep an in-memory fallback if
the file is absent.

**Acceptance.** A test scores the same query with both paths and gets the same
ranking; a timing check (manual) shows no rebuild per request.

**Pitfalls.** The precomputed postings use document indices: keep the mapping
`doc_index -> chunk` consistent with `chunk_ids`.

---

### Step 15 (P2) — Starter golden set

**Theory.** The evaluation harness exists (`ikm/eval/run.py`,
`ikm/eval/retrieval.py`) but there are no cases, so the chatbot quality is
unmeasured.

**Where.** Create `ikm/eval/chat.yml` (or `.json`) and, if possible, a small
`recuperacion_fn` example wired to `BM25Index`.

**Required behavior.** 10–15 cases covering: concept questions, relation
questions, out-of-topic, injection, and one excluded-content case. Each case:
`{id, pregunta, tipo, chunks_esperados?}`.

**Acceptance.** `py -m ikm.eval.run` style invocation (or a small script)
produces a markdown report; hard rules evaluate to 100% with the current
implementation or reveal a real failure to fix.

**Pitfalls.** Do not invent `chunks_esperados` without checking real chunk ids
in a release.

---

## 6. Constraints and stop conditions

- **Never** modify `IT-Mind-Map/` or `config.yaml`.
- **Never** delete entries from `workdir/` or `releases/`.
- **Never** commit or push unless the user asks. If asked, commit in Spanish:
  `tipo: descripción` (feat, fix, refactor, docs).
- **Stop and ask** if: a reproduction does not match, a fix requires changing
  the release format, or a test contradicts the documented design.
- **Minimal diffs**: no renames, no reformatting, no drive-by refactors.
- Keep determinism: no timestamps or randomness in pipeline output.

---

## 7. Definition of done

- Every P0 step fixed and verified.
- The backend suite is green except pre-existing unrelated failures (list them
  with evidence if any).
- One regression test per fix.
- Frontend tests and build pass if the frontend was touched.
- Final report delivered in the format below.
- Vault untouched (the pipeline's own hash check passes).

---

## 8. Report template

```markdown
# Execution report

| # | Issue | Root cause | Change (file:line) | Test added | Status |
|---|-------|------------|--------------------|------------|--------|
| 1 | CLI import fails | stray PYEOF | ikm/content/cli.py:285 | smoke import | fixed |

## Commands run and output
$ py -m pytest ikm/tests -q
... (paste summary)

## Not fixed / blocked
- <item>: <reason>

## Open questions
- <question with options>
```

---

## Appendix A — Troubleshooting without exploring

| Symptom | Likely cause | Where to look |
|---|---|---|
| `NameError: PYEOF` | heredoc marker | `ikm/content/cli.py`, `ikm/config.example.yaml` |
| `FileNotFoundError: ...fixtures\vault...` | missing fixture | `ikm/tests/test_l1_content.py`, create `ikm/fixtures/vault` |
| `AbortStage: vault_modified` | something wrote to the vault | your own change; never ignore it |
| `abort[invalid_config]` | bad `publish.config.yml`/`PublishConfig` | `ikm/content/publish_config.py` |
| `hash_mismatch` in C9 | payload changed between prediction and write | `ikm/content/release_build.py`, `package.py` |
| Chat always `inferred` | verifier uid sets empty | `ikm/api/verify/verifier.py` |
| 429 after one message | concurrency leak | `ikm/api/chat/orchestrator.py` |
| Model answers without context | `render_p1` drops `contexto` | `ikm/api/llm/prompts.py` |

## Appendix B — Symbol index

```
ikm/content/cli.py                      main(), cmd_release(), cmd_inventory()
ikm/content/pipeline.py                 ejecutar_etapa(), ContentRunner
ikm/content/inventory.py                C0_inventario()
ikm/content/parse.py                    C1_parseo(), _zonas_de(), _zona_de_offset()
ikm/content/identity.py                 asignar_uids(), detectar_renombre()
ikm/content/graph.py                    resolver_links(), _resolver_destino()
ikm/content/relations.py                enriquecer_relaciones(), colapsar_reciprocas()
ikm/content/gate.py                     ejecutar_compuerta()
ikm/content/derivados.py                generar_chunks(), _dividir_en_chunks(), generar_indice_bm25()
ikm/content/package.py                  calcular_release_id(), empaquetar()
ikm/content/release_build.py            release_build()
ikm/api/main.py                         app, client_ip(), get_release(), get_orchestrator()
ikm/api/release/loader.py               cargar_release(), Release
ikm/api/auth/oidc.py                    verificar_id_token(), verificar_id_token_real()
ikm/api/auth/sessions.py                SessionManager
ikm/api/limits/quotas.py                QuotaManager.check_concurrency/release_concurrency
ikm/api/limits/budget.py                BudgetManager.reservar_presupuesto/contabilizar_uso_real
ikm/api/retrieval/bm25.py               BM25Index.buscar()
ikm/api/verify/verifier.py              ResponseVerifier._load_valid_uids/verificar()
ikm/api/llm/prompts.py                  render_p1(), render_p2()
ikm/api/chat/orchestrator.py            ChatOrchestrator.procesar_consulta()
```
