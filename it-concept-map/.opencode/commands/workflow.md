---
description: Ejecutar el workflow agentico completo para un concepto (state-driven, delega a scopes).
---

Cargá la skill `workflow-orchestrator` y ejecutá el workflow para el concepto `$ARGUMENTS`.

Seguí estrictamente su procedimiento:

1. Leé `workdir/.pipeline/$ARGUMENTS/estado.json`.
2. Según el estado, cargá **una sola** skill del scope correspondiente (sources-agent / synthesis-agent / validation-agent / writer-agent).
3. Verificá los guardrails de esa skill antes de tocar cualquier archivo.
4. Ejecutá el comando del scope.
5. Verificá el nuevo estado y el artefacto generado.
6. Repeté hasta COMPLETED, FAILED o NEEDS_REVIEW.
7. Reportá el resultado final con: estado, fases completadas y artefactos.

No pushees. No toques archivos fuera del scope activo.
