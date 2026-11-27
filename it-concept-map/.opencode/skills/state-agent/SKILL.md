---
name: state-agent
description: Scope de estado y persistencia. Usar cuando se trabaja con ConceptState, ConceptStatus, transition_to, validate_transition, load_state, save_state, estado.json, reconcile_orphan_notebooks, o transiciones de estado del pipeline.
---

# state-agent — Scope de estado y persistencia

## Archivos que PUEDE tocar
- `state/state.py` — `ConceptState`, `ConceptStatus`, `StateStatus`, `PipelineStatus`, `load_state`, `save_state`, `validate_transition`, `can_transition`, `reconcile_orphan_notebooks`, `now_iso`.
- `models/models.py` — solo `ConceptState`, `ConceptStatus`, `StateStatus`, `PipelineStatus`.
- `tests/test_state.py` — tests del scope.

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `writer/`, `pipeline/` (solo lectura).
- `llm/`, `areas/`, `registry.py` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_state.py -q
cat workdir/.pipeline/<id>/estado.json
```

## Estados validos (ConceptStatus)
- `PENDING` — no investigado.
- `RESEARCHING` — investigando.
- `RESEARCHED` — investigacion completa.
- `SYNTHESIZING` — sintetizando.
- `SYNTHESIZED` — sintesis completa.
- `VALIDATING` — validando.
- `VALIDATED` — validacion completa.
- `WRITING` — escribiendo.
- `WRITTEN` — escritura completa.
- `COMPLETED` — todo completo.
- `FAILED` — fallo (con `failed_phase` y `last_error`).
- `NEEDS_REVIEW` — edicion manual detectada.
- `BLOCKED` — bloqueado.

## Transiciones validas
```
PENDING -> RESEARCHING
RESEARCHING -> RESEARCHED | FAILED
RESEARCHED -> SYNTHESIZING
SYNTHESIZING -> SYNTHESIZED | FAILED
SYNTHESIZED -> VALIDATING
VALIDATING -> VALIDATED | FAILED
VALIDATED -> WRITING
WRITING -> WRITTEN | FAILED
WRITTEN -> COMPLETED
FAILED -> RESEARCHING | SYNTHESIZING | VALIDATING | WRITING (retry)
COMPLETED -> (terminal, salvo force=True)
```

## Flujo interno (negocio)

```
1. load_state(concept_id, workdir) — carga estado.json o None.
2. Si None -> crear ConceptState(concept_id, status=PENDING).
3. transition_to(new_status) — valida transicion, actualiza status, guarda.
4. save_state(state, workdir) — persiste estado.json.
5. reconcile_orphan_notebooks(workdir, delete) — limpia notebooks sin concepto.
```

## Funciones clave

### `state/state.py`
- `ConceptState` — dataclass con concept_id, status, phase_data, checkpoint, last_error, error, created_at, updated_at.
- `ConceptStatus` — enum de estados.
- `StateStatus` / `PipelineStatus` — enums auxiliares.
- `load_state(concept_id, workdir)` — carga estado.json o None.
- `save_state(state, workdir)` — persiste estado.json (atomico).
- `validate_transition(src, dst)` — valida transicion, raise `InvalidTransitionError` si invalida.
- `can_transition(src, dst)` — bool.
- `reconcile_orphan_notebooks(workdir, delete)` — limpia notebooks huerfanos.
- `now_iso()` — timestamp ISO.

## Inputs / Outputs

**Input:** `concept_id` (str), `workdir` (str/Path).

**Output:**
- `ConceptState` (cargado o nuevo).
- `workdir/.pipeline/<id>/estado.json` (persistido).

## Reglas de negocio
1. Transicion invalida -> raise `InvalidTransitionError` (no guardar).
2. `phase_data` guarda datos de cada fase (failed_phase, write_result, etc.).
3. `checkpoint` guarda el ultimo punto de entrada ("research", "synthesis", etc.).
4. `last_error` / `error` guardan el ultimo error.
5. Estado es la fuente de verdad para reanudar: si falla en synthesis, al re-correr retoma desde RESEARCHED.
6. `force=True` en runner resetea COMPLETED -> FAILED para re-ejecutar.

## Tests
- `test/test_state.py` — roundtrip load/save, transiciones.
- Deben usar `tmp_path` para workdir.

## Lo que NO hacer
- No modificar `sources/`, `synthesis/`, `validation/`, `writer/`, `pipeline/`.
- No cambiar transiciones sin coordinar con pipeline-agent.
- No borrar estado.json sin backup.
"@
Write-Host "written"