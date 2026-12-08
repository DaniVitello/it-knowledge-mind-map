# v1_01 — Registry, models and state: the foundation of the v1 pipeline

> `it-concept-map/models/models.py`, `it-concept-map/registry.py`,
> `it-concept-map/state/state.py`.

> **Context:** v1 is the legacy pipeline that generated the vault content.
> It is documented because understanding it explains the vault's shape. It is
> not the current development target (`ikm/` is).

---

## 1. What it is for

Three modules form the base every other v1 phase depends on:

- **models** — the shared data contracts (concept, sources, research, synthesis, validation, write result, state), each carrying a `schema_version`.
- **registry** — reads the Obsidian vault and turns each note into a `ConceptMeta`: title, area, key ideas, connections, hashes, markers.
- **state** — the lifecycle state machine of a concept, persisted per concept, with resume, retries and orphan-notebook reconciliation.

Analogy: models are the forms, registry is the clerk who fills them from your folder, state is the filing cabinet that remembers where each case stopped.

---

## 2. When it runs

```
cli / runner
  └─ registry.scan_vault(vault)        → ConceptMeta[]
      └─ state.load_state(id)         → ConceptState
          └─ research → synthesis → validation → writer
              └─ state.save_state(...) after every phase
```

---

## 3. How it is resolved

### 3.1 Models: dataclasses with a version

`ConceptMeta`, `Source`, `ResearchPlan`, `RawResearch`, `Synthesis`,
`ValidationReport`, `WriteResult`, `ConceptState`... Every one is a dataclass
with `schema_version = "1.0.0"`. `to_dict()` converts a dataclass into JSON-safe
data (Path → str, Enum → value, recursively).

