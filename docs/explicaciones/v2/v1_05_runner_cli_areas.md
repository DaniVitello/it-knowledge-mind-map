# v1_05 — Runner, CLI and areas: the pipeline as a usable tool

> `it-concept-map/pipeline/runner.py`, `it-concept-map/cli.py`,
> `it-concept-map/areas/areas.py`.

---

## 1. What it is for

The previous v1 docs described the phases. This one describes how they are driven:

- **Runner**: runs research → synthesis → validation → writing for one concept, or a batch, with resume, retries, pacing and event logs.
- **CLI**: the human/agent entry point (`run`, `status`, `list`, `reset`, `retry`, `validate`, `report`, `pilot`, `dry-run`).
- **Areas**: per-area professional context (roles, framing, style, preferred domains, seeds, volatility) loaded from YAML and merged into the prompts.

Analogy: the runner is the factory line, the CLI is the control panel, and areas are the local dialect each product is built in.

---

## 2. When it runs

```
cli.py run/batch/retry/pilot
   └─ runner.Runner
        └─ for each concept:
             research → synthesis → validation → writer
             state saved after each phase
```

---

## 3. How it is resolved

### 3.1 Runner

`run_concept(concept, force, dry_run, force_phase)`:

1. Loads state (or creates `pending`).
2. `force` resets a completed concept to failed so it can re-run.
3. Reconciles orphan notebooks (best effort).
4. `force_phase` rewinds the state to the entry point of a phase.
5. If `completed` and not forced: checks two things before skipping:
   - the stored inside-hash of the AI block still matches the note on disk; a mismatch means a **manual edit** → `needs_review`, never overwrite;
   - the research is still fresh (`researched_at` + freshness window); stale research re-runs even if the hash matches.
6. Runs each phase conditionally on the current state, reloading state after each one.
7. After writing, verifies the **definition of done (DoD)** before marking `completed`; a DoD failure marks `failed` with `failed_phase = "dod"`.
8. Deletes the NotebookLM notebook after a verified write.
9. Produces a `RunReport` and appends events to `workdir/concepts/<id>/events.jsonl`; batches also append to `workdir/run.jsonl`.

`run_batch` runs concepts sequentially (with optional pacing) or concurrently with an `asyncio.Semaphore`, aggregating a `BatchReport` (`completed`, `failed`, `needs_review`, `skipped`).

Retries: `execute_phase_with_retry(phase_obj, method, ..., max_retries=3, backoff=(2,4,8))`.

### 3.2 CLI

The commands are thin wrappers over the runner and state:

- `run` / `batch` / `retry` / `pilot` → runner;
- `status` / `list` → read `estado.json` (live view, grouped by area);
- `reset` → deletes a concept's `estado.json`;
- `validate` → runs the deterministic validation on existing synthesis artifacts;
- `report` → prints the last lines of `run.jsonl`;
- `dry-run` → `run` with `dry_run=True` (writer returns a diff).

### 3.3 Areas

Each `areas/<Area>.yaml` holds:

```yaml
area: Backend
context_framing: ...
context_questions: [...]
professional_roles: [...]
style_example: ...
response_mode: lista | libre
preferred_domains: [...]
seed_urls: [...]
default_volatility: semi_stable
volatility_overrides: {...}
```

`resolve_for_concept` merges with an explicit priority:

```
concept override (config.yaml) > areas/<area>.yaml > frontmatter > defaults
```

It returns a dict with roles, domains, seeds, volatility, framing, questions,
style and response mode, which the synthesis prompt injects. The point: a Backend note and a UX note should read as if written by a Backend or UX professional, not by a generic assistant.

---

## 4. Why this way and not another

**Why a runner instead of each phase calling the next?** One owner of ordering, state reloading, retries and reporting. Phases stay independent and testable.

**Why resume from state rather than from scratch?** A batch of 255 concepts with a paid model must not lose hours of work because of one failure.

**Why `needs_review` on manual edits?** If a human changed the AI block, overwriting is data loss. The pipeline stops and asks.

**Why freshness checks?** A technically valid but outdated research result would produce an outdated note. Volatility decides the window.

