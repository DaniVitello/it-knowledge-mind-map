# v2_08 — C5 Journey: validating the learning record

> `ikm/content/journey.py`.

---

## 1. What it is for

The **Journey** is the author's side of the map: projects, roles, courses,
certifications, self-study, job changes. Unlike the knowledge base, it is not
written by a pipeline: a human curates each record. C5's job is therefore
different from the other content stages:

- **validate** curated records (hash, referenced uids, evidence),
- **process evidence** (images, video, documents, links),
- **let only `approved` records into the release**.

Analogy: a museum registrar. The curator decides what goes on display; the
registrar checks the paperwork, the condition of the piece and that the
inventory numbers match. The registrar never writes the placard.

---

## 2. When it runs

Between C4 and C6, and only meaningfully in **Entrega 2** (the Journey phase):

```
C4 relations
      │
      ▼
C5 journey (records curated by the author) ──► C6 links ──► C7 gate
```

In a release with no Journey records, C5 simply returns an empty list.

---

## 3. How it is resolved

### 3.1 Publication is a three-level state machine

The `JourneyRecord.publication` field is `private` / `candidate` / `approved`.
Only `approved` passes:

```python
for reg in registros:
    if reg.publication not in ("approved",):
        continue
    validar_registro(reg, conceptos_uids)
    validados.append(reg)
```

`private` is the default. A record becomes `candidate` when curated, and
`approved` only by explicit human decision. If the content of an approved
record changes, its hash no longer matches and it must go back to `candidate`.

### 3.2 Validation

```python
def validar_registro(reg, conceptos_uids, hash_original=None):
    if reg.publication == "approved" and hash_original and reg.content_hash != hash_original:
        raise ApprovedRecordChangedError(...)
    for cuid in reg.concept_uids:
        if cuid not in conceptos_uids:
            raise JourneyError("invalid_concept_uid", ...)
    for evid in reg.evidence_uids:
        if not evid:
            raise MissingEvidenceError(...)
    return reg
```

- An approved record whose hash changed → abort. Approval is tied to content,
  not to a path.
- Every linked concept must exist in the release → abort otherwise.
- Evidence references must be non-empty.

### 3.3 Evidence processing

The design describes four evidence kinds:

| Kind | Intended treatment | Current state |
|---|---|---|
| image | strip EXIF, resize, WebP, OCR | `_procesar_imagen` does EXIF-free WebP + resize; "OCR" only scans the file name |
| video | mandatory manual review | checked: `review` must be `manually_reviewed` |
| document / code | secret and PII scan | `_procesar_documento` scans text; called from the curation flow |
| link | verify it responds | `_verificar_enlace` does a HEAD request; called from the curation flow |

The image path:

```python
img = Image.open(ruta)
if img.mode not in ("RGB", "RGBA"):
    img = img.convert("RGB")
# resize to max 1920 px, then:
img.save(dest, format="WEBP", quality=85, method=6)
```

Re-encoding through Pillow without copying metadata strips EXIF by
construction: the saved pixels contain no GPS coordinates, camera model or
timestamps from the original file.

The storage key is content-addressed: `{sha[:16]}-{stem}.webp`. The same image
always lands on the same key; a different image never overwrites it.

### 3.4 What is a stub and what is real

Honesty matters here:

- Real: WebP conversion, resize, EXIF removal, secret/PII regex scanning,
  approved-only filtering, concept-uid validation, hash check.
- Weak: OCR is not implemented (the comment says it scans the file name);
  `_verificar_enlace` and `_procesar_documento` exist but are not called from
  `C5_journey`; the evidence check verifies non-empty strings, not that the
  evidence actually exists in the release.

---

## 4. Why this way and not another

**Why is publication a three-level enum instead of a boolean?** Because
"candidate" is a real state: curated but not yet approved. A boolean would force
either publishing drafts or losing them.

**Why tie approval to a content hash?** So that editing an approved record
silently does not keep the approval. The hash is the proof that what was
approved is what is published.