Why dataclasses and not Pydantic (v2's choice)? v1 predates that decision; it
trades validation for simplicity. The artifacts are validated by a lightweight
`validate_artifact_schema` in the sources layer instead.

`ConceptStatus` is the lifecycle enum: `pending → researching → researched →
synthesized → validated → written → completed`, plus `failed` and
`needs_review`.

### 3.2 Registry: the vault reader

For each note (`.md`, excluding indexes/READMEs/underscored files):

- parse frontmatter YAML (invalid YAML → `InvalidFrontmatterError`);
- derive title: frontmatter → first H1 → filename;
- derive area: frontmatter → first folder of the path;
- extract key ideas (bullets under "Que abarca"/"Ideas clave"...);
- extract connections (wikilinks under "Relacionados"/"Conexiones"...);
- compute `content_hash_outside` and `content_hash_inside` around the
  `ai:start`/`ai:end` markers;
- build the id: `slugify_path(relative_path)`.

```python
def slugify_path(rel_path: Path) -> str:
    text = str(rel_path.with_suffix("")).replace("\\", "/")
    text = _strip_accents(text).lower()
    text = re.sub(r"[^a-z0-9/]+", "-", text)
    text = text.replace("/", "-")
    return re.sub(r"-{2,}", "-", text).strip("-") or "concept"
```

The id is a slug of the path. That is the v1 identity model, and it is exactly the flaw v2 fixes: rename the file and the identity changes.

Key ideas come only from bullet lines inside the matching section; plain
paragraphs are not ideas. Connections are deduplicated, with index notes and
the note itself filtered out.

`scan_vault` also returns notes *without* an AI block: they are skipped (v1 only processes notes that have the block), and id collisions raise.

### 3.3 State: the lifecycle machine

The valid transitions are an explicit table:

```python
VALID_TRANSITIONS = {
    ConceptStatus.PENDING: [ConceptStatus.RESEARCHING],
    ConceptStatus.RESEARCHING: [ConceptStatus.RESEARCHING, ConceptStatus.RESEARCHED, ConceptStatus.FAILED],
    ConceptStatus.RESEARCHED: [ConceptStatus.SYNTHESIZED, ConceptStatus.FAILED],
    ConceptStatus.SYNTHESIZED: [ConceptStatus.VALIDATED, ConceptStatus.FAILED, ConceptStatus.NEEDS_REVIEW],
    ConceptStatus.VALIDATED: [ConceptStatus.WRITTEN, ConceptStatus.FAILED, ConceptStatus.NEEDS_REVIEW],
    ConceptStatus.WRITTEN: [ConceptStatus.COMPLETED, ConceptStatus.FAILED],
    ConceptStatus.COMPLETED: [],
    ConceptStatus.FAILED: [ConceptStatus.RESEARCHING, ...],
    ConceptStatus.NEEDS_REVIEW: [...],
}
```

`transition_to` validates, keeps `last_good_state` before a failure, and updates
timestamps. Persistence supports JSON per concept (`workdir/concepts/<id>/estado.json`,
atomic tmp + replace) or a single SQLite table. `load_state`, `load_all_states`,
`resume_from_checkpoint`, `reconcile_orphan_notebooks` complete the API.

Retries use exponential backoff: `retry_with_backoff(func, max_retries=3, backoff_seconds=(2,4,8))`.

---

## 4. Why this way and not another

**Why is the vault the source of truth instead of a database?** Because the author writes in Obsidian. The pipeline must adapt to the vault, not the reverse. `ConceptMeta` is a *derived* view.

**Why hashes of "outside" and "inside" the AI block?** The AI block is machine-owned; everything outside it is human-owned. Hashing both lets the writer prove it only changed the machine part.

**Why a state machine instead of a boolean?** Because the lifecycle has real intermediate states and restart points. A table makes invalid transitions explicit and resume deterministic.

**Why per-concept state files?** Parallelism and isolation: one concept's corruption does not affect the others, and a batch can resume concept by concept.

**Why SQLite as an alternative?** For many concepts, thousands of small JSON files become slow to scan; SQLite is a single-file alternative with atomic upserts.

---

## 5. Pseudocode

```text
scan_vault(vault_root, config):
    for path in sorted(vault_root.glob("**/*.md")):
        if excluded(path): continue
        raw = read_bytes(path)
        if no ai:start/ai:end block: record as "without block"; continue
        fm, body = parse_frontmatter(raw)
        title = fm.title or first_h1(body) or filename
        area = fm.area or first_folder(path)
        key_ideas = bullets of key-idea section
        connections = wikilinks of connections section (dedup, no indexes, no self)
        outside_hash = sha256(text without inside of ai block)
        inside_hash = sha256(inside of ai block)
        id = slugify(relative_path)
        meta = ConceptMeta(id, title, area, path, ..., hashes, markers, newline, bom)
        if id already seen: error "collision"
    return concepts

state.transition(state, new_status):
    validate_transition(state.status, new_status)
    if state.status not in (failed, needs_review): state.last_good_state = state.status
    state.status = new_status
    update timestamps
    return state

save_state(state):
    if backend == sqlite: upsert row
    else: write tmp file; os.replace(tmp, estado.json)
```

---

## 6. Annotated real code

The outside-hash, which is the invariant the writer later verifies:

```python
# registry.py
def content_hash_outside(text, marker_start=..., marker_end=...):
    outside = extract_outside(text, marker_start, marker_end)
    if outside is None:
        return None
    return hashlib.sha256(outside.encode("utf-8")).hexdigest()
```

The transition guard:

```python
# state.py
if not force:
    validate_transition(self.status, new)

# Conservar el ultimo estado "bueno" antes de fallar.
if self.status not in (ConceptStatus.FAILED, ConceptStatus.NEEDS_REVIEW):
    self.last_good_state = self.status
```

The atomic JSON save:

```python
# state.py
tmp = cdir / ".estado.json.tmp"
tmp.write_text(json.dumps(to_dict(state), ensure_ascii=False, indent=2), encoding="utf-8")
tmp.replace(target)
```

---

## 7. Edge cases and failure modes

- **Note without an AI block**: skipped by `scan_vault` (listed as "without block").
- **Invalid frontmatter**: raises `InvalidFrontmatterError`.
- **Two notes with the same path-slug**: `ConceptModelError("Colision de concept_id")`.
- **Renaming a note**: changes its id. This is v1's known identity flaw.
- **BOM / CRLF**: detected and preserved (`has_bom`, `newline`).
- **Corrupted `estado.json`**: `load_state` returns `None` on JSON errors.
- **Terminal states**: `completed` has no outgoing transitions; `force` bypasses validation.
- **SQLite and JSON backends mixed**: the backend is resolved from config; if it changes between runs, the old state is invisible.

---

## 8. How to verify it yourself

```powershell
cd it-concept-map
py -m pytest test/test_state.py test/test_imports.py -q

# Inspect a concept's state
py cli.py status "<concept id>"

# List concepts and their status
py cli.py list
```

---

## 9. What this means for the product

**What it protects:** the vault's human content (hashes), and the ability to restart a long batch without losing progress (state).

**What to watch when changing it:**
- The id-from-path decision is load-bearing for v1; do not "fix" it silently, v2 exists for that.
- Any new persisted artifact must carry `schema_version`.
- Keep atomic writes.

**Known limits:**
- Identity tied to the path.
- Dataclass contracts without runtime validation.
- Two persistence backends that must be kept in sync manually.
