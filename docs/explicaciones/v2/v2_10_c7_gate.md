# v2_10 — C7 Gate: the last line of defense before publishing

> `ikm/content/gate.py`.

---

## 1. What it is for

Everything before C7 produces a *candidate* release. C7 decides whether it may
exist at all. It runs the blocking checks and the non-blocking reports:

| Check | Blocks? | What it proves |
|---|---|---|
| approval | yes | every published element is `approved` |
| canary | yes | the test note `CANARY-NO-PUBLICAR` never leaks |
| references | yes | every cited uid exists |
| schemas | yes | uids have the right shape |
| counts | yes | the release is not empty |
| vault integrity | yes | the vault hash did not change |
| scan signals | yes | no unresolved secret/PII signals |
| diff | no | what changed vs the previous release (author reviews) |
| broken links | no | reported, not drawn |

Analogy: airport security. The gate does not fly the plane; it stops the
passenger who should not board. When in doubt, it stops the flight.

---

## 2. When it runs

```
C0 … C6 produce candidate artifacts
            │
            ▼
C7 gate ──► PASS: release can be packaged (C8/C9)
        └─► BLOCK: GateBlockedError, nothing is published
```

`GateBlockedError` extends `AbortStage`: the stage aborts, previous outputs are
kept for diagnosis, but nothing is published.

---

## 3. How it is resolved

### 3.1 The canary

```python
CANARY = "CANARY-NO-PUBLICAR"
```

A deliberately marked note (and its relations) is placed in the source
material. If it appears in the release, something is badly wrong with the
filters, and publishing must stop. This is a *negative test wired into
production*: a cheap, concrete proof that exclusion works.

```python
for c in conceptos:
    if CANARY.lower() in (title or "").lower():
        return False, f"canario detectado en concepto: {title}"
for r in relaciones:
    if CANARY in source_uid or CANARY in target_uid:
        return False, "relacion hacia canario detectada"
```

### 3.2 Reference integrity

```python
concept_uids = {c.uid for c in conceptos}
for r in relaciones:
    if r.source_uid not in concept_uids: return False, ...
    if r.target_uid not in concept_uids: return False, ...
for reg in registros:
    for cuid in reg.concept_uids:
        if cuid not in concept_uids: return False, ...
```

A relation to a non-existent concept would be a phantom edge; a Journey record
pointing to a missing concept would be a dead link in the UI. Both block.

### 3.3 Schema check (basic) and counts

The schema check validates the *shape* of the uids (`c_...`, `r_...`), not the
full Pydantic contract. The count check currently only verifies the release is
not empty. They are deliberately shallow: the real schema validation happens
when the artifacts are built and in the release tests.

### 3.4 Vault integrity

```python
if hash_antes and hash_despues and hash_antes != hash_despues:
    return False, "hash del vault cambio durante la corrida"
```

The same read-only proof as the pipeline, repeated at the gate as a final
checkpoint.

### 3.5 Unresolved scan signals

```python
if senales_sin_resolver > 0:
    raise GateBlockedError("gate_blocked:scan_signals", ...)
```

C0 produced signals (emails, keys, paths). Until a human reviews them, the gate
blocks. This is the link between "scanning" and "publishing": scanning alone
would be theater.

### 3.6 Reports (non-blocking)

```python
reporte["diff"] = {"ok": True, "detalle": "ver ikm release diff"}
reporte["links_rotos"] = {"ok": True, "detalle": f"{len(links_rotos)} links rotos"}
```

These are placeholders today: the diff is a separate CLI command the author
runs, and broken links are already reported by C3. They are listed in the
report so the shape is stable when they get computed.

---

## 4. Why this way and not another

**Why does the gate raise on the first failure instead of collecting all
errors?** Because publishing is all-or-nothing. The first blocking failure is
enough to stop; collecting more would only be useful for a report, and that
can be done by re-running the checks while fixing. The error names the exact
check and reason.

