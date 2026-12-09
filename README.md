# IT Knowledge Map

[![CI](https://github.com/DaniVitello/it-knowledge-mind-map/actions/workflows/ci.yml/badge.svg)](https://github.com/DaniVitello/it-knowledge-mind-map/actions/workflows/ci.yml)

**Un vault de Obsidian con 255 conceptos de ingeniería de software + un pipeline agentico que investiga, sintetiza y publica notas con trazabilidad.**

Las notas son la unidad de conocimiento. El producto es el mapa de relaciones entre ellas, navegable en 2D/3D con un chat que responde sobre el vault.

---

## Quickstart

```powershell
# Clonar
git clone https://github.com/DaniVitello/it-knowledge-mind-map.git
cd it-knowledge-map

# Pipeline (v1)
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r it-concept-map/requirements.txt

# Correr un concepto con backend fake (sin credenciales)
$env:BACKEND_PROVIDER = "fake"
py it-concept-map/cli.py run --concept frontend-01-internet-web

# Tests
py -m pytest it-concept-map/test/
```

Para el frontend (v2):
```bash
cd ikm/web
npm install
npm run dev
```

> Las credenciales de Groq / NotebookLM se configuran afuera del repo (`config.yaml` está en `.gitignore`; usar `config.example.yaml` como plantilla).

---

## Qué hay en este repo

| Ruta | Qué contiene |
|---|---|
| `ikm/` | Producto actual (v2): contratos, pipeline de contenido, API de chat y frontend web |
| `ikm/web/` | Frontend React/Vite: grafo 2D/3D, notas, chat y journeys |
| `it-concept-map/` | Pipeline v1 (legacy): research → synthesis → validation → writing |
| `docs/` | Documentación: diseño, auditorías y explicación por área (`docs/explicaciones/v2/`) |
| `data/archive/` | Fuentes `.txt` por área (referencia) |
| `render.yaml` | Blueprint del backend FastAPI en Render |
| `PROJECT_MAP.md` | Qué va al remoto y qué queda local (leer antes de mover archivos) |
| `IT-Mind-Map/` | El vault de Obsidian. **Solo local**: está en `.gitignore`, no va al remoto |
| `.opencode/`, `.agents/` | Configuración local del agente (ignorada por git) |

---

## Arquitectura

```
Vault de Obsidian (.md)
        │
        ▼
Research (NotebookLM)  →  Synthesis (Groq)  →  Validation  →  Writer (atómico)
        │                                                          │
        └──────────── estado.json / run.jsonl ◄───────────────────┘
                              │
                              ▼
                   ikm API (chat sobre el release)
                              │
                              ▼
                   Frontend: grafo 3D + notas + chat
```

Cada fase deja artefactos en `workdir/.pipeline/<id>/` y transiciona un estado persistente. Si una fase falla, al re-corret retoma desde el último estado válido. El writer reemplaza solo el bloque `ai:start / ai:end` y detecta ediciones manuales mediante hash.

---

## Workflow agentico

El proyecto está organizado en **15 scopes**, cada uno con una skill en `.opencode/skills/<scope>/SKILL.md` que define qué puede tocar y qué no:

| Proyecto | Scopes |
|---|---|
| `it-concept-map` | sources, synthesis, validation, writer, state, pipeline, registry, areas, models, cli |
| `ikm/web` | graph-ui, notes-ui, chat-ui, exploration-ui |
| `ikm` | ikm-backend |

El orquestador (`pipeline/runner.py`) consulta el estado y delega a cada scope en el momento indicado. Las reglas transversales están en `AGENTS.md`.

---

## Calidad

- **CI:** `.github/workflows/ci.yml` — job v1 (compileall, ruff, pytest) + job v2 (pytest de `ikm`, smoke de imports, tests y build del frontend, e2e Playwright).
- **Tests:** 127 backend (`ikm/tests`), 74 frontend (Vitest), 5 e2e (Playwright).
- **Sin secretos en el árbol actual:** `config.yaml` y credenciales quedan fuera del repo. La historia antigua de git sí contiene secretos: ver `CHANGELOG.md` y `PROJECT_MAP.md` §5.

---

## Documentación

- [Mapa del proyecto](PROJECT_MAP.md) — qué va al remoto y qué queda local
- [Explicaciones por área (v2)](docs/explicaciones/v2/README.md)
- [Arquitectura por capas](docs/)
- [Auditoría spec vs implementación](docs/auditoria_spec_vs_impl.md)
- [Decisiones](ikm/docs/decisions/)

---

## Uso

Proyecto personal. El vault es la fuente de verdad; el código del pipeline se puede reutilizar, pero las notas son parte de un estudio individual.

## Licencia

MIT — ver [LICENSE](LICENSE).
