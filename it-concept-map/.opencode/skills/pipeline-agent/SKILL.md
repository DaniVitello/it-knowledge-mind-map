---
name: pipeline-agent
description: Scope del orquestador y pipeline. Usar cuando se trabaja con Runner, run_concept, run_batch, execute_phase_with_retry, idempotencia, freshness-aware skip, force_phase, logging a run.jsonl, o coordinacion de fases (research -> synthesis -> validation -> writing).
---

# pipeline-agent — Scope del orquestador

## Archivos que PUEDE tocar
- `pipeline/runner.py` — `Runner`, `run_concept`, `run_batch`, `execute_phase_with_retry`.
- `pipeline/log.py` — logging estructurado.
- `models/models.py` — solo `ConceptMeta`, `Synthesis`, `RunReport`, `BatchReport`.
- `tests/test_pipeline.py` — tests del scope.

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `writer/`, `state/` (solo lectura, coordina pero no implementa).
- `llm/`, `areas/`, `registry.py` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_pipeline.py -q
cat workdir/run.jsonl
py -m cli run --concept <id> --force
py -m cli run --concept <id> --force-phase synthesis
py -m cli batch --concepts <ids>
```

## Flujo interno (negocio)

```
1. Runner.run_concept(concept, force, dry_run, force_phase)
   a. Cargar estado (state.load_state) o crear PENDING
   b. Reconciliar notebooks huerfanos
   c. Si force_phase -> resetear estado al punto de entrada
   d. Si COMPLETED y not force and not dry_run:
      - Verificar hash del bloque AI (idempotencia)
      - Freshness-aware skip (si investigacion expiro -> re-correr)
      - Si todo OK -> skip (status=completed)
   e. Fase 1 Research (si PENDING/FAILED/RESEARCHING)
   f. Fase 2 Synthesis (si RESEARCHED/FAILED/SYNTHESIZED)
   g. Fase 3 Validation (si SYNTHESIZED/FAILED/VALIDATED)
      - Si needs_fix -> re-sintetizar 1 vez + re-validar
   h. Fase 4 Writing (si VALIDATED/WRITTEN/FAILED-writing)
   i. Si todo OK -> COMPLETED
   j. Logging a run.jsonl

2. Runner.run_batch(concepts, force, dry_run, max_concurrency)
   - Por cada concepto: run_concept (secuencial o paralelo con semaphore)
   - Acumular resultados en BatchReport
   - Logging run_start / run_end
```

## Funciones clave

### `pipeline/runner.py`
- `Runner.__init__(cfg, llm, workdir, max_phase_retries, pacing_concept, run_id)`.
- `Runner.run_concept(concept, force, dry_run, force_phase)` — orquesta fases.
- `Runner.run_batch(concepts, force, dry_run, max_concurrency)` — batch.
- `execute_phase_with_retry(phase_obj, method_name, *args, max_retries, backoff, **kwargs)` — reintentos con backoff.
- `Runner._log_event(concept_id, event, **kwargs)` — logging estructurado.

### `pipeline/log.py`
- Logging a `run.jsonl` (append, JSON por linea).

## Inputs / Outputs

**Input:** `ConceptMeta` (o lista), `cfg` (config), `llm` (callable), `workdir`.

**Output:**
- `RunReport` (concept_id, status, phases_completed, error, duration_ms).
- `BatchReport` (total, completed, failed, needs_review, blocked, skipped, results, duration_ms).
- `workdir/run.jsonl` (log de eventos).

## Reglas de negocio
1. Idempotencia: si COMPLETED y hash coincide y no expiro -> skip.
2. Freshness: si `researched_at + freshness_window_days < now` -> re-correr.
3. force_phase: resetea estado al punto de entrada de esa fase.
4. force=True: resetea COMPLETED -> FAILED para re-ejecutar.
5. dry_run: no escribe en vault, devuelve DiffResult.
6. Cada fase tiene reintentos con backoff exponencial (max 3).
7. Si una fase falla, marca FAILED con `failed_phase` y para.
8. `needs_fix` permite un reintento de synthesis + re-validacion.
9. Paralelismo: `max_concurrency > 1` usa asyncio.gather con semaphore.

## Tests
- `test/test_pipeline.py` — run_concept end-to-end (smoke), run_batch.
- Deben usar FakeBackend + mock LLM + vault temporal con marcadores.

## Lo que NO hacer
- No implementar logica de fuentes/sintesis/validacion/escritura directamente (delegar a los agentes correspondientes).
- No modificar `sources/`, `synthesis/`, `validation/`, `writer/`, `state/` (solo lectura/coordination).
- No cambiar transiciones de estado sin coordinar con state-agent.
"@
Write-Host "written"