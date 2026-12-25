# IT Knowledge Map v2 — `ikm/`

Implementacion por capas (L0–L11) del diseño técnico v2. El vault (`IT-Mind-Map/`)
es la fuente de contenido y **solo lectura**; `it-concept-map/` es el
pipeline que investiga y redacta: lo maneja `knowledge run`.

## Estructura

```
ikm/
  contracts/    L0 — esquemas Pydantic -> JSON Schema -> tipos TypeScript
  content/      L1–L4 — pipeline de contenido (CLI `ikm`)
  api/          L5–L9 — backend FastAPI
  web/          L10 — frontend
  eval/         L11 — evaluacion
  fixtures/     vault sintetico
  releases/     salida del pipeline (gitignored, solo contenido aprobado)
  tests/        tests de las capas
  docs/decisions/  registros de decision
```

## Estado

- **L0 (contratos):** implementado y verificado.
  - Modelos Pydantic del release (`release.py`) y del servicio (`service.py`).
  - Identificadores estables (`ids.py`), feature flags y limites (`config.py`),
    taxonomia de errores (`errors.py`), utilidades (`utils.py`).
  - Generacion JSON Schema -> TypeScript (`generate.py`) y validacion (`validate.py`).
  - 22 tests en `tests/test_l0_contracts.py` (round-trip, ids, config, schemas).
- **L1–L11:** implementados (pipeline de contenido C0–C9, API de chat, frontend navegable + chat, eval). Estado vigente, releases y pendientes en `PROJECT_STATE_v2.md`; arquitectura por área en `docs/explicaciones/v2/`.

## Comandos

```bash
py -m pytest ikm/tests -q                      # tests
py -m ikm.content.cli knowledge status         # que le falta al mapa
py -m ikm.content.cli knowledge run --limit 5  # completarlo (usa cuota)
py -m ikm.content.cli release diff | publish   # comparar y publicar
py -m ikm.content.cli links list               # conexiones sugeridas por aprobar
py -c "from ikm.contracts import generate; print(generate.regenerar('ikm/contracts/generated'))"
```

## Regla de oro

El modelo no decide sobre estructuras del sistema; lo documentado, lo derivado,
lo general y lo inferido se distinguen **por codigo**. Degradar antes que inventar.
