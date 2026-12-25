# IT Knowledge Map — Agent Guidelines

## Objetivo del proyecto

Vault de Obsidian con ~255 conceptos de carrera IT. Cada concepto es un `.md`
con información verificada, estructurada y conectada con vecinos del vault.

El pipeline automatiza la investigación, síntesis, validación y escritura de
cada concepto, usando NotebookLM como backend de investigación.

## v2 — rebuild `ikm/` (por capas)

> El trabajo v2 NO usa el pipeline v1 (`it-concept-map/`); vive en `ikm/`.
> **Guía de implementación authoritative del agente:** `docs/explicacion del proyecto por capas v2.md` (Capas 0–22 + 20a/b, ordenadas por entregas del Apéndice A del diseño v3). Leela PRIMERO.
> **Diseño base:** `docs/diseno-tecnico-pipeline-v3.md`.
> **Orden:** el sitio navegable sin backend es el primer corte publicable (Entrega 1), antes del Journey completo y del chatbot. El frontend base depende solo del release, no de la API.
> **Reglas:** vault `IT-Mind-Map/` solo lectura; no tocar `it-concept-map/` sin orden; rama por capa + commit local; push solo con confirmación explícita; una capa por sesión, verificar antes de avanzar; handoff en `ikm/PROJECT_STATE_v2.md`; HTTP API de OpenCode (0 tokens), nunca CLI/TUI.

## Entorno

- OS: Windows 11
- Python: usar siempre el launcher `py` (nunca `python` ni `python3`)
- Terminales: PowerShell, CMD, GitBash
- Editor: VS Code
- Proyecto real: `C:\Users\DGVit\Proyectos\IT Career\`

## Estructura

```
IT Career/
├── it-concept-map/     # Pipeline
│   ├── main/           # Core (backend, cli, research, runner, state, synthesis, validation, writer, models, registry, areas, llm_groq, log)
│   ├── exe/            # Scripts de ejecución (run_pipeline, retry_failed, pilot, eval_concept, run_*)
│   ├── test/           # Tests
│   ├── utility/        # Scripts auxiliares (review_concepts, mark_issues_failed, diagnose, monitor, audit, etc.)
│   ├── areas/          # Config de áreas (YAML)
│   ├── workdir/        # Estado y artefactos (gitignored)
│   └── config.yaml     # Config (gitignored, con secrets)
├── IT-Mind-Map/        # Vault de Obsidian (conceptos generados)
├── data/archive/       # Fuentes .txt por área (conservadas como referencia)
├── docs/               # Documentación (archive/, explicaciones/, fix-capas/)
├── scripts/archive/    # Scripts one-off históricos
└── AGENTS.md           # Este archivo
```

## Comandos

### Pipeline

- `py exe\run_pipeline.py --area "AREA" --limit N` — procesar N conceptos de un área
- `py exe\run_pipeline.py --concept "ID" --force` — re-procesar un concepto específico
- `py exe\retry_failed.py` — reintentar conceptos en estado failed
- `py cli.py check` — qué falta para poder correr (no gasta cuota)
- `py cli.py plan` — qué haría una corrida, por fase, sin ejecutar
- `py cli.py add "TÍTULO" --area "ÁREA"` — crear la nota de un concepto que falta
- `py cli.py approve "ID"` — conservar una nota editada a mano
- `py cli.py status` — estado en tiempo real de todos los conceptos
- `py cli.py status <id>` — detalle de un concepto
- `py utility\review_concepts.py --vault "IT-Mind-Map"` — revisar calidad de todos los conceptos
- `py utility\mark_issues_failed.py` — marcar conceptos con issues como failed
- `py utility\diagnose.py --concept ID` — diagnosticar fallo de un concepto
- `pytest` — ejecutar tests

### Áreas válidas

Software Engineering, Frontend, Backend, Database / Data Analytics,
Networking / Internet, Operating Systems / Linux, AI Engineering,
UX / UI, Product Management, Project Management.

## Reglas de operación

1. **No borrar ni modificar archivos sin orden explícita.**
2. **Git push:** dry-run primero o push manual. Nunca push directo sin confirmación.
3. **No matar procesos ni limpiar directorios** sin verificar estado primero. Usar `status` y `retry`.
4. **No modificar código del pipeline** sin orden. Solo ejecutar.
5. **Cada lote en una rama de git + commit local** como punto de retorno.
6. **Push manual** — nunca automático.

## Restricciones

- No tocar `.venv/`, `node_modules/`, `.git/`.
- No modificar `config.yaml` (contiene secrets). Usar `config.example.yaml` para compartir.
- No borrar archivos del vault (`IT-Mind-Map/`) sin orden explícita.
- No borrar fuentes (`data/archive/*.txt`) sin orden explícita.

## Convenciones de código

- Python: usar `py`, nunca `python` ni `python3`.
- Encoding: UTF-8 sin BOM.
- Imports: relativos dentro de `main/`, `sys.path` insert en `exe/`, `test/`, `utility/`.
- Commits: en español, formato `tipo: descripción` (feat, fix, refactor, docs).
- No modificar dependencias en `.venv/` ni `node_modules/`.

## Recovery

- Si un concepto falla: `py utility\diagnose.py --concept ID`
- Si hay conceptos failed: `py exe\retry_failed.py`
- Si el pipeline se corta: el estado se guarda en `workdir/concepts/<id>/estado.json`. Repetir el mismo comando: retoma en la fase que faltaba.
- Si se agota la cuota o vencen las credenciales, el lote queda en pausa (salida 2) sin marcar fallidos. Repetir el comando cuando se resuelva.
## Scopes / Skills (orientacion agentica)

### it-concept-map (10 scopes)
| Scope | Archivos | Descripcion |
|---|---|---|
| sources-agent | sources/, research/ | Fuentes e investigacion |
| synthesis-agent | synthesis/, llm/ | Generacion de notas |
| validation-agent | validation/ | Review/validacion |
| writer-agent | writer/ | Escritura atomica en vault |
| state-agent | state/ | Estado y persistencia |
| pipeline-agent | pipeline/ | Orquestador |
| registry-agent | registry.py | Carga de conceptos |
| areas-agent | areas/ | Contexto por area |
| models-agent | models/ | Contratos y tipos |
| cli-agent | cli.py | Entry point CLI |

### ikm/web (4 scopes)
| Scope | Archivos | Descripcion |
|---|---|---|
| graph-ui-agent | components/Graph*, lib/forceLayout, lib/obsidianGraph, lib/graph | Grafo 2D/3D |
| notes-ui-agent | components/ui/Markdown, routes/Concept*, lib/release, lib/types | Notas y contenido |
| chat-ui-agent | routes/Chat, services/*, lib/chatBridge | Chat con backend |
| exploration-ui-agent | hooks/, state/, routes/Journey* | Exploracion e historial |

### ikm (1 scope)
| Scope | Archivos | Descripcion |
|---|---|---|
| ikm-backend-agent | ikm/api/, ikm/content/ | Backend ikm (chat + content pipeline) |

### Regla
- Cada agente carga la skill del scope en el que trabaja.
- La skill define que puede tocar y que NO puede tocar.
- No se crean 15 agents custom: se usan skills como contexto de scope.
