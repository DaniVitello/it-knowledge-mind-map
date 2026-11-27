# AGENTS.md — it-concept-map

## Que es este proyecto

Pipeline que genera notas conceptuales de ingenieria de software a partir de investigacion (NotebookLM) + LLM (Groq), y las escribe en un vault de Obsidian.

## Estructura

```
it-concept-map/
  models/        # contratos (ConceptMeta, Synthesis, ...)
  state/         # persistencia de estado (estado.json por concepto)
  areas/         # contexto por area (roles, framing, preguntas)
  sources/       # backend NotebookLM + FakeBackend
  llm/           # adapter Groq + prompts centralizados (llm/prompts.py)
  synthesis/     # generacion de notas (SynthesisPhase)
  validation/    # review/validacion (ValidationPhase)
  writer/        # escritura atomica al vault (writer.py)
  research/      # fase de investigacion (ResearchPhase)
  pipeline/      # orquestador (runner.py, log.py)
  registry.py    # carga de conceptos desde el vault
  cli.py         # entry point
  config.yaml    # configuracion (NO commitear, tiene secrets)
  config.example.yaml  # plantilla de config
```

## Comandos

```bash
# Correr un concepto
py -m main.cli run --concept <id>

# Correr batch
py -m main.cli batch

# Tests
py -m pytest test/

# Backend fake (sin red)
BACKEND_PROVIDER=fake py -m main.cli run --concept <id>
```

## Convenciones

- Cada concepto tiene un `estado.json` en `workdir/.pipeline/<id>/`.
- Los artefactos se guardan en `workdir/.pipeline/<id>/` (sources.json, raw_research.json, synthesis.json, validation.json).
- El vault es la fuente de verdad: las notas se escriben en `vault_path/<note_path>`.
- Los prompts LLM estan centralizados en `llm/prompts.py` (versionados con PROMPT_VERSION).
- Tests usan `FakeBackend` (sin red) y mock LLM.

## Prompts

| Prompt | Archivo | Version | Uso |
|---|---|---|---|
| Synthesis | `llm/prompts.py:build_prompt` | 1.0.0 | Genera la nota conceptual a partir de la investigacion |

## Variables de entorno

- `BACKEND_PROVIDER` — `fake` o `notebooklm` (default: fake).
- `GROQ_API_KEY` — API key de Groq para el LLM.

## Lo que NO se commitea

- `config.yaml` (secrets)
- `workdir/` (artefactos generados)
- `test/.tmp-*` (temp de tests)
- `.venv/`
"@
Write-Host "written"