**Why is the record written by a human and only validated by code?** A Journey
record is a personal narrative: dates, decisions, results. A model drafting it
would invent or distort. The pipeline's role is checking, not authoring.

**Why content-addressed storage for images?** Deduplication and integrity: the
file name is derived from the content, so a mismatch is detectable and the same
image cannot exist twice with different names.

---

## 5. Pseudocode

```text
C5_journey(records, concept_uids, evidences, storage_dir):
    validated = []
    for reg in records:
        if reg.publication != "approved": continue
        if hash_original and reg.content_hash != hash_original:
            abort("approved_record_changed")
        for cuid in reg.concept_uids:
            if cuid not in concept_uids: abort("invalid_concept_uid")
        for e in reg.evidence_uids:
            if e is empty: abort("missing_evidence")
        validated.append(reg)

    for ev in evidences:
        if ev.kind == image and not ev.storage_key: abort("missing_storage_key")
        if ev.kind == video and ev.review != manually_reviewed: abort("video_not_reviewed")
        # document/code/link scanned/verified in the curation flow

    return validated

process_image(path, storage_dir):
    raw = read(path); sha = sha256(raw)
    img = open(path)                    # Pillow
    img = to_rgb_if_needed(img)
    img = resize_if_larger(img, 1920)
    key = sha[:16] + "-" + stem + ".webp"
    img.save(storage_dir / key, WEBP, quality=85)
    return Evidence(uid="e_"+sha[:10].upper(), storage_key=key, mime="image/webp",
                    size=file_size, review=manually_reviewed)
```

---

## 6. Annotated real code

The approval gate:

```python
# ikm/content/journey.py
if reg.publication not in ("approved",):
    continue
```

The hash check that reopens a changed approval:

```python
if reg.publication == "approved" and hash_original and reg.content_hash != hash_original:
    raise ApprovedRecordChangedError(
        "approved_record_changed", etapa="C5",
        detalle={"uid": reg.uid, "hash_original": hash_original, "hash_actual": reg.content_hash},
    )
```

The EXIF-free save (no `exif=` argument, new file written from pixel data):

```python
img.save(dest, format="WEBP", quality=85, method=6)
```

The honest comment about OCR:

```python
# OCR: escanear texto alternativo (si hay) para marcar tokens
# (El OCR real se diferencia; aca solo escaneamos el nombre del archivo)
```

---

## 7. Edge cases and failure modes

- **Approved record edited**: hash mismatch → abort. The author must re-approve.
- **Concept uid removed from the release**: abort. Fix the record or the KB.
- **Pillow not installed**: `JourneyError("missing_dependency")`. The image step
  cannot run without it.
- **Missing image file**: `MissingEvidenceError`.
- **Video without manual review**: abort (though the enum currently has only
  `manually_reviewed`, so this is a no-op until more states exist).
- **Evidence uid typo**: only checked for non-empty, not existence. A typo can
  pass validation; the gate/links step may catch it later.
- **Hash check is only active when the caller passes `hash_original`**;
  `C5_journey` currently does not, so the check is dormant in the batch path.
- **Non-UTF-8 documents**: read with `errors="replace"`, so scanning is
  approximate but never crashes.
- **Mojibake in the module docstring** (`â€”`): cosmetic encoding artifact, no
  behavioral effect.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_l1_content.py -k journey -q

# Inspect approved records in a release
Get-Content ikm/workdir/releases/*/journey/records.json -Raw | ConvertFrom-Json |
  Where-Object publication -eq approved
```

With zero curated records the Journey section is empty by design; the frontend
shows an honest empty state.

---

## 9. What this means for the product

**What it protects:** the boundary between "I did this" and "I published this".
Nothing enters the release without an explicit approval, and an approval is
invalidated by edits.

**What to watch when changing it:**
- Keep approval tied to the content hash.
- Do not let the pipeline generate Journey records: validate, never author.
- OCR is the biggest missing piece for images; until then, a human must look at
  every image.

**Known limits:**
- The hash check is not wired into the batch path.
- Evidence existence is not fully validated.
- Video is "reviewed manually" by convention, with no automated check that a
  human actually looked at it.
