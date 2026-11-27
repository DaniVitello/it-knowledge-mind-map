---
name: chat-ui-agent
description: Scope del chat en el frontend. Usar cuando se trabaja con routes/Chat.tsx, services/chatBridge.ts, services/api.ts, chat con el backend, envio de preguntas, respuestas (blocks, suggestions), enlace de entidades, expansion por grafo, o glosario ES->EN.
---

# chat-ui-agent — Scope del chat

## Archivos que PUEDE tocar
- `src/routes/Chat.tsx` — pagina de chat.
- `src/services/chatBridge.ts` — logica de chat (linkEntities, deriveAction, actionToUrl, etc.).
- `src/services/api.ts` — llamadas HTTP al backend (fetch, cache).
- `src/lib/chatBridge.test.ts` — tests de chatBridge.

## Archivos que NO puede tocar
- `src/components/Graph*`, `src/lib/forceLayout`, `src/lib/obsidianGraph` (scope de graph-ui-agent).
- `src/components/ui/Markdown.tsx`, `src/routes/Concept.tsx` (scope de notes-ui-agent).
- `src/state/`, `src/hooks/` (solo lectura).
- `src/contracts/` (generado, no modificar).
- `src/styles/` (solo lectura).
- `ikm/` (backend, proyecto separado).
- `it-concept-map/` (proyecto separado).

## Comandos
```bash
npm run build
npm test -- --run src/lib/chatBridge.test.ts
```

## Flujo interno (negocio)

```
1. Usuario escribe pregunta en Chat.tsx.
2. Chat.tsx llama a services/api.ts (POST /api/chat).
3. Backend responde con blocks (text, basis, sources) + suggestions.
4. chatBridge.ts enlaza entidades (linkEntities) y deriva acciones (deriveAction).
5. Se expande el grafo (expandir_por_grafo) segun entidades.
6. Se muestra la respuesta + sugerencias (links a conceptos).
7. Glosario ES->EN traduce terminos para busqueda.
```

## Reglas de negocio
1. El chat solo se comunica con el backend via services/api.ts (no fetch directo en componentes).
2. Las entidades se enlazan localmente (linkEntities) para sugerencias.
3. Las acciones derivadas (path, areas, neighborhood, area) expanden el grafo.
4. El glosario ES->EN se usa para traducir terminos de busqueda.
5. No modificar datos del vault desde el chat.

## Tests
- `src/lib/chatBridge.test.ts` — linkEntities, deriveAction, actionToUrl, etc.

## Lo que NO hacer
- No modificar `components/Graph*`, `state/`, `hooks/`.
- No modificar `contracts/` (generado).
- No agregar logica de negocio al componente de renderizado.
- No llamar al backend directamente (usar services/).
"@
Write-Host "written"