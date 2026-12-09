# v2_09 — C6 Links: connecting the knowledge base to the Journey

> `ikm/content/links.py`.

---

## 1. What it is for

The Journey tells the story; the knowledge base explains the concepts. C6
produces the bridge: for each concept, which Journey records touched it.

```json
{
  "c_AB12CD34EF": ["j_KK11LL22MM", "j_QQ33RR44SS"],
  "c_ZZ99YY88XX": ["j_QQ33RR44SS"]
}
```

This is what lets the site show "HTTP" and then say: *you used this in this
project, in this course*. It is the difference between a dictionary and a
personal map.

C6 does **not** infer links. A record is linked to a concept only because the
human wrote that concept uid in the record's `concept_uids` field.

---

## 2. When it runs

```
C5 journey (approved records only)
      │
      ▼
C6 links ──► journey/links.json ──► C7 gate ──► release
```

---

## 3. How it is resolved

```python
def generar_links(registros, conceptos_uids):
    links = {}
    for reg in registros:
        uid = getattr(reg, "uid", None) or (reg.get("uid") if isinstance(reg, dict) else None)
        concepts = getattr(reg, "concept_uids", None) or (
            reg.get("concept_uids", []) if isinstance(reg, dict) else []
        )
        if not uid:
            continue
        for cuid in concepts:
            if cuid not in conceptos_uids:
                raise LinksError("invalid_concept_uid", etapa="C6",
                                 detalle={"record": uid, "uid_inexistente": cuid})
            links.setdefault(cuid, [])
            if uid not in links[cuid]:
                links[cuid].append(uid)
    return links
```

Properties:

- **Direction**: concept → records (one concept, many records).
- **Existence check**: a uid that is not in the release aborts. A dangling
  reference is a hard error, not a warning.
- **No duplicates**: `if uid not in links[cuid]`.
- **Accepts models or dicts**: `getattr` with a `dict` fallback, so the function
  works with Pydantic objects and with raw JSON.
- **Records without uid are skipped**, not crashed on.

### Saving

```python
def guardar_links(links, workdir):
    journey_dir = workdir / "journey"
    journey_dir.mkdir(parents=True, exist_ok=True)
    dest = journey_dir / "links.json"
    texto = json.dumps(links, ensure_ascii=False, sort_keys=True, indent=2)
    fd, tmp = tempfile.mkstemp(dir=str(journey_dir), prefix="links.", suffix=".tmp")
    ...
    os.replace(tmp, dest)
    return dest
```

Same atomic-write pattern as everywhere else, with `sort_keys=True` for a
deterministic file.

---

## 4. Why this way and not another

**Why a concept → records map instead of the reverse?** Because the retrieval
and the UI start from a concept ("I am reading about HTTP; what did I do with
it?"). The reverse map (record → concepts) is already in the record itself
(`concept_uids`).

**Why abort on an invalid uid?** Because a link to a non-existent concept is a
data bug: the JSON would point to nothing and the UI would either crash or
silently drop it. Failing at build time is cheaper.

**Why not infer links by matching the record's technologies to concept titles?**
Because that is exactly the kind of guess this project refuses to present as
knowledge. A human decides; the code only transcribes.

---

## 5. Pseudocode

```text
generate_links(records, concept_uids):
    links = {}
    for record in records:
        uid = record.uid
        if not uid: continue
        for concept in record.concept_uids:
            if concept not in concept_uids: abort("invalid_concept_uid")
            links[concept] ||= []
            if uid not in links[concept]:
                links[concept].append(uid)
    return links

save_links(links, workdir):
    text = json.dumps(links, sort_keys=True, indent=2)
    tmp = temp_file(workdir / "journey")
    write(tmp, text); fsync(tmp)
    os.replace(tmp, workdir / "journey" / "links.json")
```

---

## 6. Annotated real code

The existence check, which turns a dangling reference into a build error:

```python
# ikm/content/links.py
if cuid not in conceptos_uids:
    raise LinksError("invalid_concept_uid", etapa="C6",
                     detalle={"record": uid, "uid_inexistente": cuid})
```

The deduplication of a record appearing twice for the same concept:

```python
links.setdefault(cuid, [])
if uid not in links[cuid]:
    links[cuid].append(uid)
```

---

## 7. Edge cases and failure modes

- **Record with an unknown concept uid**: abort with both uids in the detail.
- **Record with no `concept_uids`**: contributes nothing (valid).
- **Duplicate concept in one record**: added once.
- **Record without uid**: skipped silently. Arguably it should be an error, but
  in practice uid-less records are filtered earlier.
- **Non-approved records**: C6 receives only what C5 approved, so it does not
  re-check publication. If called with unfiltered records, it would link them.
- **Empty Journey**: `{}` is written; the frontend shows the empty state.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_l1_content.py -k links -q

# Inspect the generated file
Get-Content ikm/workdir/journey/links.json -Raw | ConvertFrom-Json
```

---

## 9. What this means for the product

**What it protects:** the connection between "what I know" and "what I lived".
It is the feature that makes the project personal rather than a generic wiki.

**What to watch when changing it:**
- Keep the direction (concept → records) unless you also update consumers.
- Keep aborting on dangling uids.
- Never add inference here: this file is a transcription of human decisions.

**Known limits:**
- No reverse index is written (it is recoverable from records).
- No ordering guarantee beyond record processing order.
