# v2_12 — C9 Package + release assembly: from artifacts to an immutable release

> `ikm/content/package.py`, `ikm/content/release_files.py`,
> `ikm/content/areas_catalog.py`, `ikm/content/release_build.py`.

---

## 1. What it is for

After C8, the system holds artifacts in memory/disk. C9 turns them into the
thing every consumer reads: a **release directory** that is self-contained,
immutable and verifiable.

```
workdir/releases/<release_id>/
   manifest.json          counts + files (path, sha256) + release_id
   release.json           lightweight bootstrap index for the frontend
   areas.json             the 10 areas with counts and framing
   graph.json             nodes with positions + edges with relation uid
   relations.json         all relations
   client-index.json      compact search entries
   chunks.json            retrieval chunks
   graph-positions.json   deterministic layout
   concepts/<uid>.json    one file per concept (lazy loaded)
```

Analogy: packing a shipment. C0–C8 built the items; C9 weighs each box, writes
the packing list with real weights (not expected ones), seals the container and
gives it a tracking number derived from its contents.

---

## 2. When it runs

It is the last content stage, orchestrated by `release_build()`:

```
C0 inventory
 └─ C1 parse
     └─ C2 identity (registry)
         └─ C3 graph
             └─ C4 relations (enrich + collapse)
                 └─ C5/C6 journey (skipped when no curated records)
                     └─ C7 gate
                         └─ C8 derivados
                             └─ C9 package ──► release directory + manifest
```

---

## 3. How it is resolved

### 3.1 Area catalog (`areas_catalog.py`)

The vault has one numbered directory per area. The catalog is a fixed list:

```python
_AREAS = [
    ("software engineering", "software-engineering", "Software Engineering"),
    ...
    ("project management", "project-management", "Project Management"),
]
```

- The **area uid is the slug** (`backend`, `frontend`, ...). It is stable,
  readable and doubles as the frontend color token.
- The **order** is the vault directory order (1..10).
- `area_uid_por_ruta` splits a path into segments, strips the numeric prefix
  (`05 - `), lowercases, and returns the first matching area uid.

Why a fixed catalog instead of discovering directories? The area set is a
product decision, not a filesystem accident. A new folder in the vault should
not silently create a new area. The catalog is the contract.

### 3.2 Release file builders (`release_files.py`)

Pure functions that assemble the payloads:

**`construir_areas_json`** — the `Area` contract plus a computed count and
optional framing from `ikm/areas/<slug>.yaml`:

```json
{"uid": "backend", "name": "Backend", "order": 3, "color_token": "backend",
 "count": 42, "context_framing": "...", "professional_roles": [...]}
```

**`construir_ficha`** — one concept file. It carries the contract fields plus
navigation metadata (`tags`, `numero`, `sections_missing`), and always keeps
the verification marks:

```python
"verification_marks": marcas,
```

The marks are integrity signals from the source; hiding them would make the
release look more certain than the vault is.

**`agregar_vecinos`** — adds `related_uids` to every concept, treating relations
as undirected for navigation purposes (if A relates to B, B's page should show
A), sorted for determinism.

**`construir_graph_json`** — nodes sorted by uid, edges carrying the relation uid,
type, `cross_area` and `has_explanation`. The edge uid is what lets the UI open
the explanation in under 300 ms without recomputing identity.

**`construir_release_json`** — the frontend bootstrap: counts, area summaries and
a concept index. It deliberately does **not** include `release_id`:

```python
# No incluye release_id: vive en manifest.json y en el nombre del
# directorio (evita referencia circular con el hash de contenido).
```

If `release.json` contained the release id, and the release id is the hash of
the files including `release.json`, you get an impossible equation. Excluding
it breaks the cycle.

### 3.3 Packaging (`package.py`)

**Release id:**

```python
def calcular_release_id(archivos):
    contenido_hash = _hash_contenido_release(archivos)
    fecha = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"{fecha}-{contenido_hash[:8]}"
```

Two parts with two jobs:

- `contenido_hash` = sha256 over sorted `(path, sha256)` pairs. The **date is not
  part of the hash**, so the same content gives the same hash forever.
