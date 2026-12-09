# v2_05 — C2 Identity: a name that survives renames

> `ikm/content/identity.py`.

---

## 1. What it is for

Notes get renamed, moved between folders, retitled. If identity were derived
from the path or the title, every rename would break the graph, the Journey
links and the history. C2 solves that by assigning each concept an **opaque,
permanent uid** and keeping the mapping in an external registry.

Analogy: a person's passport number. You can change your name, your address,
even your country of residence; the passport number stays the same.

```
vault note ──► ParsedConcept (C1, has path/title/content hash)
                    │
                    ▼
              C2 identity ──► IdentifiedConcept (uid + parsed)
                    │
                    ▼
        .pipeline/identity-registry.yml
        entries:
          - uid: c_XXXXXXXXXX
            ruta:  ...
            titulo: HTTP
            content_hash: ...
```

The registry lives **outside the vault**. C2 never writes a uid into a note and
never modifies the vault.

---

## 2. When it runs

```
C1 parse ──► C2 identity ──► C3 graph ──► C4 relations ...
```

Every later stage refers to concepts by `uid`, never by path or title.

---

## 3. How it is resolved

### 3.1 The registry

YAML, versioned, with a list of entries:

```yaml
version: 1
entries:
  - uid: c_AB12CD34EF
    ruta: C:/.../IT-Mind-Map/Backend/HTTP.md
    titulo: HTTP
    content_hash: 3f2a...
```

- Missing registry → an empty one is started.
- Invalid YAML or a non-map → `AbortStage("invalid_registry")`.
- Saving is atomic: write `.tmp`, then `os.replace`.

### 3.2 The assignment algorithm

For each parsed concept, in order:

```
1. Same path already registered?
      → reuse its uid, refresh title/hash.

2. New path: search ORIGINAL entries (not ones created in this run)
   for matching content_hash or title:
      → exactly 1 candidate: it is a rename. Reuse uid, update path.
      → more than 1: abort "rename_ambiguous" (never guess).
      → 0: continue.

3. No match: generate a new uid (nuevo_uid("concept")).
      If it somehow collides with a used uid → abort "uid_duplicado".
```

At the end, a second duplicate check over the whole result list, then the
registry is written back.

### 3.3 Why the order matters

- **Path first**: the path is the strongest signal. If the file is still there,
  it is the same concept even if its text changed.
- **Hash or title second**: when the path is new, the content hash catches a
  pure move/rename, and the title catches an edited move.
- **Original entries only**: an entry created earlier in the same run must not
  be matched again by hash/title, or two notes could end up sharing a uid.
- **Abort on ambiguity**: if two old concepts both match by title or hash,
  choosing one would be a silent corruption. Better to stop and let a human
  resolve it.

---

## 4. Why this way and not another

**Why not write the uid into the frontmatter of the note?** Because the vault is
read-only by contract. The registry is the v2 equivalent of a sidecar database:
the vault remains pristine and can still be edited by a human in Obsidian.

**Why not use the path as identity (like v1)?** That is exactly the v1 flaw:
renaming broke everything. Path is used as a *hint*, not as identity.

**Why abort on ambiguity instead of picking the best candidate?** A wrong uid
merge is very hard to detect later: the graph and the Journey would silently
point at the wrong concept. An abort is visible and cheap.

**Why a YAML registry instead of a database?** It is human-readable, diffable
in git, and has no runtime dependency. The registry is small (one entry per
concept).

**Tradeoff you should know**: a note replaced at the same path by a completely
different concept keeps the old uid, because path wins. That is intentionally
conservative: path stability is assumed, content replacement is unusual.

---

## 5. Pseudocode

