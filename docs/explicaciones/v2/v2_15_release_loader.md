# v2_15 — Release loader: trust nothing until it hashes

> `ikm/api/release/loader.py`.

---

## 1. What it is for

The backend serves a release that was produced somewhere else (the pipeline on
the author's machine, then copied or deployed). Before answering a single
question, it must prove:

- the release directory exists and has a manifest,
- the manifest is valid JSON,
- the schema version is one it understands,
- the requested release id is the one on disk,
- **every file's sha256 matches the manifest**.

Only then is a `Release` object handed to the rest of the API. If any check
fails, the loader raises instead of serving possibly corrupted data.

Analogy: a customs officer checking the seal and the cargo list against the
container before letting it into the country.

---

## 2. When it runs

At first request (`get_release()` in `main.py`), once per process. The loaded
release is cached in a global.

```
IKM_RELEASE_DIR/
   manifest.json
   concepts/...      ──► cargar_release ──► Release (cached)
   chunks.json ...
```

---

## 3. How it is resolved

### 3.1 `Release`: a verified directory with a lazy cache

```python
class Release:
    def __init__(self, release_id, manifest, base_path):
        self.release_id = release_id
        self.manifest = manifest
        self.base_path = base_path
        self._cache = {}

    def load_json(self, relative_path):
        if relative_path in self._cache:
            return self._cache[relative_path]
        p = self.base_path / relative_path
        if not p.exists():
            raise ReleaseNotFoundError(...)
        data = json.loads(p.read_text(encoding="utf-8"))
        self._cache[relative_path] = data
        return data

    def invalidate_cache(self):
        self._cache.clear()
```

- `load_json` is the only read path: a missing file is a typed error, and repeated reads (chunks are read once per process anyway) hit the cache.
- `invalidate_cache` exists for the case where a new release is deployed under the same process; the API does not call it automatically.

### 3.2 `cargar_release`: the verification chain

```python
def cargar_release(release_id, release_path):
    if not release_path.exists(): raise ReleaseNotFoundError
    manifest_path = release_path / "manifest.json"
    if not manifest_path.exists(): raise ReleaseNotFoundError
    manifest = json.loads(...)          # ReleaseSchemaError on bad JSON

    schema_version = manifest.get("schema_version")
    if schema_version not in (1, "1", "2.0.0", 2):
        raise ReleaseSchemaError(...)

    if manifest.get("release_id") != release_id and release_id:
        raise ReleaseSchemaError(...)

    for f in manifest.get("files", []):
        if not f["path"] or not f["sha256"]: raise ReleaseSchemaError
        if not (release_path / f["path"]).exists(): raise ReleaseNotFoundError
        if sha256_file(full_path) != f["sha256"]:
            raise ReleaseHashMismatchError(...)

    return Release(release_id=manifest.get("release_id", release_id), ...)
```

Decisions:

- **schema compatibility is explicit**: several accepted spellings because
  the manifest currently uses the integer `1` while the contracts use
  `"2.0.0"`.
- **release id mismatch is an error**: the caller asked for a specific release
  and got another. If the caller passes an empty id, the manifest's id is
  accepted (useful when loading "whatever is there").
- **file hashes are verified eagerly**: the whole release is hashed at load.
  That is O(release size) at startup, but it turns "corrupted deployment" into
  a clear startup error instead of a mysterious failure mid-answer.

### 3.3 Compatibility and discovery

```python
def validar_compatibilidad(frontend_release_id, backend_release_id):
    if frontend_release_id == backend_release_id:
        return True
    return False
```

This is deliberately simplified: the design wants "backend supports current
and previous schema", but the implementation compares exact ids. The comment
states the intended behavior: when they differ, the backend reports its id and
the frontend offers a reload.

`listar_releases` lists subdirectories that contain a `manifest.json`, sorted.
The API uses the last one as "latest" (release ids start with a date, so
sorting by name approximates sorting by date).

---

## 4. Why this way and not another

**Why verify hashes at load instead of trusting the deployment?**
Because a release is data, not code: a half-copied directory looks perfectly
valid to `json.loads`. The hash check is the only way to know the files are the
ones the manifest describes. Fail-closed: better to be down than wrong.

**Why cache JSON in the Release object?** The chat may read chunks and graph
per request. Reading and parsing a few MB per request would be wasteful; the
release is immutable during a process, so caching is safe.

**Why accept several schema_version spellings?** Pragmatism while the release
format and the contracts evolve independently. The proper fix is a single
version domain (see `v2_12`).

**Why does an empty release_id skip the id check?** So the caller can say "load
whatever release is deployed" without knowing its id in advance.

---

## 5. Pseudocode

```text
load_release(requested_id, path):
    if path missing: fail "not found"
    manifest = read_json(path / "manifest.json")   # fail if invalid
    if manifest.schema_version not in supported: fail
    if requested_id and manifest.release_id != requested_id: fail
    for entry in manifest.files:
        file = path / entry.path
        if not file exists: fail "missing"
        if sha256(file) != entry.sha256: fail "hash mismatch"
    return Release(manifest.release_id, manifest, path)

release.load_json(rel):
    if rel in cache: return cache[rel]
    if not exists: fail
    data = parse_json(read(rel))
    cache[rel] = data
    return data
```

---

## 6. Annotated real code

The compatibility whitelist:

```python
# ikm/api/release/loader.py
schema_version = manifest.get("schema_version")
if schema_version not in (1, "1", "2.0.0", 2):
    raise ReleaseSchemaError(f"schema_version no soportado: {schema_version}")
```

The eager hash verification:

```python
actual_hash = sha256_file(full_path)
if actual_hash != expected_hash:
    raise ReleaseHashMismatchError(
        f"hash no coincide para {path}: esperado={expected_hash}, actual={actual_hash}"
    )
```

---

## 7. Edge cases and failure modes

- **Empty `release_id` argument**: the manifest id is accepted without comparison.
- **Large release**: hashing every file on first request adds latency; it happens once.
- **Manifest with no `files`**: passes (nothing to verify) even if the directory has extra files. Unlisted files are not checked.
- **Extra files on disk**: ignored.
- **File replaced after load**: the in-memory cache keeps serving the old content; only a restart or `invalidate_cache()` reloads.
- **Manifest id differs from the directory name**: accepted if the caller passed an empty id; `listar_releases` uses directory names.
- **`schema_version` future value**: rejected, even if the files would be readable. The handshake is conservative.
- **`validar_compatibilidad`**: exact-match only; it will report incompatible after any release change, which is safe but blunt.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_release.py -q

# Load a real release and inspect it
py -c "from pathlib import Path; from ikm.api.release.loader import cargar_release, listar_releases; d=Path('ikm/workdir/releases'); rid=listar_releases(d)[-1]; r=cargar_release(rid, d/rid); print(rid, r.manifest['counts'])"

# Corrupt a copy and confirm it refuses to load
```

---

## 9. What this means for the product

**What it protects:** the API never answers from a corrupted or mismatched release. A bad deployment fails loudly at startup instead of producing wrong answers.

**What to watch when changing it:**
- Keep hash verification; it is the only integrity check between the pipeline and the service.
- Unify the schema version domains when the format stabilizes.
- If releases get large, consider verifying lazily per file with a verified-set cache.

**Known limits:**
- Eager full hashing.
- Extra files are not verified.
- Compatibility check is exact equality, not "current + previous".
