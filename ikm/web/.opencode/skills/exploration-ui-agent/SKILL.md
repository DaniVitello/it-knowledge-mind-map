---
name: exploration-ui-agent
description: Scope de exploracion e historial en el frontend. Usar cuando se trabaja con hooks/useExploration.tsx, state/exploration.ts, routes/Journey.tsx, routes/JourneyRecord.tsx, IndexedDB, historial de vistas, journeys interactivos, o registro de vistas.
---

# exploration-ui-agent — Scope de exploracion e historial

## Archivos que PUEDE tocar
- `src/hooks/useExploration.tsx` — `ExplorationProvider`, `useExploration`, `useRecordView`.
- `src/state/exploration.ts` — `appendView`, `emptyState`, `loadExploration`, `pruneUnknown`, `saveExploration`, `clearExploration`, `HISTORY_CAP`.
- `src/routes/Journey.tsx` — journeys interactivos.
- `src/routes/JourneyRecord.tsx` — detalle de journey.
- `src/lib/exploration.test.ts` — tests de exploration.

## Archivos que NO puede tocar
- `src/components/Graph*`, `src/lib/forceLayout`, `src/lib/obsidianGraph` (scope de graph-ui-agent).
- `src/routes/Concept.tsx`, `src/components/ui/Markdown.tsx` (scope de notes-ui-agent).
- `src/routes/Chat.tsx`, `src/services/*` (scope de chat-ui-agent).
- `src/contracts/` (generado, no modificar).
- `src/styles/` (solo lectura).
- `ikm/` (backend, proyecto separado).
- `it-concept-map/` (proyecto separado).

## Comandos
```bash
npm run build
npm test -- --run src/lib/exploration.test.ts
npm test -- --run src/test/journey.test.tsx
```

## Flujo interno (negocio)

```
1. ExplorationProvider carga estado desde IndexedDB (loadExploration).
2. pruneUnknown elimina vistas de conceptos/areas que ya no existen.
3. useRecordView registra una vista al montar/cambiar foco.
4. appendView agrega la vista al historial (idempotente para vistas consecutivas identicas).
5. Journey.tsx muestra journeys interactivos (pasos guiados).
6. JourneyRecord.tsx muestra detalle de un journey.
```

## Reglas de negocio
1. El historial se persiste en IndexedDB (no en el backend).
2. `pruneUnknown` elimina vistas de conceptos/areas eliminados.
3. `useRecordView` es idempotente para vistas consecutivas identicas.
4. `HISTORY_CAP` limita el tamano del historial.
5. No modificar datos del vault desde la exploracion.

## Tests
- `src/lib/exploration.test.ts` — appendView, emptyState, pruneUnknown, etc.
- `src/test/journey.test.tsx` — Journey interactivo.

## Lo que NO hacer
- No modificar `components/Graph*`, `services/`, `routes/Concept*`, `routes/Chat`.
- No modificar `contracts/` (generado).
- No agregar logica de negocio al componente de renderizado.
"@
Write-Host "written"