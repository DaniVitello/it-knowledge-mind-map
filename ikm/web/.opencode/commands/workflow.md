---
description: Ejecutar un cambio en el frontend de forma agentica (routing por dominio, un scope por paso).
---

Cargá la skill `workflow-orchestrator` del frontend y ejecutá el cambio: **$ARGUMENTS**

Seguí estrictamente su procedimiento:

1. Determiná el dominio del cambio (grafo / notas / chat / exploración).
2. Cargá **una sola skill** del scope correspondiente.
3. Verificá los guardrails antes de tocar cualquier archivo.
4. Ejecutá el cambio dentro del scope.
5. Verificá con `npm run build` y `npm test`.
6. Reportá: dominio, archivos tocados, build OK, tests OK.

Si el cambio cruza varios dominios, detente y pedí confirmación para hacerlo en pasos separados.

No pushees. No toques `contracts/`.