```text
assign_uids(parsed_concepts, registry_path):
    registry = load_yaml(registry_path) or {version: 1, entries: []}
    original = copy(registry.entries)
    by_path = map(path -> entry) for original entries with a path
    used_uids = set(uid of original entries)
    consumed = set()
    result = []

    for pc in parsed_concepts:
        if pc.path in by_path:
            e = by_path[pc.path]
            e.hash, e.title = pc.hash, pc.title
            result.append(Identified(uid=e.uid, parsed=pc))
            continue

        candidates = unique entries in original where
                     (hash matches) or (title matches)
                     and uid not consumed

        if len(candidates) == 1:
            e = candidates[0]
            e.path, e.hash, e.title = pc.path, pc.hash, pc.title
            consumed.add(e.uid); by_path[pc.path] = e
            result.append(Identified(uid=e.uid, parsed=pc))

        elif len(candidates) > 1:
            abort("rename_ambiguous", candidates)

        else:
            uid = new_uid("concept")
            if uid in used_uids: abort("uid_duplicado")
            used_uids.add(uid)
            entry = {uid, path, hash, title}
            registry.entries.append(entry); by_path[path] = entry
            result.append(Identified(uid=uid, parsed=pc))

    if duplicate uids in result: abort("uid_duplicado")
    registry.entries = entries
    atomic_save_yaml(registry_path, registry)
    return result
```

---

## 6. Annotated real code

The strongest-signal-first rule:

```python
# ikm/content/identity.py
if ruta and ruta in by_ruta:
    entry = by_ruta[ruta]
    uid = entry["uid"]
    entry["content_hash"] = content_hash
    entry["titulo"] = titulo
```

The rename match, searching only the original snapshot:

```python
for e in entries_originales:
    if e.get("uid") in consumidos:
        continue
    match_hash = bool(content_hash and e.get("content_hash") == content_hash)
    match_titulo = bool(titulo and e.get("titulo") == titulo)
```

The atomic registry save:

```python
tmp = ruta.with_suffix(".tmp")
tmp.write_text(yaml.safe_dump(datos, allow_unicode=True, sort_keys=True), encoding="utf-8")
_os.replace(tmp, ruta)
```

`sort_keys=True` keeps the registry diff stable in git: entries do not shuffle
between runs.

---

## 7. Edge cases and failure modes

- **Two notes with the same title** (a real case: "HTTP" in Backend and in
  Networking): a new note titled HTTP with a new path would match both
  candidates → `rename_ambiguous`. This is the honest outcome; the registry
  should already contain both, so the normal path lookup handles them.
- **Registry entry with a uid but no path**: skipped by `by_ruta`, still in
  `entries_originales` for rename matching.
- **Duplicate uid in the registry**: the final result check aborts.
- **Note deleted from the vault**: its registry entry stays (orphan). C2 never
  deletes entries; a future cleanup step would be needed.
- **Same content in two notes**: hash matches two entries → ambiguous abort
  unless consumed. Duplicated notes are a real human mistake; aborting is
  correct.
- **`detectar_renombre` helper**: defined in the module but the logic inside
  `asignar_uids` is inlined; the helper is used by tests, not the main path.
- **`consumidos.add(uid)` appears twice**: harmless duplicate line (a leftover).

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_identity.py -q

# Inspect the registry after a release build
Get-Content ikm/workdir/identity-registry.yml -TotalCount 20

# Rename a fixture note and rebuild: the uid must be preserved
```

The test suite is the best specification: it covers new assignment, path reuse,
rename by hash, rename by title, and the ambiguity abort.

---

## 9. What this means for the product

**What it protects:** continuity. History, graph edges and Journey links keep
pointing at the same concept even when the note moves.

**What to watch when changing it:**
- The registry is critical state: back it up with the release workdir.
- Never resolve an ambiguity by "picking one": fix the registry.
- Changing the match rules (hash/title/path order) changes identities across
  releases.

**Known limits:**
- Deleted concepts leave orphan entries.
- Identity is only as stable as the registry file; losing it means new uids for
  everything.
- The module has a legacy alias (`asignar_uids_simple`) and a cosmetic
  mojibake in its docstring; neither affects behavior.
