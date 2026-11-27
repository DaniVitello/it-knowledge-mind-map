---
name: registry-agent
description: Scope de carga de conceptos desde el vault. Usar cuando se trabaja con registry.py, load_concepts, frontmatter parsing, resolucion de note_path contra vault_path, o carga de conceptos desde archivos .md del vault.
---

# registry-agent — Scope de carga de conceptos

## Archivos que PUEDE tocar
- `registry.py` — `load_concepts`, parsing de frontmatter, resolucion de paths.
- `models/models.py` — solo `ConceptMeta`.
- `tests/test_registry.py` (si existe).

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `writer/`, `pipeline/`, `state/` (solo lectura).
- `llm/`, `areas/` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_registry.py -q 2>/dev/null || echo "no registry tests yet"
py -c "import registry; cs = registry.load_concepts('vault_path'); print(len(cs))"
```

## Flujo interno (negocio)

```
1. load_concepts(vault_path, ...)
   a. Recorrer vault_path buscando .md con frontmatter.
   b. Parsear frontmatter (title, area, key_ideas, connections, etc.).
   c. Resolver note_path (relativo a vault_path).
   d. Construir ConceptMeta por cada concepto.
   e. Devolver lista de ConceptMeta.
```

## Funciones clave

### `registry.py`
- `load_concepts(vault_path, ...)` — carga conceptos desde el vault.
- Parsing de frontmatter (YAML entre `---`).
- Resolucion de `note_path` contra `vault_path`.

## Inputs / Outputs

**Input:** `vault_path` (str/Path) — raiz del vault de Obsidian.

**Output:** `list[ConceptMeta]` — conceptos con id, title, area, note_path, key_ideas, connections, etc.

## Reglas de negocio
1. Solo lectura del vault: no modifica archivos.
2. `note_path` se resuelve contra `vault_path` (relativo).
3. Frontmatter invalido -> skip o error segun config.
4. Conceptos sin frontmatter -> ignorados.

## Lo que NO hacer
- No modificar el vault.
- No generar ni escribir notas (eso es writer-agent).
- No cambiar ConceptMeta sin coordinar con models-agent.
"@
Write-Host "written"