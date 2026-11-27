---
name: validation-agent
description: Scope de validacion y review de calidad. Usar cuando se trabaja con ValidationPhase, verify, is_valid, issues, verdict (valid/needs_fix/invalid), validacion de markdown vs fuentes/contrato, o claims trazables.
---

# validation-agent — Scope de validacion y review

## Archivos que PUEDE tocar
- `validation/validation.py` — `ValidationPhase`, `run`, `verify`, `CheckResult`, `ValidationReport`.
- `models/models.py` — solo `ValidationReport`, `CheckResult`, `Severity`, `ConceptMeta`.
- `tests/test_validation.py` — tests del scope.

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `writer/`, `pipeline/`, `state/` (solo lectura).
- `llm/` (solo lectura).
- `areas/` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_validation.py -q
cat workdir/.pipeline/<id>/validation.json
cat workdir/.pipeline/<id>/synthesis.json
```

## Flujo interno (negocio)

```
1. ValidationPhase.run(concept, force)
   a. Cargar estado + synthesis.json
   b. Si ya VALIDATED y cache -> skip (idempotencia)
   c. Leer synthesis.json (markdown, sections)
   d. Leer sources.json (fuentes disponibles)
   e. Validar:
      - Secciones presentes y completas (10 secciones del contrato)
      - Claims trazables (cada afirmacion sensible mapea a source_id)
      - Sin marcadores prohibidos ((sin verificar), ??, etc.)
      - Hash del bloque AI intacto
   f. Persistir validation.json (is_valid, issues, verdict)
   g. Si verdict == needs_fix: re-sintetizar una vez (SynthesisPhase force=True) + re-validar
   h. Si sigue invalido: marcar FAILED (validation failed)
   i. Si valido: transicionar a VALIDATED
```

## Funciones clave

### `validation/validation.py`
- `ValidationPhase.__init__(cfg)` — cfg con workdir.
- `ValidationPhase.run(concept, force)` — orquesta validacion.
- `verify(llm_response, chunks, release)` — verifica respuesta del chatbot (ikm).
- `CheckResult` — resultado de un check individual (name, passed, message).
- `ValidationReport` — reporte completo (concept_id, is_valid, issues, verdict).
- `Severity` — enum de severidad (error, warning, info).

## Inputs / Outputs

**Input:** `ConceptMeta` + `synthesis.json` (markdown, sections) + `sources.json` (fuentes).

**Output:**
- `workdir/.pipeline/<id>/validation.json` — is_valid, issues, verdict, checks.
- Estado: `VALIDATED` (si valido) o `FAILED` (si invalido).

## Reglas de negocio
1. Sin synthesis.json -> no se puede validar (raise error).
2. Cada claim debe mapear a un source_id; sin fuente -> unverified.
3. Marcadores prohibidos en el texto -> invalid.
4. Secciones faltantes -> invalid.
5. `needs_fix` permite un reintento de synthesis (solo uno).
6. Si sigue invalido tras reintento -> FAILED, no sobrescribe.
7. Idempotencia: si ya VALIDATED y validation.json existe -> skip (a menos que force=True).

## Tests
- `test/test_validation.py` — ValidationPhase con synthesis.json + sources.json pre-generados.
- Deben preparar `synthesis.json` + `sources.json` + estado SYNTHESIZED.

## Lo que NO hacer
- No modificar `synthesis/`, `sources/`, `writer/`, `pipeline/`, `state/`.
- No cambiar la logica de validacion sin coordinar con synthesis-agent (afecta needs_fix).
- No tocar el vault directamente.
"@
Write-Host "written"