---
name: areas-agent
description: Scope de contexto por area. Usar cuando se trabaja con areas.py, resolve_for_concept, areas/*.yaml, roles profesionales, framing, preguntas de contexto, style_example, response_mode, o configuracion de areas (software-engineering, frontend, backend, etc.).
---

# areas-agent — Scope de contexto por area

## Archivos que PUEDE tocar
- `areas/areas.py` — `resolve_for_concept`, carga de YAML, dataclasses de contexto.
- `areas/*.yaml` — configuracion de areas (10 areas: software-engineering, frontend, backend, database, networking, os-linux, ai-engineering, ux-ui, product-management, project-management).
- `models/models.py` — solo `Volatility` (si aplica).
- `tests/test_areas.py` — tests del scope.

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `writer/`, `pipeline/`, `state/` (solo lectura).
- `llm/` (solo lectura).
- `registry.py` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_areas.py -q
cat areas/frontend.yaml
py -c "import areas; print(areas.resolve_for_concept('id', 'Frontend'))"
```

## Flujo interno (negocio)

```
1. resolve_for_concept(concept_id, area, frontmatter=None, config=None)
   a. Cargar areas/<area-slug>.yaml
   b. Resolver professional_roles (lista de roles)
   c. Resolver context_framing (texto de contexto)
   d. Resolver context_questions (preguntas que la nota debe responder)
   e. Resolver style_example (ejemplo de estilo)
   f. Resolver response_mode (lista/libre)
   g. Devolver dict con todo lo anterior
```

## Funciones clave

### `areas/areas.py`
- `resolve_for_concept(concept_id, area, frontmatter=None, config=None)` — resuelve contexto completo.
- Carga de YAML por area (`areas/<slug>.yaml`).
- Dataclasses: `AreaContext` (si existe).

## Inputs / Outputs

**Input:** `concept_id` (str), `area` (str), `frontmatter` (dict opcional), `config` (dict opcional).

**Output:** `dict` con:
- `professional_roles`: lista de roles (ej. ["experto en Frontend", ...]).
- `context_framing`: texto de contexto profesional.
- `context_questions`: lista de preguntas que la nota debe responder.
- `style_example`: ejemplo de estilo esperado.
- `response_mode`: "lista" o "libre".
- `volatility`: estabilidad del concepto.

## Reglas de negocio
1. Solo lectura de YAML: no modifica archivos.
2. Si no hay YAML para el area -> defaults (roles genericos, framing vacio).
3. `frontmatter` del concepto puede sobrescribir valores del YAML.
4. Los roles se usan en el prompt de sintesis ("Sos {roles_str} y un excelente docente").

## Tests
- `test/test_areas.py` — resolve_for_concept para cada area.
- Deben verificar que retorna dict con las keys esperadas.

## Lo que NO hacer
- No modificar `synthesis/`, `sources/`, `validation/`, `writer/`, `pipeline/`, `state/`.
- No cambiar el formato de los YAML sin coordinar con synthesis-agent (el prompt depende de las keys).
- No tocar el vault.
"@
Write-Host "written"