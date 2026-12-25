# v2_04 — C1 Parse: turn a human note into structured facts

> `ikm/content/parse.py`.

---

## 1. What it is for

A note in the vault is prose written for a human: frontmatter, an AI-generated
block, sections with slightly different titles, wikilinks in sentences, warnings
like `sin verificar`. C1 turns that prose into a structured object that the rest
of the pipeline can reason about:

- frontmatter (YAML metadata),
- **zones** (which regions of the note are what),
- the **10 contract sections** and which ones are missing,
- **wikilinks** with their section, sentence and offset,
- **verification marks** per section,
- **source URLs**,
- a content hash.

C1 does **not** resolve links to concepts and does **not** assign identities.
That is C2/C3.

Analogy: C1 is a careful librarian reading a book and filling a catalog card
(chapters, cross-references, "footnote says verify this") without yet looking
up where the cross-references point.

---

## 2. When it runs

```
C0 inventory (files + hashes)
      │
      ▼
C1 parse (per included note) ──► ParsedConcept[]
      │
      ▼
C2 identity (gives each concept a uid)
      │
      ▼
C3 graph (resolves the wikilinks C1 recorded)
```

---

## 3. How it is resolved

### 3.1 Frontmatter and title

```python
def _extract_frontmatter(texto):
    if not texto.startswith("---"):
        return {}, texto, 0
    fin = texto.find("\n---", 3)
    if fin == -1:
        return {}, texto, 0
    bloque = texto[3:fin].strip("\n")
    datos = yaml.safe_load(bloque) or {}
    if not isinstance(datos, dict):
        raise AbortStage("invalid_frontmatter", ...)
    return datos, texto[fin + 4:], fin + 4
```

The title comes from `frontmatter.title`, otherwise from the first `# H1`,
otherwise the note aborts with `unresolvable_title`. A note without a title
cannot become a concept.

### 3.2 Zones: the most specific region wins

A note is divided into zones: `bloque_ai`, `titulo`, `navegacion`, `que_abarca`,
`mis_notas`, `relacionados`, `pie`, `otro`. Each zone has an offset range and a
`publicable` flag.

The subtle problem this solves: the `<!-- ai:start --> ... <!-- ai:end -->`
block lives *inside* `## Mis notas`. An offset inside it belongs to **both**
zones. Deciding by "the first zone that contains the offset" gave the wrong
answer and silently dropped ~40% of wikilinks. The fix is an explicit
specificity priority:

```python
PRIORIDAD = {
    ZoneKind.relacionados: 0,
    ZoneKind.que_abarca: 1,
    ZoneKind.bloque_ai: 2,
    ZoneKind.mis_notas: 3,
    ZoneKind.otro: 4,
    ZoneKind.navegacion: 5,
    ZoneKind.pie: 6,
    ZoneKind.titulo: 7,
}

def _zone_at_offset(zonas, offset):
    candidatas = [z for z in zonas if z.start <= offset < z.end]
    if not candidatas:
        return None
    return min(candidatas, key=lambda z: PRIORIDAD.get(z.kind, 99))
```

Lower number = more specific = wins. `relacionados` (where the curated graph
lives) beats everything; `bloque_ai` beats its container `mis_notas`.

Another zone detail: inside `## Relacionados`, a horizontal rule `---` marks
the end of the relations zone (what follows is navigation/footer), so the zone
is cut there:

```python
if _norm(m.group(1)) == "relacionados":
    pie = re.search(r"^---\s*$", cuerpo[start:fin], re.M)
    if pie:
        fin = start + pie.start()
```

### 3.3 Wikilinks: only from publishable zones, never from code

```python
def _find_wikilinks(texto, zonas, config):
    codigo = [(m.start(), m.end()) for m in CODE_BLOCK.finditer(texto)]
    for m in WIKILINK.finditer(texto):
        if any(a <= m.start() < b for a, b in codigo):
            continue
        zona = _zone_at_offset(zonas, m.start())
        if zona is None or not zona.publicable:
            continue
        interno = m.group(1)
        destino, alias = interno, None
        if "|" in interno:
            destino, alias = interno.split("|", 1)
        heading = None
        if "#" in destino:
            destino, heading = destino.split("#", 1)
        out.append(WikiLink(
            destino_textual=destino.strip(),
            alias=alias.strip() if alias else None,
            heading=heading.strip() if heading else None,
            seccion=_section_at_offset(texto, m.start()) or zona.name,
            oracion=_sentence_at_offset(texto, m.start()),
            offset=m.start(),
            zona=zona.kind.value,
        ))
```