- The date prefix makes the id human-readable and unique per day.

Consequence to be aware of: the same content rebuilt on a different day gets a
different `release_id` (different date prefix, same content hash). The content is
deterministic; the id is date-qualified.

**Writing and verifying:**

```python
def escribir_archivos_release(release_dir, payloads):
    for rel in sorted(payloads):
        destino = release_dir / rel
        escritura_atomica(destino, serializar_json(payloads[rel]))
        archivos.append({"path": rel, "sha256": sha256_file(destino)})
    return archivos
```

The hash recorded is the hash **of the bytes actually on disk**, not of the
in-memory object. If serialization changed something, the manifest tells the
truth.

`empaquetar` then verifies every entry against disk:

```python
for a in archivos:
    p = release_dir / a["path"]
    if not p.is_file():
        raise HashMismatchError("missing_release_file", ...)
    if sha256_file(p) != a["sha256"]:
        raise HashMismatchError("hash_mismatch", ...)
```

Fail-closed: a release with a missing or mismatched file is not produced.

`guardar_manifest` writes `manifest.json` and updates
`releases/latest.json` (a pointer, not a copy).

### 3.4 The full build (`release_build.py`)

It wires the stages on the real vault and writes the payloads. The parts worth
understanding:

- **Predicted hash before writing:**

```python
archivos_predichos = [
    {"path": p, "sha256": sha256_bytes(serializar_json(o))}
    for p, o in sorted(payloads.items())
]
release_id = calcular_release_id(archivos_predichos)
```

Then the files are written and the manifest is computed from real hashes. If
the predicted id differs from the real one, the build aborts:

```python
if manifest["release_id"] != release_id:
    raise HashMismatchError("release_id_mismatch", ...)
```

That is a strong self-check: prediction and reality must agree, which proves
serialization is canonical and nothing changed between planning and writing.

- **Per-concept files**: `concepts/<uid>.json` lets the site load one concept
  on demand instead of the whole KB.
- **Vault hash** is stored in the manifest after the gate.

---

## 4. Why this way and not another

**Why a directory of JSON instead of a database for the release?** Static
hosting: the site must work with no backend. JSON files are servable by any CDN,
cacheable, diffable and inspectable without tooling.

**Why verify hashes against disk instead of trusting the writer?** Because the
promise of a release is "what the manifest says is what the bytes are". A bug in
serialization or a partial write must surface as an abort, not as a subtly wrong
site.

**Why is the release id content-derived?** So two releases can be compared: same
id prefix = same content. It also makes rollback unambiguous (a release is never
edited in place).

**Why is `release_id` excluded from `release.json`?** Circular reference, as
explained above.

**Why one file per concept?** The graph view needs all nodes, but the concept
page needs one full note. Splitting keeps the initial download small (the
frontend budget is < 250 KB of initial JS; data follows the same logic).

**Why is the manifest's `schema_version` an int (`1`) while contracts use
`"2.0.0"`?** They are different version domains: the release bundle format vs
the data contracts. It is a known inconsistency worth unifying eventually.

---

## 5. Pseudocode

```text
release_build():
    config = Config(); publish = PublishConfig.load()
    runner = ContentRunner(workdir, config, publish.vault_root)
    areas = area_catalog(vault_root)

    concepts_inventory = run C0(publish)
    parsed = run C1(files(publish), publish)
    identified = run C2(parsed, registry)
    relations, broken = run C3(parsed, identified, registry)
    relations = collapse_reciprocals(enrich(relations, wikilink_info))
    # C5/C6 skipped when there are no curated records
    gate(concepts=identified, relations=relations, ...)
    derived = {chunks, bm25, client_index, positions}

    payloads = {
        "release.json": bootstrap_index(concepts, areas, counts),
        "areas.json": areas_with_counts,
        "graph.json": graph(nodes=positions, edges=relations),
        "relations.json": relations,
        "client-index.json": client_index,
        "chunks.json": chunks,
        "graph-positions.json": positions,
        for each concept: "concepts/<uid>.json": ficha,
    }

    predicted = [{path, sha256(canonical_json(payload))} for payload in payloads]
    release_id = date_utc() + "-" + hash(predicted)[:8]

    written = write_each_payload_atomically(release_dir, payloads)  # real hashes
    manifest = package(release_id_from(written), counts, written, verify_against=release_dir)

    if manifest.release_id != release_id: abort("release_id_mismatch")
    manifest.vault_hash = vault_hash
    save(manifest); update(latest.json)
```

