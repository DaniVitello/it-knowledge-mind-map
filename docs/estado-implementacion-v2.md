# Estado de implementación v2 — IT Knowledge Map

> Documento para agentes (Hermes u otros) que continúen el trabajo. Resume qué se completó, qué queda pendiente y cómo probar.

**Última actualización:** 2026-11-19
**Proyecto:** `C:\Users\DGVit\Proyectos\IT Career\`
**Pipeline v2:** `ikm/` (NO usar `it-concept-map/` que es v1)

---

## 1. Lo que SÍ está implementado y funciona

### Plano de contenido (L1) — pipeline `ikm/content/`

| Capa | Archivo | Estado | Detalle |
|------|---------|--------|---------|
| C0 Inventario | `ikm/content/inventory.py` | ✅ Funcional | Inventario + escaneo de secretos/PII/rutas |
| C1 Parseo | `ikm/content/parse.py` | ✅ Funcional | Frontmatter, zonas, WikiLinks, marcas, fuentes |
| C2 Identidad | `ikm/content/identity.py` | ✅ Funcional | Asigna uid, detecta renombres, registry YAML |
| C3 Grafo | `ikm/content/graph.py` | ✅ Funcional | Resuelve WikiLinks → relaciones dirigidas, cross_area |
| C4 Relaciones | `ikm/content/relations.py` | ✅ Funcional | Tipo (marca explícita o untyped), explicación quoted |
| C5 Journey | `ikm/content/journey.py` | ✅ Stub | Valida registros, procesa evidencias (imagen/video/doc/enlace) |
| C6 Vínculos | `ikm/content/links.py` | ✅ Stub | Genera journey/links.json |
| C7 Compuerta | `ikm/content/gate.py` | ✅ Funcional | Checks bloqueantes (canario, referencias, esquemas, conteos, integridad vault) |
| C8 Derivados | `ikm/content/derivados.py` | ✅ Funcional | Chunks, BM25, índice cliente, posiciones grafo |
| C9 Empaquetado | `ikm/content/package.py` | ✅ Funcional | manifest.json, hashes, release_id |
| Runner | `ikm/content/runner.py` | ✅ Stub | Orquestador con reintentos |
| CLI | `ikm/content/cli.py` | ✅ Funcional | inventory, parse, identity, graph, package, release build/diff/publish/resume |
| Release build | `ikm/content/release_build.py` | ✅ Funcional | Encadena C0→C9, produce release completo |

**Comando principal:**
```bash
cd "C:\Users\DGVit\Proyectos\IT Career"
$env:PYTHONPATH = "C:\Users\DGVit\Proyectos\IT Career"
py -m ikm.content.cli release build
```
Produce: `ikm/workdir/releases/<release_id>/manifest.json` con 255 conceptos, 472 relaciones únicas (913 aristas dirigidas antes del dedup), 2295 chunks.

### Plano de servicio (L2-L3) — `ikm/api/`

| Módulo | Archivos | Estado | Detalle |
|--------|----------|--------|---------|
| Release loader | `ikm/api/release/loader.py` | ✅ Funcional | Carga manifest, valida hashes y schema_version |
| Auth OIDC | `ikm/api/auth/oidc.py` | ✅ Stub | Flujo PKCE, verificación ID token (stub) |
| Auth sessions | `ikm/api/auth/sessions.py` | ✅ Stub | SessionManager con crear/validar/revocar |
| Auth CSRF | `ikm/api/auth/csrf.py` | ✅ Stub | CSRFValidator con origin + token |
| Limits quotas | `ikm/api/limits/quotas.py` | ✅ Stub | QuotaManager con todos los checks baratos |
| Limits budget | `ikm/api/limits/budget.py` | ✅ Stub | BudgetManager con reserva/contabilidad |
| Limits abuse | `ikm/api/limits/abuse.py` | ✅ Stub | AbuseTracker con offtopic/cuentas nuevas |
| Retrieval entities | `ikm/api/retrieval/entities.py` | ✅ Stub | enlazar_entidades (exacto + substring) |
| Retrieval BM25 | `ikm/api/retrieval/bm25.py` | ✅ Funcional | BM25Index con score y buscar |
| Retrieval graph_expand | `ikm/api/retrieval/graph_expand.py` | ✅ Stub | Expansión por grafo (caminos + vecinos) |
| Retrieval journey_expand | `ikm/api/retrieval/journey_expand.py` | ✅ Stub | Expansión al Journey (2 chunks) |
| Verify | `ikm/api/verify/verifier.py` | ✅ Stub | ResponseVerifier con V1-V10 |
| LLM adapter | `ikm/api/llm/adapter.py` | ✅ Stub | LLMAdapter (OpenAI-compatible) |
| LLM prompts | `ikm/api/llm/prompts.py` | ✅ Stub | render_p1, render_p2 |
| Chat orchestrator | `ikm/api/chat/orchestrator.py` | ✅ Stub | ChatOrchestrator L0-L11 |
| Chat scope | `ikm/api/chat/scope.py` | ✅ Stub | clasificar_alcance |
| FastAPI app | `ikm/api/main.py` | ✅ Stub | Endpoints /health, /api/release, /api/graph, /api/concepts/{uid}, /api/chat |

**Levantar backend:**
```bash
cd "C:\Users\DGVit\Proyectos\IT Career"
$env:PYTHONPATH = "C:\Users\DGVit\Proyectos\IT Career"
py -m uvicorn ikm.api.main:app --reload --port 8000
```

### Contratos (L0) — `ikm/contracts/`

| Archivo | Estado |
|---------|--------|
| `ikm/contracts/ids.py` | ✅ Funcional (nuevo_uid, uid_relacion, slugify) |
| `ikm/contracts/utils.py` | ✅ Funcional (hashes, escritura atomica, cache) |
| `ikm/contracts/config.py` | ✅ Funcional (FeatureFlags, LimitsConfig, PlanModelo, Config) |
| `ikm/contracts/errors.py` | ✅ Funcional (AbortStage, etc.) |
| `ikm/contracts/release.py` | ✅ Funcional (Concept, Relation, JourneyRecord, Evidence, etc.) |
| `ikm/contracts/service.py` | ✅ Funcional (User, Session, Message, etc.) |
| `ikm/contracts/generate.py` | ✅ Existe |
| `ikm/contracts/validate.py` | ✅ Existe |

### Evaluación (L5) — `ikm/eval/`

| Archivo | Estado |
|---------|--------|
| `ikm/eval/retrieval.py` | ✅ Funcional (medir_recall_at_8, evaluar_reglas_duras) |
| `ikm/eval/run.py` | ✅ Funcional (ejecutar_evaluacion, generar_reporte_markdown) |

### Frontend (L4) — `ikm/web/`

| Archivo | Estado |
|---------|--------|
| `ikm/web/package.json` | ✅ Creado |
| `ikm/web/src/main.tsx` | ✅ Creado |
| `ikm/web/src/App.tsx` | ✅ Creado (2 rutas stub) |
| `ikm/web/README.md` | ✅ Creado |
| `vite.config.ts` | ❌ No existe |
| `tailwind.config.ts` | ❌ No existe |
| `index.html` | ❌ No existe |
| Componentes (grafo, ficha, chatbot) | ❌ No existen |

### Tests — `ikm/tests/`

| Archivo | Tests | Estado |
|---------|-------|--------|
| `test_contracts.py` | 6 | ✅ Passing |
| `test_identity.py` | 4 | ✅ Passing |
| `test_graph.py` | 5 | ✅ Passing |
| `test_pipeline.py` | 5 | ✅ Passing |
| `test_service.py` | 10 | ✅ Passing |
| `test_verify.py` | 6 | ✅ Passing |
| `test_llm.py` | 5 | ✅ Passing |
| `test_chat.py` | 7 | ✅ Passing |
| `test_release.py` | 4 | ✅ Passing |
| `test_integration.py` | 1 | ✅ Passing |
| **Total** | **93** | **✅ All passing** |

### Áreas — `ikm/areas/`

10 archivos YAML (uno por área): software-engineering, frontend, backend, database, networking, os-linux, ai-engineering, ux-ui, product-management, project-management.

### Config

- `ikm/config.example.yaml` — configuración de ejemplo (secrets vacíos)
- `ikm/contracts/config.py` — Config Pydantic con feature flags, límites, plan modelo

---

## 2. Lo que NO está implementado (pendiente)

### Funcionalidad real (no stubs)

1. **Journey (C5/C6)** — Sin registros curados. El material del Development Journey no está relevado. Los registros los escribe el autor manualmente.
2. **Backend conectado a Postgres** — Los módulos de auth/limits usan dicts en memoria, no Postgres.
3. **LLM real** — El adaptador LLM usa openai pero no está conectado a Groq con credenciales reales.
4. **Retrieval real** — BM25 funciona sobre chunks, pero no está integrado con el release real (carga chunks del release).
5. **Chat orquestador completo** — Es un stub que hace echo. Falta integración con retrieval + LLM + verify.
6. **Frontend React** — Solo esqueletos. Falta proyecto Vite real con componentes.

### Infraestructura

7. **FastAPI app** — Existe pero los endpoints son stubs (no sirven datos reales del release).
8. **Frontend build** — No hay `npm install` ni build configurado.
9. **Deploy** — No hay scripts de deploy ni CI.

---

## 3. Cómo probar lo que funciona

### Pipeline (genera release completo)

```bash
cd "C:\Users\DGVit\Proyectos\IT Career"
$env:PYTHONPATH = "C:\Users\DGVit\Proyectos\IT Career"
py -m ikm.content.cli release build
```

### Tests

```bash
cd "C:\Users\DGVit\Proyectos\IT Career"
$env:PYTHONPATH = "C:\Users\DGVit\Proyectos\IT Career"
py -m pytest ikm/tests/ -q
```

### Backend FastAPI

```bash
cd "C:\Users\DGVit\Proyectos\IT Career"
$env:PYTHONPATH = "C:\Users\DGVit\Proyectos\IT Career"
py -m uvicorn ikm.api.main:app --reload --port 8000
# Probar: http://localhost:8000/health
# Probar: http://localhost:8000/api/release
# Probar: http://localhost:8000/api/graph
```

### Comandos individuales del pipeline

```bash
py -m ikm.content.cli inventory    # C0
py -m ikm.content.cli parse         # C1
py -m ikm.content.cli identity     # C2
py -m ikm.content.cli graph        # C3
py -m ikm.content.cli package      # C9
```

---

## 4. Estructura de archivos

```
ikm/
├── contracts/          # L0: contratos Pydantic, config, errors, utils, ids
├── content/            # L1: pipeline C0-C9, runner, CLI, release_build
│   ├── pipeline.py     # Reglas comunes (ContentRunner, ejecutar_etapa)
│   ├── inventory.py    # C0
│   ├── parse.py        # C1
│   ├── identity.py     # C2
│   ├── graph.py        # C3
│   ├── relations.py    # C4
│   ├── journey.py      # C5
│   ├── links.py        # C6
│   ├── gate.py         # C7
│   ├── derivados.py    # C8
│   ├── package.py      # C9
│   ├── runner.py       # Orquestador
│   ├── cli.py          # CLI
│   └── release_build.py # Encadena C0-C9
├── api/                # L2-L3: backend de servicio
│   ├── main.py         # FastAPI app
│   ├── release/loader.py
│   ├── auth/           # oidc, sessions, csrf
│   ├── limits/         # quotas, budget, abuse
│   ├── retrieval/      # entities, bm25, graph_expand, journey_expand
│   ├── verify/         # verifier
│   ├── llm/            # adapter, prompts
│   └── chat/           # orchestrator, scope
├── web/                # L4: frontend (esqueleto)
│   ├── package.json
│   ├── src/main.tsx
│   ├── src/App.tsx
│   └── README.md
├── eval/               # L5: evaluación
│   ├── retrieval.py
│   └── run.py
├── tests/              # 93 tests passing
├── areas/              # 10 YAML configs por área
├── fixtures/vault/     # Vault de prueba
├── workdir/            # Estado y artefactos (gitignored)
│   ├── parsed/         # 255 parsed concepts
│   ├── identity-registry.yml
│   ├── graph.json
│   ├── relations.json
│   ├── derivados/      # chunks, indices, posiciones
│   └── releases/       # releases generados
├── config.example.yaml
└── workdir/run.json    # Log de ejecución

