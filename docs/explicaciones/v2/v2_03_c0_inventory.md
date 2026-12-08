# v2_03 — C0 Inventory: know exactly what you have before touching it

> `ikm/content/inventory.py` (+ `ikm/content/publish_config.py`, which defines
> what gets scanned).

---

## 1. What it is for

Before you can decide what is safe to publish, you need a complete, hashed,
classified list of everything that exists. C0 is that list.

Analogy: a warehouse inventory. Before shipping anything you count every box,
label it, weigh it and note where it is. You do **not** open the boxes and
decide what to sell yet.

Concretely, C0:

- walks the vault and the raw Journey material,
- records each file's type, size-independent sha256 and path hash,
- classifies **everything as `private`**,
- scans text for secrets, emails, phones, absolute paths and private URLs,
  producing **signals, never decisions**,
- proves the vault did not change during the scan.

It does **not** parse notes, resolve links or decide publication. Those are C1
and C5/C7.

---

## 2. When it runs

First stage of every release build:

```
PublishConfig (publish.config.yml)
      │
      ▼
C0 inventory ──► inventory.json ──► C1 parse (per note) ──► ... ──► C7 gate
      │
      └─ vault hash before/after (read-only proof)
```

---

## 3. How it is resolved

### 3.1 Inputs: `PublishConfig`

```python
class PublishConfig(BaseModel):
    vault_root: str
    journey_raw_roots: List[str] = []
    include: List[str]            # default ["**/*.md"]
    exclude: List[str]            # default: indexes, .obsidian, .trash
    publishable_zones: List[str]  # default: bloque_ai, relacionados, que_abarca
    scan_patterns: List[str]      # secret regexes (private key, AWS, OpenAI, GitHub, Google)
```

Two design rules are encoded here:

- `ZONAS_SIEMPRE_EXCLUIDAS = ("navegacion", "pie", "mis_notas", "frontmatter", "titulo")`
  is a **hard-coded** decision, not a setting. Navigation is not knowledge.
- `SECCIONES_CONTRATO` maps the 10 canonical section names to their **real
  spelling variants** found in the vault ("ideas clave" ↔ "esqueleto",
  "como funciona" with and without accent). The vault is human-written; the
  parser must accept its actual dialect.

### 3.2 Walking files

```python
def _iter_archivos(raices, config):
    vistos = set()
    out = []
    for raiz in raices:
        base = Path(raiz)
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(base).as_posix()
            if any(Path(rel).match(pat) for pat in config.exclude):
                continue
            if config.include and not any(Path(rel).match(pat) for pat in config.include):
                continue
            clave = str(p.resolve())
            if clave in vistos:
                continue
            vistos.add(clave)
            out.append(p)
    return sorted(out, key=lambda p: str(p))
```

Decisions worth noticing:

- **exclude wins over include**: an index note (`00 - Índice...`) is excluded
  even if it matches `**/*.md`.
- **include acts as a whitelist**: with the default `["**/*.md"]`, images are
  not inventoried. That is intentional for the first release; widening
  `include` is how Journey evidence (images, videos) enters C0.
- **deduplication by resolved path**: if a Journey root overlaps the vault,
  the same file is not counted twice.
- **sorted output**: determinism. Filesystem order is not stable across
  machines.

### 3.3 Scanning text

```python
def _senales_de_texto(texto, config):
    out = []
    for patron in config.scan_patterns:
        for m in re.finditer(patron, texto):
            out.append(ScanSignal(kind="secret_pattern", excerpt=...))
    for m in EMAIL_RE.finditer(texto):  out.append(ScanSignal(kind="email", ...))
    for m in PHONE_RE.finditer(texto):  out.append(ScanSignal(kind="phone", ...))
    for m in ABS_PATH_RE.finditer(texto): out.append(ScanSignal(kind="absolute_path", ...))
    for m in WINDOWS_PATH_RE.finditer(texto): out.append(ScanSignal(kind="system_path", ...))
    for m in URL_RE.finditer(texto):
        if PRIVATE_URL_RE.search(url): out.append(ScanSignal(kind="private_url", ...))
    return out
```

Signals are **evidence for a human decision**, not automation. The gate (C7)
is what blocks; C0 only reports. That separation prevents false positives from
silently deleting legitimate content, and false negatives from being hidden
inside an automatic classification.

### 3.4 Building the inventory

```python
for p in archivos:
    crudo = p.read_bytes()                  # OSError -> AbortStage("unreadable_file")
    tipo = _tipo_de(p)                     # markdown | image | otro
    signals = _senales_de_texto(crudo.decode("utf-8", errors="replace"), config) if tipo == "markdown" else []
    items.append(InventoryItem(
        id_temporal=sha256_text(str(p))[:16],
        hash_de_ruta=sha256_text(...),
        tipo=tipo,
        sha256=sha256_bytes(crudo),
        clasificacion="private",           # always
        signals=signals,
    ))
```