**Why DoD before `completed`?** "Written" is not "done". The DoD is the final check that the write actually satisfies the contract.

**Why areas as YAML?** They are content/configuration, edited by a human, versioned with the vault; not code.

---

## 5. Pseudocode

```text
run_concept(concept, force, dry_run, force_phase):
    state = load or new
    if force and state.completed: state = failed
    reconcile_orphans()
    if force_phase: state = entry status of that phase; force = true

    if state.completed and not force:
        if stored_inside_hash and note_inside_hash != stored: needs_review; return
        if research_age > freshness_window: proceed (stale)
        else: return completed

    if state in (pending, failed, researching):
        phase = ResearchPhase; await with_retry(phase.run)
    if state in (researched, failed, synthesized):
        phase = SynthesisPhase(llm); await with_retry(phase.run)
    if state in (synthesized, failed, validated):
        phase = ValidationPhase; await with_retry(phase.run)
        if invalid and verdict == needs_fix: re-synthesize once; re-validate
        if still invalid: return failed
    if state in (validated, written) or failed in writing:
        writing_phase(...)
        if DoD ok: mark_completed
        else: failed("dod_failed")
        delete notebook

    return RunReport(status from final state)

run_batch(concepts, max_concurrency):
    if concurrency > 1: gather with semaphore
    else: for each: run_concept; pacing sleep
    aggregate BatchReport
```

---

## 6. Annotated real code

The manual-edit guard (hash of the AI block):

```python
# pipeline/runner.py
_h = writer.content_hash_inside(_txt)
if _h != stored_hash:
    _skip = False
    self._log_event(concept.id, "idempotency_hash_mismatch", stored=stored_hash, actual=_h)
    st.transition_to(state.ConceptStatus.NEEDS_REVIEW)
    st.last_error = "Edicion manual detectada en el bloque AI"
```

The DoD gate:

```python
if dod is not None and not dry_run:
    _dod_res = dod.verify_dod(concept, synth_data, None, st, workdir=self.workdir)
    _dod_ok = getattr(_dod_res, "ok", True)
    _dod_failed_items = getattr(_dod_res, "failed", []) or []
```

The merge priority in areas:

```python
roles = _first_list(co.get("professional_roles"), co.get("roles"),
                    area_ctx.professional_roles if area_ctx else None,
                    fm.get("professional_roles"), fm.get("roles"))
```

---

## 7. Edge cases and failure modes

- **Stale entry points (verified):** `exe/run_pipeline.py` imports `main.cli`, `main.runner` and `main.llm_groq`, but there is **no `main/` package** in `it-concept-map/` anymore. Those `exe/` scripts are legacy and will fail; the working entry point is the flat `cli.py`.
- **Relative import in a script (verified):** `cli.py::cmd_validate` does `from . import validation as V`. `cli.py` is a top-level module, not a package member, so that command raises "attempted relative import with no known parent package" when run directly.
- **`force` on a completed concept**: state is forced to failed; the DoD and writer run again.
- **Manual edit**: `needs_review`, not overwritten.
- **DoD module missing**: `dod = None` and the gate is skipped (assumes OK).
- **Batch with one failure**: the others continue; the report counts it.
- **Pacing configured in seconds**: a big batch can sleep a lot; that is intentional for rate limits.
- **Two processes on the same concept**: no lock; state files could race. The pipeline is designed for one run at a time.

---

## 8. How to verify it yourself

```powershell
cd it-concept-map
py -m pytest test/ -q

# Live status by area
py cli.py status

# One concept, dry run
py cli.py run --concept "<id>" --dry-run

# Retry failed concepts
py cli.py retry --failed-only --limit 3
```

---

## 9. What this means for the product

**What it protects:** the ability to run a long, expensive batch safely and resume it; and the professional voice of each area.

**What to watch when changing it:**
- Do not reintroduce the `main/` package assumption; the flat layout is the current one.
- Fix the relative import in `cmd_validate`.
- Keep the manual-edit guard and the DoD gate.

**Known limits:**
- No file lock between concurrent processes.
- CLI commands duplicate logic (e.g. `validate` reimplements part of the phase).
- `exe/` scripts are stale; treat them as historical.
