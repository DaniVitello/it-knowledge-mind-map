# AGENTS.md — it-concept-map

## Qué es

Pipeline que genera notas conceptuales de ingeniería de software a partir de investigación (NotebookLM) + LLM (Groq), y las escribe en un vault de Obsidian.

## Estructura

```
it-concept-map/
  models/        # contratos (ConceptMeta, Synthesis, ...)
  state/         # persistencia de estado (estado.json por concepto)
  areas/         # contexto por área (roles, framing, preguntas)
  sources/       # backend NotebookLM + FakeBackend
  llm/           # adapter Groq + prompts centralizados
  synthesis/     # generación de notas (SynthesisPhase)
  validation/    # review/validación (ValidationPhase)
  writer/        # escritura atómica al vault
  research/      # fase de investigación (ResearchPhase)
  pipeline/      # orquestador (runner.py, log.py)
  registry.py    # carga de conceptos desde el vault
  cli.py         # entry point
  config.yaml    # configuración (NO commitear)
  config.example.yaml
```

## Comandos

```bash
py -m pytest test/
py -m cli run --concept <id>
py -m cli run --concept <id> --force
py -m cli run --concept <id> --force-phase synthesis
py -m cli batch --concepts <ids>
BACKEND_PROVIDER=fake py -m cli run --concept <id>
```

## Convenciones

- Cada concepto tiene `workdir/.pipeline/<id>/estado.json`.
- Artefactos: sources.json, raw_research.json, synthesis.json, validation.json.
- El vault es la fuente de verdad: notas en `vault_path/<note_path>`.
- Los prompts están en `llm/prompts.py` (versionados).
- Tests usan FakeBackend + mock LLM (sin red).

## Prompts

| Prompt | Archivo | Versión | Uso |
|---|---|---|---|
| Synthesis | `llm/prompts.py:build_prompt` | 1.0.0 | Genera nota conceptual |

## Variables de entorno

- `BACKEND_PROVIDER` — `fake` o `notebooklm`.
- `GROQ_API_KEY` — API key de Groq.

## Workflow agentico

El entry point es la skill `workflow-orchestrator`. Usar los comandos:

- `/workflow <concept_id>` — ejecuta el workflow state-driven, delegando a un scope por paso.
- `/status` — muestra el estado de todos los conceptos y qué scope sigue.

Regla: el estado es la fuente de verdad; un scope por paso; guardrails explícitos.

## Lo que NO se commitea

- `config.yaml` (secrets)
- `workdir/`
- `test/.tmp-*`
- `.venv/`