- A link inside a fenced code block is an *example of syntax*, not a relation.
- A link in a non-publishable zone (navigation, footer, frontmatter) is
  excluded at the source, so C3 never has to know about zones.
- `[[Note|alias]]` and `[[Note#Heading]]` are split into base destination +
  alias/heading. The heading does not create a node.
- The sentence is captured now, while the offset is known: it becomes the
  `quoted` explanation later.

`_sentence_at_offset` has a practical detail: for lines up to 200 characters it returns
the whole line; for longer lines it looks for the nearest `.`, `!` or `?`
boundaries around the offset and caps the result at 400 characters.

### 3.4 Sections: a report, never an abort

```python
def _extract_sections(bloque_ai):
    heads = [(m.start(), m.end(), _canonical_section(m.group(1))) for m in H2.finditer(bloque_ai)]
    canonicos = [(s, e, c) for s, e, c in heads if c]
    ...
    ausentes = [c for c in SECCIONES_CONTRATO if c not in por_canon or not por_canon[c]]
    return ConceptSections(**data), ausentes
```

Only headings that map to a canonical section **open** a section. An internal
`## Uso` or `## Métricas` inside `## Detalles` stays part of the current
section's text instead of truncating it. This was a real bug class: naive
"every H2 is a section" splitting loses content.

Missing sections are returned as a list. In the real vault only 62 of 255 notes
had all 10 sections; 193 had placeholders or empty ones. The pipeline reports
and continues: a human vault is not a perfect schema.

### 3.5 Marks and sources

```python
SIN_VERIFICAR = re.compile(r"\(?\s*s[íi]n\s+verificar\s*\)?", re.I)
VERIFICAR = re.compile(r"⚠️?\s*\(?\s*verificar\s*\)?", re.I)
```

Marks are recorded by section with their kind. They are **never removed** from
the content; they are integrity signals that the UI will display.

Source URLs are harvested from the whole body, deduplicated, and stored as
`SourceRef(url=...)`. No claim-to-source matching is attempted: the design
explicitly does not require a web source per claim.

### 3.6 The final object

```python
return ParsedConcept(
    note_id=id_temporal,
    ruta=str(ruta),
    titulo=titulo,
    frontmatter=frontmatter,
    zones=zonas,
    sections=sections,
    sections_missing=ausentes,
    wikilinks=_find_wikilinks(cuerpo, zonas, config),
    marks=_find_marks(cuerpo, zonas, config),
    sources=_fuentes_de(cuerpo),
    content_hash=sha256_text(texto),
)
```

`note_id` is the temporary id from C0; the permanent `uid` is C2's job.
`content_hash` is the sha256 of the decoded text (useful for renames and `stale`
detection), while C0's item has the sha256 of the raw bytes.

---

## 4. Why this way and not another

**Why parse zones at all?** Because "the note" is not one thing: some regions
are knowledge (AI block, Relacionados), some are navigation (area blockquote,
prev/next footer), some are private (Mis notas). Publishing decisions need that
distinction, and it is cheaper to compute it once here than to re-derive it in
C3, C4 and C7.

**Why a priority table instead of nested-zone bookkeeping?** Because it is
explicit, testable and easy to reason about. The bug it fixed (40% missing
links) was caused by implicit "first match" semantics. A visible table documents
the intended specificity.

**Why record the sentence at parse time?** Because later stages only have
offsets into a string that may have been transformed. Capturing the sentence
where the link actually is guarantees an accurate `quoted` explanation.

**Why report missing sections instead of aborting?** Because the source is a
human vault. Aborting would mean most notes never process. The contract is
"report, normalize variants, never abort".

**Why keep verification marks?** They tell a reader which knowledge is
unverified. Stripping them would make the release look more certain than it is.

---

## 5. Pseudocode