---

## 6. Annotated real code

The release id: date outside the hash.

```python
# ikm/content/package.py
contenido_hash = _hash_contenido_release(archivos)
fecha = datetime.now(timezone.utc).strftime("%Y-%m-%d")
return f"{fecha}-{contenido_hash[:8]}"
```

The on-disk verification loop:

```python
real = sha256_file(p)
if real != a["sha256"]:
    raise HashMismatchError("hash_mismatch", etapa="C9",
                            detalle={"archivo": a["path"], "esperado": a["sha256"], "real": real})
```

The graph edge carrying provenance:

```python
# ikm/content/release_files.py
aristas.append({
    "uid": uid, "source": su, "target": tu,
    "type": tipo, "cross_area": cross, "has_explanation": tiene,
})
```

The self-check that prediction equals reality:

```python
# ikm/content/release_build.py
if manifest["release_id"] != release_id:
    raise HashMismatchError("release_id_mismatch", etapa="C9",
                            detalle={"predicho": release_id, "real": manifest["release_id"]})
```

---

## 7. Edge cases and failure modes

- **Same content, different day**: different `release_id` (date prefix). The
  content hash is identical; do not use the full id to prove determinism.
- **A file edited after hashing, before verification**: `hash_mismatch` abort.
- **A payload missing from disk**: `missing_release_file` abort.
- **Payload path with a directory**: `escritura_atomica` creates parents, so
  `concepts/<uid>.json` works.
- **Concept with no area**: `area_uid` is `None`; the layout groups it under
  `"sin-area"`; the UI must handle it.
- **Area with zero concepts**: still in `areas.json` with `count: 0`, but the
  manifest counts only areas with `count > 0`.
- **Journey**: `release_build` hardcodes 0 records and skips C5/C6. Until records
  are curated, the release has no Journey content.
- **CLI import bug**: `ikm/content/cli.py` currently ends with a stray `PYEOF`
  line, so importing it raises `NameError` (verified). This is a heredoc
  artifact, not a design issue; deleting that line fixes it. Documented in
  `v2_13_cli.md`.

---

## 8. How to verify it yourself

```powershell
# Build a release (from the project root)
py -m ikm.content.cli release build

# Inspect the manifest
$m = Get-Content ikm/workdir/releases/*/manifest.json -Raw | ConvertFrom-Json
$m.release_id
$m.counts

# Verify every listed file really hashes as the manifest says
foreach ($f in $m.files) {
  $real = (Get-FileHash ("ikm/workdir/releases/" + $m.release_id + "/" + $f.path) -Algorithm SHA256).Hash.ToLower()
  if ($real -ne $f.sha256) { "MISMATCH: $($f.path)" }
}

# Compare content hashes of two builds (ignore the date prefix)
$m2 = Get-Content ikm/workdir/releases/latest.json -Raw | ConvertFrom-Json
$m2.release_id.Substring(11)   # content hash prefix
```

Expected on the real vault: 255 concepts, 10 areas, 472 relations, 2295 chunks.

---

## 9. What this means for the product

**What it protects:** the release is the product's ground truth. If it is
consistent, the site and the chatbot are consistent.

**What to watch when changing it:**
- Adding a payload changes every hash and therefore every release id: that is
  expected, but it invalidates cached comparisons.
- Never write a release in place. New id, new directory.
- Keep the predicted-vs-real self-check; it is the cheapest way to catch
  serialization drift.

**Known limits:**
- The release id embeds the date, so "same content → same id" is false across days.
- `manifest.schema_version` is an integer unrelated to the contracts' `2.0.0`.
- `release publish`, `diff` and `resume` are still placeholders; publishing today
  is a manual copy/deploy step.
- Journey is wired as empty in the build path.