Note `errors="replace"`: a non-UTF-8 note is scanned with replacement
characters instead of crashing. The file's real hash is computed from the raw
bytes, so the content integrity is unaffected by the scan's decoding.

### 3.5 The read-only proof and the summary

```python
hash_antes = hash_arbol_vault(config.vault_root)
...
hash_despues = hash_arbol_vault(config.vault_root)
if hash_despues != hash_antes:
    raise AbortStage("vault_modified", etapa="C0", ...)
```

Then a summary by type, classification and origin (first path component inside
the vault, `(raiz)` for top-level files, `(journey)` for material outside the
vault). The summary is the "report" the author reads before going further.

---

## 4. Why this way and not another

**Why is everything `private` by default?** Fail-closed. A classification bug
should default to *not publishing*. Nothing is public until an explicit
approval step says so.

**Why signals instead of auto-classification?** A regex that flags an email
cannot know whether it is the author's public address or a private one.
Automating the decision would either hide true positives or delete good
content. Signals + human gate is the honest split.

**Why hash the content here if C1 will parse it?** Because C0's hash is the
identity anchor: C1/C2 can compare against it, the gate can verify nothing
changed, and the release manifest can prove what was published.

**Why scan only markdown text?** Images and binaries need OCR/EXIF work, which
belongs to C5 (Journey evidence processing). C0's job is the inventory, not
media processing.

**Why does C0 abort on an unreadable file instead of skipping it?** Because an
incomplete inventory is worse than a failed one: you would not know what was
silently left out.

---

## 5. Pseudocode

```text
C0_inventory(config):
    if not config.vault_root: abort("invalid_config")

    roots = [vault_root] + journey_raw_roots
    before = hash_tree(vault_root)

    files = []
    for root in roots:
        for file in walk(root):
            if excluded(file): continue
            if include_list and not included(file): continue
            if already_seen(file): continue
            files.append(file)
    files.sort()

    items = []
    for file in files:
        raw = read(file)                        # abort if unreadable
        kind = markdown | image | other
        signals = []
        if kind == markdown:
            signals = scan_text(decode(raw, errors="replace"), config)
        items.append(Item(
            id = sha256(path)[:16],
            path_hash = sha256(relative_or_absolute_path),
            kind = kind,
            sha256 = sha256(raw),
            classification = "private",
            signals = signals,
        ))

    after = hash_tree(vault_root)
    if after != before: abort("vault_modified")

    return Inventory(
        items,
        summary = counts by kind / classification / origin,
        vault_hash = before,
    )
```

---

## 6. Annotated real code

The default whitelist, which explains why images do not appear in the first
release:

```python
# ikm/content/publish_config.py
include: List[str] = Field(default_factory=lambda: ["**/*.md"])
```

The hard-coded non-publishable zones:

```python
# ikm/content/publish_config.py
ZONAS_SIEMPRE_EXCLUIDAS = ("navegacion", "pie", "mis_notas", "frontmatter", "titulo")
```

The classification line, which is the whole safety philosophy in one line:

```python
# ikm/content/inventory.py
clasificacion="private",
```

---

## 7. Edge cases and failure modes

- **Vault root empty**: aborts with `invalid_config`.
- **Unreadable file** (permissions, locked by another process): aborts with
  `unreadable_file`, including the path and the OS reason.
- **Non-UTF-8 markdown**: scanned with `errors="replace"`; no crash.
- **Journey root does not exist**: silently skipped (`if not base.exists(): continue`).
  Reasonable for optional material, but it means an empty Journey is not an
  error.
- **Same file reachable from two roots**: counted once (resolved path).
- **Vault modified during the scan** (Obsidian sync, antivirus): aborts with
  `vault_modified`. Rerun.
- **Regex false positives** (a phone-like number in a code example): they are
  signals, so a human resolves them. The tradeoff is accepted.

---

## 8. How to verify it yourself

```powershell
# C0/C1 tests
py -m pytest ikm/tests/test_l1_content.py -q

# Run just the inventory stage through the CLI
py -m ikm.content.cli inventory

# Inspect the result
Get-Content ikm/workdir/inventory.json -Raw | ConvertFrom-Json | Select-Object -ExpandProperty summary
```

Expected: `por_clasificacion` is `{"private": N}` for every item, and
`con_senales` counts notes with at least one signal.

---

## 9. What this means for the product

**What it protects:** privacy by default and completeness. If it is not in the
inventory, it cannot leak; if it is, it is tracked.

**What to watch when changing it:**
- Never let C0 decide publication. Classification stays `private`.
- Adding a file type means adding both the type detection and the scanning
  strategy (text vs OCR vs manual review).
- The include list is the real gate for what enters the pipeline. Widening it
  to images pulls Journey evidence processing into scope.

**Known limits:**
- No OCR, EXIF stripping or media hashing yet; those live in C5.
- The secret patterns are a starting set, not a complete scanner. The gate
  (C7) does the blocking checks; C0 is a first pass.
