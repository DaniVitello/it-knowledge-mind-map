---
name: graph-ui-agent
description: Scope del grafo 2D/3D del frontend. Usar cuando se trabaja con Graph3D.tsx, GraphCanvas.tsx, forceLayout.ts, obsidianGraph.ts, graph.ts, layout de nodos, aristas, clustering, o visualizacion del grafo.
---

# graph-ui-agent — Scope del grafo

## Archivos que PUEDE tocar
- `src/components/features/Graph3D.tsx` — renderizado 3D (Three.js).
- `src/components/GraphCanvas.tsx` — canvas 2D (D3).
- `src/lib/forceLayout.ts` — layout force-directed.
- `src/lib/obsidianGraph.ts` — construccion del grafo estilo Obsidian.
- `src/lib/graph.ts` — utilidades de grafo (adjacency, shortestPath, neighborsOf, etc.).
- `src/lib/obsidianColors.ts` — colores por area.
- `src/test/*.test.ts` relacionados a grafo.
- `src/test/static-routes.test.tsx` (si toca rutas de grafo).

## Archivos que NO puede tocar
- `src/services/` (api, chatBridge) — solo lectura.
- `src/state/`, `src/hooks/` (solo lectura).
- `src/routes/` (solo lectura, excepto GraphPage si es necesario).
- `src/contracts/` (generado, no modificar).
- `src/styles/` (solo lectura).
- `ikm/` (backend, proyecto separado).
- `it-concept-map/` (proyecto separado).

## Comandos
```bash
npm run build
npm test -- --run src/lib/graph.test.ts
npm test -- --run src/lib/forceLayout.test.ts
npm test -- --run src/lib/obsidianGraph.test.ts
```

## Flujo interno (negocio)

```
1. Cargar release (lib/release.tsx) -> concepts + relations + areas.
2. Construir grafo (obsidianGraph.ts): nodos = conceptos, aristas = wikilinks/relaciones.
3. Layout (forceLayout.ts): posicionar nodos en 2D/3D.
4. Renderizar (Graph3D.tsx / GraphCanvas.tsx): dibujar nodos, aristas, interaccion.
5. Interaccion: click en nodo -> navegar a concepto; hover -> tooltip; zoom/pan.
```

## Reglas de negocio
1. El grafo se construye a partir de datos del release (concepts + relations), no de archivos .md directamente en runtime.
2. Los nodos tienen: uid, title, area, kind (concept/area/root).
3. Las aristas tienen: uid, from, to, type (prereq/dependiente/complementario).
4. El layout es determinista (seed fijo) para que el grafo sea reproducible.
5. El 3D usa Three.js; el 2D usa D3 (force simulation).
6. No modificar datos del backend desde el frontend.

## Tests
- `src/lib/graph.test.ts` — utilidades de grafo.
- `src/lib/forceLayout.test.ts` — layout.
- `src/lib/obsidianGraph.test.ts` — construccion del grafo.
- `src/test/static-routes.test.tsx` — rutas de grafo.

## Lo que NO hacer
- No modificar `services/`, `state/`, `hooks/`, `routes/` (excepto GraphPage si es necesario).
- No modificar `contracts/` (generado).
- No llamar al backend directamente (usar services/).
- No agregar logica de negocio al componente de renderizado.
"@
Write-Host "written"