# v1_04 — Validation and writer: quality gate and the only hand that touches the vault

> `it-concept-map/validation/validation.py`, `it-concept-map/writer/writer.py`.

---

## 1. What it is for

Two opposite responsibilities:

- **Validation** decides whether a synthesized note is good enough to be written. It is a deterministic reviewer: structure, evidence, pedagogy, honesty.
- **Writer** is the *only* component in v1 allowed to modify the vault, and it modifies exactly one region: the inside of the `ai:start` / `ai:end` block.

Analogy: validation is the proofreader; the writer is the surgeon who must operate only on the marked organ and must prove the rest of the body is untouched.

---

## 2. When it runs

```
synthesis.json
      │
      ▼
ValidationPhase ──► validation.json ──► (valid) ──► writing_phase ──► vault
      │                                            │
      └─ (invalid) ──► failed                      └─ state: written → completed
```

---

## 3. How it is resolved

### 3.1 Validation checks

`validate(concept, synthesis_data, sources)` accumulates issues from many independent checks:

| Check | What it enforces |
|---|---|
| sections | the 10 required sections exist and are ≥ 20 chars |
| total length | 100 ≤ chars ≤ 14000 |
| review questions | at least 3 `?` |
| structure | each required `## heading` is present |
| invented URLs | every URL in the text exists in `sources.json` |
| invented data | versions (`v1.2.3`) and percentages must appear in the sources |
| copy-paste | long paragraphs that match a preserved source excerpt |
| cross-links | wikilinks belong to the concept's connections map |
| context | the area name appears in the text |
| relations | "Conexiones" mentions ≥ 2 concepts and explains the relation nature |
| sources | at least 2 level 1/2 sources when there are ≥ 3 sources |
| actuality | "Estado actual" distinguishes stable foundation from modern practice |
| depth | no section is too short |
| pedagogy | enough review questions |
| integrity | no `TODO` / `XXX` |
| format | at least one `##` heading |
| file safety | the note's parent directory exists |
| security | (via the above) |

The result is persisted as `validation.json` with `score`, per-dimension
`checks`, `metrics`, `blocking_failures` and a `verdict`:

- 0 issues → `approved`
- 1–5 issues → `needs_fix`
- more → `rejected`

State: `validated` if valid, `failed` otherwise.

### 3.2 Writer invariants

The writer's contract is unusually strict, and every rule exists to protect
human content:

1. Read the note as bytes, decode UTF-8 (BOM preserved by not stripping it from the written text).
2. Find exactly one start and one end marker, in order. Missing/duplicate/reversed → typed error. **Markers are never inserted automatically.**
3. Hash the outside (everything except the block interior).
4. Detect concurrent edits: if the outside hash from the scan no longer matches, or mtime changed, abort.
5. Build the new text by replacing **only** the inside.
6. Verify in memory before touching disk.
7. Backup the original (byte copy, mtime preserved).
8. Atomic write: temp file on the same filesystem + `os.replace`.
9. Verify by **re-reading from disk**: outside hash + byte equality, marker count,
   inside equals the validated synthesis, frontmatter byte-identical and
   semantically identical, required headings preserved, outside wikilinks unchanged.
10. On any verification failure: restore the backup byte-for-byte and raise.

State integration: `validated → written` (`mark_written`) and, after the
definition-of-done check, `written → completed` (`mark_completed`). Errors →
`failed`.

---

## 4. Why this way and not another

**Why validate deterministically instead of with a model?** Because quality rules here are checkable (sections, URLs, lengths). A deterministic check is reproducible, free and cannot be persuaded. A model reviewer could complement it, but not replace it.

**Why is the writer restricted to the AI block?** The vault is the author's. The AI may improve its own block; it may not touch the human's frontmatter, key ideas, connections or navigation.

**Why verify by re-reading from disk?** Because buffers lie: a write can be partial, an OS can reorder, an encoding can differ. The only truth is what is on disk.

**Why backup + restore?** A verification failure after a write would leave the vault modified. Restoring the byte-identical backup makes the operation effectively transactional.

**Why typed marker errors?** "Missing markers" and "duplicate markers" need different human responses. A generic error would hide which one happened.

**Why detect concurrent edits?** Obsidian may save the note while the pipeline is writing. Overwriting a human edit would be data loss.

---

## 5. Pseudocode