**Why is the canary inside the production gate instead of a unit test?**
Because it tests the real configuration, the real vault and the real filters.
A unit test with a fixture would pass while a misconfigured `include` pattern
leaks the real note.

**Why are some checks shallow?** The gate is a safety net, not the primary
validator. Deep schema validation happens in the stages that produce each
artifact; the gate checks that nothing obviously impossible slipped through.
The design intent is: block on principle, report on detail.

**Why is `diff` non-blocking?** Because the author must review it: a release
that changed is not necessarily wrong. Blocking on "changed" would forbid
intentional updates.

---

## 5. Pseudocode

```text
gate(concepts, relations, records, evidences, inventory, vault_before, vault_after, signals):
    report = {}

    run("aprobacion",  check every record with publication is approved)
    run("canario",     check no concept title/uid and no relation endpoint has CANARY)
    run("referencias", check relation endpoints and record concepts exist)
    run("esquemas",    check uid prefixes c_ / r_)
    run("conteos",     check concepts is not empty)
    run("integridad",  check vault_before == vault_after)

    if signals > 0: block("scan_signals")

    report["diff"] = "see ikm release diff"        # not computed here
    report["links_rotos"] = "see C3 report"         # not computed here
    report["resultado"] = "passed"
    return report

run(name, check):
    ok, detail = check()
    report[name] = {ok, detail}
    if not ok: raise GateBlockedError(name, detail)
```

---

## 6. Annotated real code

The table of blocking checks, which is the readable specification of the gate:

```python
# ikm/content/gate.py
checks = [
    ("aprobacion", _check_aprobacion, (registros,)),
    ("canario", _check_canario, (conceptos, relaciones)),
    ("referencias", _check_referencias, (conceptos, relaciones, registros, evidencias)),
    ("esquemas", _check_esquemas, (conceptos, relaciones)),
    ("conteos", _check_conteos, (conceptos, inventario)),
    ("integridad_vault", _check_integridad_vault, (hash_vault_antes, hash_vault_despues)),
]
for nombre, fn, args in checks:
    ok, detalle = fn(*args)
    reporte[nombre] = {"ok": ok, "detalle": detalle}
    if not ok:
        raise GateBlockedError(f"gate_blocked:{nombre}", ...)
```

The approval check only judges elements that *have* a publication field
(`JourneyRecord`); knowledge-base concepts have none and pass:

```python
pub = getattr(item, "publication", None) or ...
if pub is not None and pub not in ("approved", None):
    return False, f"elemento no approved: ..."
```

---

## 7. Edge cases and failure modes

- **Canary in a title with different case**: caught (title comparison is
  lowercased). Canary in a uid: caught case-sensitively (uids are uppercase by
  format).
- **Concept with no publication field**: passes the approval check by design.
- **Relation to a removed concept**: blocks.
- **Evidence references**: the `evidencias` parameter is accepted but not
  checked. Known gap.
- **Empty release**: blocked by the count check.
- **Vault hash missing** (empty strings): integrity check passes. It only
  blocks when both hashes are known and differ.
- **Signals from C0**: must be resolved (counted down) by a human before the
  gate passes.
- **Diff and broken links**: always "ok" today; they are reports, not checks.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_l1_content.py -k gate -q

# A real release build runs the gate; a PASS is printed in its report
py -m ikm.content.cli release build
```

To see it block, add a note titled `CANARY-NO-PUBLICAR` to a fixture vault (never
the real vault) and build: the gate must raise `gate_blocked:canario`.

---

## 9. What this means for the product

**What it protects:** the promise "nothing private or broken reaches the public
site". It is the single place where that promise is enforced for the content
plane.

**What to watch when changing it:**
- Never turn a blocking check into a warning to "make the build pass".
- Add a check when a new class of publishable artifact appears (e.g. evidence).
- Keep the canary test real: it must be exercised in the pilot.

**Known limits:**
- Evidence references are not validated.
- Diff and broken-link reports are placeholders.
- The schema check is shallow (prefix only).
- The secret scan at the gate relies on C0's signals being fed in.