docs/
├── explicacion del proyecto por capas v2.md  # Guía de implementación (23 capas)
├── estado-implementacion-v2.md               # Este documento
└── ...

.agents/skills/ (o .opencode/skills/)
└── ikm-v2-layer-coder/SKILL.md  # Skill para implementar capas
```

---

## 5. Referencias clave

- **Diseño técnico:** `C:\Users\DGVit\Downloads\diseno-tecnico-pipeline-v2.md`
- **Capas v2:** `docs/explicacion del proyecto por capas v2.md`
- **Skill:** `.opencode/skills/ikm-v2-layer-coder/SKILL.md`
- **Reglas del proyecto:** `AGENTS.md`
- **Vault:** `IT-Mind-Map/` (255 conceptos, 10 áreas)

---

## 6. Próximos pasos recomendados (para Hermes)

1. **Conectar FastAPI con release real** — los endpoints ya cargan el release, pero no sirven datos reales de conceptos/grafo
2. **Implementar frontend React** — crear proyecto Vite real, componentes (grafo 2D, ficha, chatbot)
3. **Conectar chatbot con LLM real** — Groq con gpt-oss-120b
4. **Curar Journey** — el usuario debe crear registros en `ikm/workdir/journey/`
5. **Tests de integración** — end-to-end con backend + frontend
6. **Deploy** — scripts de deploy, CI

---

## 7. Reglas importantes

- Usar `py`, nunca `python` ni `python3`
- Encoding UTF-8 sin BOM
- No tocar `.venv/`, `node_modules/`, `.git/`
- No modificar `config.yaml` (secrets)
- Solo lectura sobre el vault `IT-Mind-Map/`
- Escribir en `ikm/` para v2 (NO en `it-concept-map/` que es v1)
- Cada lote en una rama de git + commit local
- Push solo con confirmación explícita
PYEOF