# v2_06 — C3 Graph: turning links into a directed graph

> `ikm/content/graph.py`.

---

## 1. What it is for

C1 recorded *textual* wikilinks (`[[HTTP]]`). C3 answers the next question: **which
concept does that text point to?** Then it creates directed relations between
uids and marks whether a relation crosses areas.

Analogy: C1 collected all the "see also" references in a library; C3 is the
librarian who finds the actual book for each reference and draws an arrow
between the two books.

```
IdentifiedConcept[] (uid + parsed wikilinks)
        │
        ▼
C3 graph ──► Relation[]  (source_uid → target_uid, uid = hash(pair))
        └────► links_rotos[]  (destinations that resolve to nothing)
```

C3 does **not** assign a type or an explanation to relations. That is C4.

---

## 2. When it runs

```
C2 identity (uid per concept)
      │
      ▼
C3 graph ──► C4 relations (type + explanation) ──► C7 gate
```

---

## 3. How it is resolved

### 3.1 Obsidian resolution rules

Obsidian lets you write `[[HTTP]]`, `[[Backend/HTTP]]`, `[[HTTP#Status codes]]`,
`[[HTTP|the protocol]]`. The design rule is: resolve to the **base concept**.

```python
def _resolver_destino(destino_textual, conceptos_por_nombre, conceptos_por_ruta):
    if "#" in destino_textual:                 # heading -> base note
        destino_textual = destino_textual.split("#", 1)[0]
    destino_textual = destino_textual.strip()
    if "/" in destino_textual or "\\" in destino_textual:   # alias path -> last segment
        partes = re.split(r"[/\\]", destino_textual)
        destino_textual = partes[-1]
    clave = _normalizar_nombre(destino_textual)
    return conceptos_por_nombre.get(clave)
```

`_normalizar_nombre` removes an initial number (`01 - HTTP`), removes the
extension (`.md`), lowercases and trims. So `[[01 - HTTP]]`, `[[HTTP.md]]` and
`[[http]]` all match the same concept.

### 3.2 Building the indexes

```python
for ic in conceptos:
    uid = ic.uid
    pc = ic.parsed
    titulo = pc.titulo
    ruta = pc.ruta
    area = pc.frontmatter.get("area", "")
    uid_to_area[uid] = area

    conceptos_por_nombre[_normalizar_nombre(titulo)] = uid
    if ruta:
        nombre_archivo = Path(ruta).stem
        conceptos_por_nombre.setdefault(_normalizar_nombre(nombre_archivo), uid)
        conceptos_por_ruta[ruta] = uid
```

Note the difference between `[...] = uid` for titles and `setdefault` for file
names: the title wins if both exist and conflict.

### 3.3 Creating relations

```python
for wl in wikilinks:
    target_uid = _resolver_destino(...)
    if target_uid is None:
        links_rotos.append(destino)     # reported, never drawn
        continue
    if target_uid == source_uid:
        continue                       # self-link
    par = (source_uid, target_uid)
    if par in pares_vistos:
        continue                       # one relation per directed pair
    pares_vistos.add(par)
    cross = uid_to_area[source_uid] != uid_to_area[target_uid]
    relaciones.append(Relation(
        uid=uid_relacion(source_uid, target_uid),
        source_uid=source_uid,
        target_uid=target_uid,
        type="untyped", type_basis="none",
        cross_area=cross,
    ))
```

Key properties:

- **Directed**: `A→B` and `B→A` are distinct relations with distinct uids. The
  vault often links both ways (each concept page lists the other), which is why
  a later dedup step collapses reciprocal pairs for display.
- **Deduplicated per directed pair**: multiple mentions of the same link in one
  note produce one relation.
- **Broken links are reported, not drawn**: no phantom nodes.
- **Self-links are dropped.**
- **`cross_area` is computed here**, never declared by a human.

---

## 4. Why this way and not another

**Why resolve by title and file name, case-insensitively?** Because that is how
Obsidian resolves links, and the vault was written in Obsidian. Being stricter
than the editor would create false "broken links".

**Why drop headings and path aliases?** Because the graph is concept-level:
`[[HTTP#Status codes]]` is still the HTTP concept. A section is not a node.

