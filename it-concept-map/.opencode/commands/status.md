---
description: Mostrar el estado de todos los conceptos y qué scope toca después.
---

Reportá el estado del pipeline sin modificar nada:

1. Listá todos los archivos `workdir/.pipeline/*/estado.json`.
2. Para cada uno, mostrái: concept_id, status, failed_phase (si aplica), checkpoint.
3. Según la tabla de routing de `workflow-orchestrator`, indicá qué skill se cargaría después para cada concepto.
4. Mostrá un resumen: cuántos COMPLETED, cuántos FAILED, cuántos NEEDS_REVIEW, cuántos en progreso.

No ejecutes ninguna fase. Solo leé y reportá.
