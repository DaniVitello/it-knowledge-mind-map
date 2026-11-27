---
name: writer-agent
description: Scope de escritura en el vault. Usar cuando se trabaja con writer.py, write_concept, find_markers, replace_inside, content_hash_inside, content_hash_outside, backup, restore, _atomic_write, verificacion de integridad del bloque ai:start/ai:end, o escritura de notas .md en el vault.
---

# writer-agent — Scope de escritura en el vault

## Archivos que PUEDE tocar
- `writer/writer.py` — `Writer`, `write_concept`, `find_markers`, `replace_inside`, `render_inside`, `backup`, `restore`, `_atomic_write`, `content_hash_inside`, `content_hash_outside`, `verify_outside_integrity`, `concurrent_edit_detected`.
- `models/models.py` — solo `ConceptMeta`, `Synthesis`, `WriteResult`, `now_iso`.
- `tests/test_writer.py` — tests del scope (si existe).

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `pipeline/`, `state/` (solo lectura).
- `llm/` (solo lectura).
- `areas/` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m pytest test/test_writer.py -q 2>/dev/null || echo "no writer tests yet"
# Verificar un .md del vault
cat <vault_path>/<note_path>
# Hash del bloque AI
py -c "import writer.writer as w; print(w.content_hash_inside(open('note.md').read()))"
```

## Flujo interno (negocio)

```
1. Writer.write_concept(concept, synthesis, dry_run)
   a. Leer nota completa (bytes -> UTF-8, preservar BOM)
   b. Detectar newline (\n o \r\n)
   c. Validar marcadores ai:start / ai:end (find_markers)
   d. Hash del "afuera" antes (extract_outside + sha256)
   e. Detectar edicion concurrente (mtime/hash entre scan y ahora)
   f. Construir texto nuevo (render_inside + replace_inside)
   g. Pre-check en memoria (verify_outside_integrity)
   h. Si dry_run -> devolver DiffResult (sin tocar disco)
   i. Backup (copy2, preserva mtime)
   j. Escritura atomica (temp + os.replace)
   k. Verificar releyendo desde disco
   l. Si verificacion falla -> restore backup + error
   m. Devolver WriteResult (inside_hash, outside_hash, written_at, etc.)
```

## Funciones clave

### `writer/writer.py`
- `Writer.__init__(vault_root, marker_start, marker_end, tmp_root, backup_root, run_id, concurrent_edit_detected)` — configuracion.
- `Writer.write_concept(concept, synthesis, dry_run)` — flujo completo.
- `find_markers(text, marker_start, marker_end)` — retorna span (start, end, raw_inside) o None.
- `replace_inside(text, span, new_inside, newline, marker_start, marker_end)` — reemplaza solo el bloque.
- `render_inside(synthesis, target_newline, run_id, concept_id)` — genera el contenido del bloque AI.
- `content_hash_inside(text)` — sha256 del bloque ai:start/ai:end.
- `content_hash_outside(text)` — sha256 del texto fuera del bloque.
- `extract_outside(text, marker_start, marker_end)` — texto fuera del bloque.
- `verify_outside_integrity(original, new, outside_hash_before, marker_start, marker_end)` — verifica que el afuera no cambio.
- `verify_headings_preserved(original, written)` — verifica que los headings se preservaron.
- `verify_frontmatter_preserved(original, written)` — verifica frontmatter.
- `backup(path, concept_id)` — copy2 a workdir/backups/<id>/.
- `restore(path, backup_path)` — restaura desde backup.
- `_atomic_write(path, text)` — temp + os.replace.
- `concurrent_edit_detected(path, mtime_at_read, outside_hash_at_read)` — detecta edicion concurrente.

## Inputs / Outputs

**Input:** `ConceptMeta` (con note_path, mtime_at_read, outside_hash_at_read) + `Synthesis` (markdown, sections, prompt_version).

**Output:**
- Archivo `.md` del vault actualizado (solo el bloque ai:start/ai:end).
- `WriteResult` (path, backup_path, outside_hash, inside_hash, written_at, success, concept_id, ai_block_hash, verified).
- O `DiffResult` si dry_run=True.

## Reglas de negocio
1. El "afuera" del bloque (texto fuera de ai:start/ai:end) NUNCA se modifica.
2. La escritura es atomica (temp + os.replace): si falla, el archivo original queda intacto.
3. Ante fallo de verificacion, se restaura el backup byte a byte.
4. Si se detecta edicion concurrente (mtime/hash cambiaron), se lanza `ConcurrentEditError`.
5. Si no hay marcadores, se lanza `MarkerError`.
6. El hash del bloque AI se guarda en `state.phase_data.write_result.inside_hash` para idempotencia.
7. `dry_run=True` devuelve un diff sin tocar disco.

## Tests
- `test/test_writer.py` (si existe) — escribir, backup, restore, integridad.
- Deben crear un vault temporal con un .md que tenga marcadores ai:start/ai:end.

## Lo que NO hacer
- No modificar `synthesis/`, `sources/`, `validation/`, `pipeline/`, `state/`.
- No escribir fuera del bloque ai:start/ai:end.
- No modificar el vault sin backup previo.
- No saltear la verificacion de integridad.
"@
Write-Host "written"