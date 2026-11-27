---
name: sources-agent
description: Scope de fuentes e investigacion. Usar cuando se trabaja con backend NotebookLM, FakeBackend, ResearchPhase, preguntas de investigacion, fuentes, raw_research.json, sources.json, o reconcile de notebooks huerfanos.
---

# sources-agent — Scope de fuentes e investigacion

## Archivos que PUEDE tocar
- `sources/backend.py` — interfaz `ResearchBackend`, `FakeBackend`, `NotebookLMBackend`, factory `create_backend`, schemas, validacion de artefactos.
- `sources/notebook.py` — adaptador NotebookLM, `FakeNotebook`, `_ask`, `_user_text`, `_coerce_request`.
- `research/research.py` — `ResearchPhase`, `_questions`, `_build_research_plan`, `run`.
- `models/models.py` — solo los tipos relacionados a research (`ResearchQuestion`, `ResearchAnswer`, `Source`, `ResearchPlan`, `ResearchResult`, `ResearchRequest`, `Claim`).
- `tests/test_sources.py` — tests del scope.

## Archivos que NO puede tocar
- `synthesis/`, `validation/`, `writer/`, `pipeline/`, `state/` (excepto lectura).
- `llm/` (prompts).
- `areas/` (solo lectura).
- `ikm/`, `ikm/web/` (proyecto separado).

## Comandos
```bash
# Correr tests del scope
py -m pytest test/test_sources.py -q

# Correr un concepto con backend fake
BACKEND_PROVIDER=fake py -m cli run --concept <id>

# Inspeccionar un artefacto de research
cat workdir/.pipeline/<id>/raw_research.json
cat workdir/.pipeline/<id>/sources.json
cat workdir/.pipeline/<id>/research_plan.json
```

## Flujo interno (negocio)

```
1. ResearchPhase.run(concept)
   a. Cargar estado (state.load_state)
   b. Si ya RESEARCHED y hay cache -> idempotencia (skip)
   c. Transicionar a RESEARCHING
   d. Crear/reutilizar notebook (backend.research)
   e. Subir fuentes (URLs + seed)
   f. Por cada pregunta: _ask(notebook, question) -> ResearchAnswer
   g. Guardar raw_research.json + sources.json
   h. Borrar notebook (si delete_notebook_after)
   i. Transicionar a RESEARCHED
```

## Funciones clave

### `sources/backend.py`
- `create_backend(config, provider)` — factory con precedencia: param > env `BACKEND_PROVIDER` > config > "fake".
- `ResearchBackend` (Protocol) — `research(concept, context)`, `cleanup()`.
- `FakeBackend` — en memoria, determinista, sin red. Usado en tests y dry-run.
- `NotebookLMBackend` — adaptador async de notebooklm-py v0.8.4.
- `ResearchRequest` / `ResearchResult` — dataclasses del contrato.
- `estimate_coverage(answers, num_questions)` — cobertura 0.0-1.0.
- `validate_artifact_schema(data, schema_name)` — valida campos requeridos.

### `sources/notebook.py`
- `FakeNotebook` — dataclass con `notebook_id`, `concept_id`, `title`, `sources`, `created_at`, `deleted_at`.
- `_user_text(question, request)` — pregunta + manual_notes (hint del autor).
- `_coerce_request(concept, context)` — normaliza a ResearchRequest.
- `_ask(client, notebook_id, question, req)` — envia pregunta a NotebookLM, retorna (ResearchAnswer, ref_ids).

### `research/research.py`
- `ResearchPhase.__init__(backend, cfg)` — backend + workdir.
- `ResearchPhase._questions(concept)` — 3 preguntas base (a1: que es, b1: como funciona, c1: estado actual). La primera se enriquece con key_ideas.
- `ResearchPhase._build_research_plan(concept)` — plan con questions_by_dim (accuracy/currentness/context), relation_questions, queries (seed_urls + preferred_domains), source_requirements.
- `ResearchPhase.run(concept, force)` — orquesta todo: idempotencia, transiciones, persistencia, backup.

## Inputs / Outputs

**Input:** `ConceptMeta` (id, title, area, key_ideas, connections, seed_urls, preferred_domains, note_path).

**Output:**
- `workdir/.pipeline/<id>/sources.json` — fuentes finales usadas.
- `workdir/.pipeline/<id>/raw_research.json` — respuestas + plan + coverage.
- `workdir/.pipeline/<id>/research_plan.json` — plan de investigacion.
- Estado: `RESEARCHED` (o `FAILED` con `failed_phase=researching`).

## Reglas de negocio
1. Sin investigacion previa, no se sintetiza (SynthesisPhase verifica `raw.get("answers")`).
2. Fuentes muertas se marcan en `failed_sources`.
3. Cobertura < threshold -> `low_coverage=True`.
4. Notebooks se borran tras usar (si `delete_notebook_after=True`) para no agotar cupo (100 por cuenta).
5. Notebooks huérfanos se reconcilian al inicio de cada corrida.

## Tests
- `test/test_sources.py` — FakeBackend research, create_backend.
- Deben usar `FakeBackend` (sin red) y `tmp_path` para workdir.

## Lo que NO hacer
- No modificar `synthesis/`, `validation/`, `writer/`, `pipeline/` desde este scope.
- No tocar el vault directamente.
- No cambiar `models/` sin coordinar con models-agent.
"@
Write-Host "written"