```text
parse_note(path, config, temp_id):
    raw = read(path)                       # abort if unreadable
    text = decode(raw, errors="replace")
    if not text starts with "---": abort("invalid_frontmatter")

    frontmatter, body = split_frontmatter(text)   # abort on bad YAML
    title = frontmatter.title or first_h1(body)
    if not title: abort("unresolvable_title")

    zones = classify_zones(body, config)
        # ai block, title, area nav, each H2 -> zone kind,
        # relacionados cut at "---", prev/next footer
        # membership by specificity priority

    ai_block = zones.find(bloque_ai)
    sections, missing = extract_sections(ai_block.text) if ai_block else (empty, all)

    wikilinks = []
    for link in find("[[...]]", body):
        if inside code block: skip
        zone = most_specific_zone(link.offset)
        if zone is None or not zone.publicable: skip
        destination, alias, heading = split(link)
        wikilinks.append(WikiLink(destination, alias, heading,
                                  section_at(offset), sentence_at(offset), offset, zone.kind))

    marks = find("sin verificar" / "verificar", body) with their section
    sources = unique URLs in body

    return ParsedConcept(temp_id, title, frontmatter, zones, sections, missing,
                         wikilinks, marks, sources, sha256(text))
```

---

## 6. Annotated real code

The zone priority, the bug fix in one data structure:

```python
# ikm/content/parse.py
PRIORIDAD = {
    ZoneKind.relacionados: 0,
    ZoneKind.que_abarca: 1,
    ZoneKind.bloque_ai: 2,
    ZoneKind.mis_notas: 3,
    ...
}
```

The code-block exclusion, which prevents `[[example]]` in a tutorial snippet
from becoming a graph edge:

```python
codigo = [(m.start(), m.end()) for m in CODE_BLOCK.finditer(texto)]
for m in WIKILINK.finditer(texto):
    if any(a <= m.start() < b for a, b in codigo):
        continue
```

The section-opening rule:

```python
heads = [(m.start(), m.end(), _canonical_section(m.group(1))) for m in H2.finditer(bloque_ai)]
canonicos = [(s, e, c) for s, e, c in heads if c]
```

---

## 7. Edge cases and failure modes

- **No frontmatter**: aborts. The vault contract requires it.
- **Frontmatter is not a YAML map** (e.g. a list): aborts.
- **No AI block**: sections default to empty and all 10 are reported missing;
  the concept still parses if it has a title.
- **AI block without `ai:end`**: the block extends to the end of the note.
- **Nested `##` inside the AI block**: the outer block wins by priority; the
  inner headings are handled by the section extraction, not as zones.
- **Duplicate canonical sections**: the first non-empty occurrence wins
  (`if c not in por_canon`).
- **Very long lines**: sentence extraction falls back to punctuation
  boundaries and truncates to 400 chars.
- **Non-UTF-8 bytes**: decoded with replacement; the hash of the decoded text
  differs from the raw-bytes hash in C0, which is expected.
- **A `[[link]]` in `Mis notas` but outside the AI block**: excluded (zone not
  publishable), even though a human might consider it a real connection. This
  is the design decision: only curated zones count.
- **A wikilink with a heading `[[Note#Section]]`**: the heading is preserved in
  the `heading` field but does not create a node.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_l1_content.py -q

# Parse the vault through the CLI
py -m ikm.content.cli parse

# Look at one parsed note
Get-ChildItem ikm/workdir/parsed -Recurse | Select-Object -First 1 |
  Get-Content -Raw | ConvertFrom-Json |
  Select-Object titulo, sections_missing, @{n="links";e={$_.wikilinks.Count}}
```

Expected: 255 parsed concepts, 10 sections for most notes, `sections_missing`
non-empty for the ones with placeholders, and wikilinks only from publishable
zones.

---

## 9. What this means for the product

**What it protects:** the meaning of "connection". Only links in curated,
publishable zones become relations, so the graph reflects knowledge, not
navigation.

**What to watch when changing it:**
- Zone classification is the foundation of the graph. A priority change can
  silently add or remove thousands of edges.
- Never strip verification marks.
- New section title variants must be added to `SECCIONES_CONTRATO`, not
  handled ad hoc.

**Known limits:**
- Section extraction is heading-based; content before the first canonical
  heading is dropped from `sections`.
- Marks are detected by regex; unusual spellings ("revisar", "pendiente") are
  not recognized.
- Source extraction collects URLs but does not associate them with claims.