```text
validate(concept, synthesis, sources):
    issues = []
    issues += sections_present_and_long_enough
    issues += total_length_bounds
    issues += at_least_3_review_questions
    issues += required_headings
    issues += urls_are_in_sources
    issues += versions_and_percentages_are_in_sources
    issues += no_copy_paste_of_sources
    issues += wikilinks_are_in_connections
    issues += area_mentioned
    issues += connections_section_explains_relations
    issues += source_level_mix
    issues += actuality_distinguishes_stable_vs_modern
    issues += section_depth
    issues += integrity_no_TODO
    issues += has_headings
    score = passed_checks / total_checks
    verdict = approved if no issues else needs_fix if <=5 else rejected
    return is_valid = (issues == []), issues

SafeWriter.write_concept(concept, synthesis):
    original = read_bytes(note).decode(utf-8)
    newline = detect_newline(original)
    span = find_exactly_one_start_and_end(original)   # typed error otherwise
    outside_before = sha256(text_without_inside(original))

    if outside_hash_from_scan != current_outside_hash: abort concurrent edit

    new_inside = render(synthesis, newline)
    new_text = replace_only_inside(original, span, new_inside)

    verify_outside(original, new_text, outside_before)   # in memory

    if dry_run: return diff

    backup = copy2(note)                    # preserves mtime
    tmp = write_temp(new_text)              # same filesystem
    os.replace(tmp, note)                   # atomic

    try:
        written = read_bytes(note).decode(utf-8)
        verify_outside(original, written, outside_before)   # hash + bytes
        verify_one_start_one_end(written)
        verify_inside_equals_synthesis(written)
        verify_frontmatter_unchanged(original, written)
        verify_required_headings_preserved(original, written)
        verify_outside_wikilinks_preserved(original, written)
    catch VerificationError:
        restore(backup); raise WriteFailedError
```

---

## 6. Annotated real code

The write is constrained to the block:

```python
# writer/writer.py
before = "".join(lines[: span.start_line + 1])   # includes start marker line
after = "".join(lines[span.end_line :])          # from the end marker line
inside = normalize_newlines(new_inside, newline) if new_inside else ""
return before + inside + after
```

Verification after the write:

```python
# writer/writer.py
written = self._read_text(path)

verify_outside_integrity(original_text, written, outside_hash_before, ...)
span = find_markers(written, ...)
if span is None or count_markers(written, ...) != (1, 1):
    raise MarkerCountError(...)
expected_inside = normalize_newlines(new_inside, "\n").strip("\n")
actual_inside = normalize_newlines(span.raw_inside, "\n").strip("\n")
if actual_inside != expected_inside:
    raise InsideMismatchError(...)
verify_frontmatter_preserved(original_text, written)
verify_headings_preserved(original_text, written)
verify_wikilinks_preserved(original_text, written, ...)
```

Restore on failure:

```python
except VerificationError as exc:
    self.restore(path, backup_path)
    tmp_path.unlink(missing_ok=True)
    raise WriteFailedError(path, reason=exc) from exc
```

---

## 7. Edge cases and failure modes

- **Note without the AI block**: typed `MissingMarkersError`; the concept fails, no automatic insertion.
- **Duplicate or reversed markers**: specific errors.
- **Concurrent edit between scan and write**: `ConcurrentEditError`.
- **CRLF notes**: newlines detected and normalized; hashes computed on the raw text.
- **BOM**: preserved in the file; the frontmatter comparison works on the block as-is.
- **Verification failure after write**: the backup is restored; the vault ends as it started.
- **Backup copy fails**: the write does not proceed (backup happens first).
- **Validation issues > 5**: `verdict = rejected`, state `failed`.
- **Validation score**: `passed = total_checks - len(issues)` can go negative before clamping; the score is clamped to [0,1].
- **Copy-paste heuristic**: depends on excerpts existing in `sources.json`; if absent, it cannot detect anything.

---

## 8. How to verify it yourself

```powershell
cd it-concept-map
py -m pytest test/test_validation.py -q

# Dry-run a write: shows the diff without touching the vault
py cli.py run --concept "<id>" --dry-run

# Backups live here
Get-ChildItem workdir/backups -Recurse | Select-Object -First 5
```

---

## 9. What this means for the product

**What it protects:** the vault. This is the layer where "the AI only improves its own block" stops being a promise and becomes verified behavior.

**What to watch when changing it:**
- Never relax the outside-integrity checks.
- Never auto-insert markers.
- Keep the restore path.
- Keep validation deterministic and add checks rather than removing them.

**Known limits:**
- Validation is heuristic (section presence, regexes), not semantic.
- The writer trusts that the synthesis was validated upstream.
- Concurrent-edit detection relies on mtime when no outside hash is available.
