---
name: synthesis-agent
description: Scope de sintesis y generacion de notas. Usar cuando se trabaja con build_prompt, SynthesisPhase, llm_groq, prompts, CONTRACT_SECTIONS, synthesis.json, o generacion de notas conceptuales con LLM.
---

# synthesis-agent — Scope de sintesis y generacion

## Archivos que PUEDE tocar
- `synthesis/synthesis.py` — `SynthesisPhase`, `run`, idempotencia, parseo de secciones.
- `llm/prompts.py` — `build_prompt`, `CONTRACT_SECTIONS`, `PROMPT_VERSION`.
- `llm/llm_groq.py` — adapter Groq (`groq_llm`).
- `models/models.py` — solo `ConceptMeta`, `Synthesis`, `Volatility`.
- `tests/test_synthesis.py` — tests del scope.

## Archivos que NO puede tocar
- `sources/`, `research/` (solo lectura de raw_research.json).
- `validation/`, `writer/`, `pipeline/`, `state/` (solo lectura).
- `areas/` (solo lectura, via `areas_mod.resolve_for_concept`).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_synthesis.py -q
cat workdir/.pipeline/<id>/synthesis.json
cat workdir/.pipeline/<id>/raw_research.json
```

## Flujo interno (negocio)

```
1. SynthesisPhase.run(concept, force)
   a. Cargar estado + synthesis.json (idempotencia)
   b. Si ya SYNTHESIZED/VALIDATED/WRITTEN/COMPLETED y cache -> skip
   c. Leer raw_research.json + sources.json
   d. Validar que raw tiene answers y sources tiene sources (si no, raise RuntimeError)
   e. Resolver area_context (areas_mod.resolve_for_concept)
   f. build_prompt(concept, raw, sources, area_context) -> prompt
   g. Llamar LLM (groq_llm o self.llm)
   h. Parsear secciones del contrato (## Nombre)
   i. Persistir synthesis.json (markdown, sections, prompt, prompt_version, unverified_items)
   j. Transicionar a SYNTHESIZED
```

## Funciones clave

### `llm/prompts.py`
- `build_prompt(concept, raw, sources, area_context)` — construye el prompt completo. Usa `areas_mod.resolve_for_concept` si no se pasa area_context.
- `CONTRACT_SECTIONS` — lista de 10 secciones: Objetivo, Ideas clave, Cómo funciona, Detalles, Ejemplo mínimo, Errores comunes, Estado actual, Conexiones, Ruta de estudio, Preguntas de repaso.
- `PROMPT_VERSION` — "1.0.0".

### `synthesis/synthesis.py`
- `SynthesisPhase.__init__(llm, cfg)` — llm callable, cfg con workdir/concepts.
- `SynthesisPhase.run(concept, force)` — orquesta todo.
- `SynthesisPhase._call_llm(prompt)` — llama al LLM (async o sync).
- `SynthesisPhaseResult` — dataclass con concept_id, markdown, sections, prompt, duration_ms, synthesis_path.

## Inputs / Outputs

**Input:** `ConceptMeta` + `raw_research.json` + `sources.json` + contexto de area (roles, framing, preguntas).

**Output:**
- `workdir/.pipeline/<id>/synthesis.json` — markdown, sections, prompt, prompt_version, unverified_items.
- Estado: `SYNTHESIZED`.

## Reglas de negocio
1. Sin investigacion previa (raw vacio o sin answers) -> raise RuntimeError.
2. Sin fuentes (sources vacio) -> raise RuntimeError.
3. El prompt incluye reglas innegociables (no inventar URLs, no marcadores de incertidumbre, etc.).
4. Cada afirmacion sensible al tiempo debe salir de una fuente.
5. Idempotencia: si ya SYNTHESIZED/VALIDATED/WRITTEN/COMPLETED y synthesis.json existe -> skip (a menos que force=True).
6. El LLM responde SOLO con las secciones pedidas, con encabezados `## Nombre` exactos.

## Tests
- `test/test_synthesis.py` — build_prompt retorna string, SynthesisPhase con mock LLM.
- Deben preparar `raw_research.json` + `sources.json` + estado RESEARCHED antes de correr.

## Lo que NO hacer
- No modificar `sources/`, `validation/`, `writer/`, `pipeline/`, `state/`.
- No cambiar `build_prompt` sin actualizar `PROMPT_VERSION`.
- No tocar el vault directamente (eso es writer-agent).
"@
Write-Host "written"