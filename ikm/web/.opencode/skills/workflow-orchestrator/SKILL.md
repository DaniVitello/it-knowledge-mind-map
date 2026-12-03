---
name: workflow-orchestrator
description: Entry point del workflow agentico del frontend. Usar SIEMPRE que se pida cambiar, arreglar, verificar o extender el frontend (grafo, notas, chat, exploracion, build, tests). Decide qué scope cargar según el dominio del cambio y delega.
---

# workflow-orchestrator (frontend) — Entry point

## Rol

Soy el **único** que decide qué scope del frontend se carga. Los scopes (graph-ui, notes-ui, chat-ui, exploration-ui) solo saben *cómo* hacer su parte.

## Diferencia con el pipeline

En `it-concept-map` el routing es por **estado persistente** (`estado.json`).
Acá el routing es por **dominio del cambio** (qué archivos/feature se pide modificar), porque el frontend no tiene estado por entidad.

## Regla de oro

> **Un dominio por paso. El scope define qué puede tocar y qué NO. Verificar con build + tests antes de terminar.**

## Tabla de routing (dominio → skill)

```
DOMINIO DEL CAMBIO              → SKILL A CARGAR        → ARCHIVOS PRINCIPALES
──────────────────────────────────────────────────────────────────────────────
Grafo 2D/3D, nodos, aristas,    → graph-ui-agent       → components/features/Graph3D,
layout, colores, posiciones        → GraphCanvas, lib/forceLayout, lib/obsidianGraph, lib/graph
──────────────────────────────────────────────────────────────────────────────
Notas, markdown, conceptos,     → notes-ui-agent       → components/ui/Markdown,
secciones, evidencia, listado      → routes/Concept, routes/Concepts, lib/release, lib/types
──────────────────────────────────────────────────────────────────────────────
Chat, preguntas, respuestas,    → chat-ui-agent        → routes/Chat, services/chatBridge,
sugerencias, enlace entidades      → services/api, lib/chatBridge.test
──────────────────────────────────────────────────────────────────────────────
Historial, vistas, journeys,    → exploration-ui-agent → hooks/useExploration, state/exploration,
IndexedDB                          → routes/Journey, routes/JourneyRecord
──────────────────────────────────────────────────────────────────────────────
Build / tests / estructura      → workflow-orchestrator (yo) → verificación global
```

## Procedimiento obligatorio

1. **Entender el dominio** del cambio (preguntar al usuario si no es evidente).
2. **Cargar una sola skill** según la tabla.
3. **Verificar guardrails**: la skill dice qué puede tocar y qué NO. Si el cambio cruza dominios → **detenerse y pedir confirmación** (ej. tocar grafo + chat requiere dos pasos).
4. **Ejecutar** el cambio dentro del scope.
5. **Verificar**:
   ```bash
   npm run build
   npm test
   ```
6. **Reportar**: dominio, archivos tocados, build OK, tests OK.

## Reglas de negocio

1. Un dominio por paso. No mezclar scopes.
2. `contracts/` es generado: no se modifica desde ningún scope.
3. `styles/` se toca solo si el cambio visual lo requiere (coordinar).
4. El frontend no modifica el vault ni el backend directamente (usa `services/`).
5. Todo cambio se verifica con build + tests antes de darlo por terminado.

## Lo que NO hacer

- No adivinar el dominio: preguntar si no está claro.
- No tocar `contracts/`.
- No mezclar dos scopes en un paso.
- No pushear (está denegado por política).
- No crear agentes custom: las skills son el mecanismo.
