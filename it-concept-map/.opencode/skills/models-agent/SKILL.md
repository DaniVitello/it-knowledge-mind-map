---
name: models-agent
description: Scope de contratos y tipos. Usar cuando se trabaja con models/models.py, dataclasses (ConceptMeta, Synthesis, ResearchQuestion, ResearchAnswer, Source, ResearchPlan, ValidationReport, WriteResult, ConceptState), enums (ConceptStatus, Volatility, Severity, StateStatus, PipelineStatus), o schemas de artefactos.
---

# models-agent — Scope de contratos y tipos

## Archivos que PUEDE tocar
- `models/models.py` — todas las dataclasses y enums del proyecto.
- `tests/test_models.py` (si existe).

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `writer/`, `pipeline/`, `state/`, `areas/`, `registry.py`, `cli.py` (solo lectura).
- `llm/` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_models.py -q 2>/dev/null || echo "no models tests yet"
py -c "import models; print([c for c in dir(models) if not c.startswith('_')])"
```

## Contratos principales

### Dataclasses
- `ConceptMeta` — concepto del vault (id, title, area, note_path, key_ideas, connections, seed_urls, preferred_domains, volatility, mtime_at_read, outside_hash_at_read, etc.).
- `Synthesis` — resultado de sintesis (concept_id, title, markdown, sections, prompt, prompt_version, unverified_items).
- `ResearchQuestion` — pregunta de investigacion (qid, group, text).
- `ResearchAnswer` — respuesta (qid, group, answer_md, claims).
- `Source` — fuente (source_id, url, title, kind, preferred, seed).
- `ResearchPlan` — plan (concept_id, questions, questions_by_dim, relation_questions, queries, source_requirements).
- `ValidationReport` — reporte de validacion (concept_id, is_valid, issues, verdict, checks).
- `CheckResult` — resultado de un check (name, passed, message, severity).
- `WriteResult` — resultado de escritura (path, backup_path, outside_hash, inside_hash, written_at, success, concept_id, ai_block_hash, verified).
- `DiffResult` — diff para dry_run (path, original, proposed, inside_before, inside_after, newline, outside_hash).
- `ConceptState` — estado persistente (concept_id, status, phase_data, checkpoint, last_error, error, created_at, updated_at).
- `RawResearch` — investigacion cruda (concept_id, researched_at, volatility, freshness_window_days, plan, answers, coverage, low_coverage, low_sources, notebook_id, source_ids).

### Enums
- `ConceptStatus` — PENDING, RESEARCHING, RESEARCHED, SYNTHESIZING, SYNTHESIZED, VALIDATING, VALIDATED, WRITING, WRITTEN, COMPLETED, FAILED, NEEDS_REVIEW, BLOCKED.
- `Volatility` — stable, semi_stable, volatile.
- `Severity` — error, warning, info.
- `StateStatus` / `PipelineStatus` — estados auxiliares.

## Reglas de negocio
1. Los contratos son la fuente de verdad de la estructura de datos.
2. Cambiar un contrato afecta a todos los agentes que lo usan (sources, synthesis, validation, writer, state, pipeline).
3. Siempre actualizar `SCHEMA_VERSION` / `PROMPT_VERSION` si cambia la estructura.
4. Los artefactos JSON deben pasar `validate_artifact_schema(data, schema_name)`.

## Lo que NO hacer
- No agregar logica de negocio a models (solo tipos).
- No cambiar contratos sin coordinar con todos los agentes afectados.
- No modificar otros modulos.
"@
Write-Host "written"