**Why directed relations?** Because direction carries meaning ("HTTP uses
TCP" is not "TCP uses HTTP"). The relation uid is derived from the ordered
pair.

**Why compute `cross_area` in C3?** Because C3 is the stage that has both Area
information and the resolved endpoints. Computing it later would require
repeating the join. And because it is derived, a human cannot declare it.

**Why report broken links instead of aborting?** A broken wikilink is normal in
a human vault (renamed note, typo). Aborting would block the whole release for
one typo. Reporting keeps the release honest and the problem visible.

---

## 5. Pseudocode

```text
resolve_links(parsed_list, identified_concepts, registry):
    name_index = {}
    area_of = {}
    for concept in identified_concepts:
        name_index[normalize(title)] = uid
        name_index.setdefault(normalize(filename_stem), uid)
        area_of[uid] = frontmatter.area or ""

    relations = []
    seen = set()
    broken = []

    for concept in identified_concepts:
        for link in concept.parsed.wikilinks:
            target = resolve(link.destination, name_index)
                # strip "#heading", take last "/" segment, normalize, lookup
            if target is None: broken.append(link.destination); continue
            if target == concept.uid: continue
            if (concept.uid, target) in seen: continue
            seen.add((concept.uid, target))
            relations.append(Relation(
                uid = "r_" + sha256(concept.uid + "|" + target),
                source = concept.uid, target = target,
                type = "untyped", cross_area = area_of[source] != area_of[target],
            ))

    return relations, broken
```

---

## 6. Annotated real code

Obsidian-style normalization:

```python
# ikm/content/graph.py
def _normalizar_nombre(s: str) -> str:
    s = s.strip()
    s = re.sub(r"^\d+\s*-\s*", "", s)       # "01 - HTTP" -> "HTTP"
    s = re.sub(r"\.[a-zA-Z0-9]+$", "", s)   # "HTTP.md"   -> "HTTP"
    return s.lower().strip()
```

Dedup of a directed pair:

```python
par = (source_uid, target_uid)
if par in pares_vistos:
    continue
```

Computed cross-area flag:

```python
cross = uid_to_area.get(source_uid, "") != uid_to_area.get(target_uid, "")
```

---

## 7. Edge cases and failure modes

- **Same title in two areas** ("HTTP" in Backend and Networking): the name
  index keeps only the last one. The design says an ambiguous link should
  abort (`AmbiguousLinkError` exists), but the current implementation does not
  detect it: the later concept silently wins. The graph still distinguishes
  the concepts by uid when the link uses a unique path, but a bare `[[HTTP]]`
  is ambiguous. This is a known gap between design and code.
- **Link to an excluded note** (an index, a non-concept): resolves to nothing →
  reported as broken.
- **Link to a note outside the release**: same as broken.
- **Headings and aliases**: resolved to the base concept; the heading is kept
  in the parsed link but not used here.
- **Two notes with the same file name in different folders**: the title index
  and the file-name index can disagree; title wins.
- **Empty area in frontmatter**: `"" == ""` → not cross-area. Two concepts
  without an area never count as cross-area.
- **`conceptos_por_ruta` is built but not used** by `_resolver_destino` today.
  It is available for a future path-aware resolution.
- **`AREA_NAME_TO_UID` is a mutable module-level dict**: assigned at build time;
  empty by default. Prefer passing data explicitly over relying on this global.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_graph.py -q

# Release-level check: count relations and broken links
py -m ikm.content.cli release build
Get-Content ikm/workdir/releases/*/relations.json -Raw | ConvertFrom-Json |
  Measure-Object
```

Expected on the real vault: 913 directed relations before reciprocal dedup
(472 unique undirected pairs), all with `quoted` explanations after C4.

---

## 9. What this means for the product

**What it protects:** the graph reflects real, curated links, in the right
direction, with no invented nodes.

**What to watch when changing it:**
- Ambiguity handling is the weakest point today. If you add duplicate-title
  detection, resolve it with an explicit error, not with a silent winner.
- Changing normalization rules changes matching across the whole vault.
- Keep `cross_area` computed, never read from input.

**Known limits:**
- Ambiguous bare links are resolved silently (last one wins).
- No alias support beyond path-style aliases and headings.
- Reciprocal pairs are kept as two directed edges at this stage; the display
  layer deduplicates them later (`relations.py::colapsar_reciprocas`).
