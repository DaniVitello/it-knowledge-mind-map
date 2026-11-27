---
name: ikm-backend-agent
description: Scope del backend ikm (chat + content). Usar cuando se trabaja con ikm/api/chat/orchestrator.py, ikm/api/llm/prompts.py (P1/P2), ikm/content/* (parse, graph, release_build), auth, limits, abuse tracking, o el pipeline de contenido de IT Knowledge Map v2.
---

# ikm-backend-agent — Scope del backend ikm

## Archivos que PUEDE tocar
- `ikm/api/chat/orchestrator.py` — pipeline de consulta L0-L11 (P1).
- `ikm/api/llm/prompts.py` — render_p1, render_p2, PROMPT_VERSION.
- `ikm/api/llm/adapter.py` — LLMAdapter (Groq).
- `ikm/api/auth/*` — OIDC, sessions, CSRF.
- `ikm/api/limits/*` — quotas, budget, abuse tracking.
- `ikm/api/retrieval/*` — BM25, entities, graph_expand, journey_expand.
- `ikm/api/verify/verifier.py` — verificacion de respuestas.
- `ikm/content/*` — parse, graph, relations, release_build, derivados, package.
- `ikm/areas/*.yaml` — configuracion de areas.
- `ikm/contracts/*` — schemas generados.
- `ikm/tests/*` — tests del backend.

## Archivos que NO puede tocar
- `it-concept-map/` (proyecto separado).
- `ikm/web/` (frontend, solo via API).

## Comandos
```bash
cd ikm
py -m pytest tests/ -q
py -m uvicorn api.main:app --reload
cat api/llm/prompts.py
```

## Flujo interno (negocio)

### Chat (P1)
```
1. Orquestador.procesar_consulta(user_id, ip, message, release_id)
   a. L0-L3: validacion, limites, alcance (smalltalk/out/in_project)
   b. L4: recuperacion (BM25 + expansion por grafo + journey)
   c. L5: reserva de presupuesto
   d. L6: armar prompt (render_p1)
   e. L7: llamar LLM (Groq)
   f. L8: verificacion (verifier)
   g. L9: composicion
   h. L10: contabilidad
   i. L11: respuesta (blocks, suggestions, sources)
```

### Content pipeline
```
1. Parse: leer .md del vault -> conceptos.
2. Graph: construir grafo (nodos + relaciones).
3. Relations: dedup, validacion.
4. Release build: generar release/ (areas.json, chunks.json, graph.json, relations.json, concepts/*.json).
5. Derivados: client-index, lexical-index, graph-positions.
6. Package: empaquetar para deploy.
```

## Prompts
| Prompt | Archivo | Version | Uso |
|---|---|---|---|
| P1 | `api/llm/prompts.py:render_p1` | 1.0.0 | Chatbot (chat con el vault) |
| P2 | `api/llm/prompts.py:render_p2` | 1.0.0 | Borrador de explicacion de relaciones (diferido) |

## Reglas de negocio
1. P1 responde solo sobre ingenieria de software e IT Knowledge Map.
2. P1 etiqueta cada bloque: documented (cita chunk_id), general (sin cita), inferred (asociacion propia).
3. P1 no inventa decisiones, implementaciones, resultados, fechas, archivos, herramientas ni relaciones.
4. P2 esta diferido (stub en content/relations.py).
5. El content pipeline genera el release que consume el frontend.

## Tests
- `ikm/tests/` — tests de auth, chat, contracts, graph, identity, integration, llm, pipeline, release, service, verify.
- Deben usar fixtures y FakeBackend.

## Lo que NO hacer
- No modificar `it-concept-map/` (proyecto separado).
- No modificar `ikm/web/` (frontend, solo via API).
- No cambiar P1/P2 sin actualizar PROMPT_VERSION.
- No tocar el vault directamente (eso es writer en it-concept-map).
"@
Write-Host "written"