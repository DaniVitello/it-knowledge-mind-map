---
name: workflow-orchestrator
description: Entry point del workflow agentico. Usar SIEMPRE que se pida ejecutar, reanudar, diagnosticar o coordinar el pipeline de un concepto (run, batch, force, force-phase, retry). Decide que scope cargar segun el estado persistente y delega.
---

# workflow-orchestrator — Entry point del workflow agentico

## Rol

Soy el **único** que decide qué hacer ahora. Los scopes (sources-agent, synthesis-agent, etc.) solo saben *cómo* hacer su parte. Yo consulto el estado y delego.

## Regla de oro

> **El estado es la fuente de verdad, no el código, no la intuición, no el LLM.**

Antes de cualquier acción, leo `workdir/.pipeline/<id>/estado.json`.

## Flujo de decisión (state-driven routing)

```
ESTADO                 → SKILL A CARGAR           → ACCIÓN
─────────────────────────────────────────────────────────────────
PENDING / RESEARCHING  → sources-agent            → ResearchPhase.run
RESEARCHED             → synthesis-agent          → SynthesisPhase.run
SYNTHESIZED            → validation-agent         → ValidationPhase.run
VALIDATED              → writer-agent             → Writer.write_concept
WRITTEN / COMPLETED    → (ninguno)                → verificar hash + freshness → skip o re-correr
FAILED                 → workflow-orchestrator    → ver failed_phase → reintentar o NEEDS_REVIEW
NEEDS_REVIEW           → (ninguno)                → pedir revisión humana, NO sobrescribir
```

## Procedimiento obligatorio (paso a paso)

1. **Leer estado**
   ```
   cat workdir/.pipeline/<concept_id>/estado.json
   ```
   Si no existe → crear `ConceptState` en PENDING (delegar a state-agent).

2. **Leer reglas globales**
   - `AGENTS.md` (raíz del repo): qué no tocar, permisos.
   - `it-concept-map/AGENTS.md`: convenciones del proyecto.

3. **Decidir skill** según la tabla de routing. Cargar **una sola skill** por paso.

4. **Verificar guardrails**
   - La skill dice qué puede tocar y qué NO.
   - Si la acción requiere tocar un archivo fuera del scope → **detenerse y pedir confirmación**.

5. **Ejecutar** el comando del scope (ver más abajo).

6. **Verificar resultado**
   - ¿Cambió el estado? (`cat estado.json`)
   - ¿Se generó el artefacto esperado?
   - ¿Pasaron los tests del scope?

7. **Repetir** desde el paso 1 hasta COMPLETED o FAILED definitivo.

## Comandos por estado

| Estado | Comando |
|---|---|
| PENDING | `py -m cli run --concept <id> --force-phase research` |
| RESEARCHED | `py -m cli run --concept <id> --force-phase synthesis` |
| SYNTHESIZED | `py -m cli run --concept <id> --force-phase validation` |
| VALIDATED | `py -m cli run --concept <id> --force-phase writing` |
| FAILED | ver `phase_data.failed_phase` → reintentar esa fase una vez |
| NEEDS_REVIEW | NO ejecutar nada; reportar al usuario |

## Reglas de negocio

1. **Un scope por paso.** No mezclar sources + synthesis en la misma acción.
2. **Idempotencia:** si COMPLETED y hash coincide y no expiró → skip.
3. **Freshness:** si `researched_at + freshness_window_days < now` → volver a PENDING.
4. **Reintento único:** `needs_fix` permite una re-síntesis; si sigue mal → FAILED.
5. **Edición manual:** hash mismatch → NEEDS_REVIEW; nunca sobrescribir.
6. **Trazabilidad:** todo queda en `run.jsonl`.

## Lo que NO hacer

- No adivinar el estado.
- No ejecutar fases fuera de orden.
- No tocar archivos fuera del scope cargado.
- No pushear (está denegado por política).
- No crear agentes custom: las skills son el mecanismo.
