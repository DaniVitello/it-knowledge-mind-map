---
name: notes-ui-agent
description: Scope de notas y contenido en el frontend. Usar cuando se trabaja con Markdown.tsx, routes/Concept.tsx, routes/Concepts.tsx, lib/release.tsx, lib/types.ts, renderizado de .md, secciones de concepto, evidencia, o visualizacion de notas.
---

# notes-ui-agent — Scope de notas y contenido

## Archivos que PUEDE tocar
- `src/components/ui/Markdown.tsx` — renderizado de markdown (wikilinks, headings, code blocks).
- `src/routes/Concept.tsx` — pagina de detalle de concepto.
- `src/routes/Concepts.tsx` — listado de conceptos.
- `src/lib/release.tsx` — carga de release (concepts, areas, relations).
- `src/lib/types.ts` — tipos de dominio del frontend.
- `src/test/static-routes.test.tsx` — tests de rutas estaticas.

## Archivos que NO puede tocar
- `src/services/` (api, chatBridge) — solo lectura.
- `src/state/`, `src/hooks/` (solo lectura).
- `src/components/Graph*`, `src/lib/forceLayout`, `src/lib/obsidianGraph` (scope de graph-ui-agent).
- `src/contracts/` (generado, no modificar).
- `src/styles/` (solo lectura).
- `ikm/` (backend, proyecto separado).
- `it-concept-map/` (proyecto separado).

## Comandos
```bash
npm run build
npm test -- --run src/test/static-routes.test.tsx
```

## Flujo interno (negocio)

```
1. Cargar release (lib/release.tsx) -> concepts, areas, relations, chunks.
2. Renderizar listado (Concepts.tsx) -> tarjetas de conceptos por area.
3. Click en concepto -> Concept.tsx -> mostrar secciones, evidencia, relaciones.
4. Markdown.tsx renderiza el .md (wikilinks -> links internos, code blocks, headings).
5. Evidencia se muestra con ProvenanceBadge (documented/general/inferred).
```

## Reglas de negocio
1. El contenido viene del release (JSON), no de archivos .md directos en runtime (por ahora).
2. Los wikilinks `[[...]]` se convierten en links internos a otros conceptos.
3. Las secciones del contrato (Objetivo, Ideas clave, etc.) se renderizan con headings `##`.
4. El bloque AI (`ai:start/ai:end`) no se muestra al usuario (solo el contenido).

## Tests
- `src/test/static-routes.test.tsx` — Privacy, NotFound, etc.
- `src/test/journey.test.tsx` — Journey interactivo.

## Lo que NO hacer
- No modificar `services/`, `state/`, `hooks/`, `components/Graph*`.
- No modificar `contracts/` (generado).
- No llamar al backend directamente (usar services/).
- No agregar logica de negocio al componente de renderizado.
"@
Write-Host "written"