# v2_01 — Contracts (L0): the single source of truth

> `ikm/contracts/`. Everything else in the system depends on this layer.
> Read this first if you want to understand why the rest of the code looks the
> way it does.

---

## 1. What it is for

Think of a contracts layer as the **electrical standard of a building**: before
anyone installs a lamp or a microwave, you agree on the shape of the plug and
the voltage. If every floor invented its own socket, nothing would work
together.

In IT Knowledge Map, the "plugs" are data shapes: what a `Concept` is, what a
`Relation` is, how identifiers look, how hashes are computed, how files are
written. `ikm/contracts/` defines them **once**, and every other layer imports
them. No later layer is allowed to redefine an identifier or a hash.

One definition produces **three artifacts**:

```
Pydantic models (Python)
   ├─► JSON Schema  (validates the release in the gate / CI)
   ├─► TypeScript types (used by the web frontend)
   └─► the Python models themselves (used by the pipeline and the API)
```

That is the core promise: the frontend and the backend can never disagree about
what a `Relation` is, because both are generated from the same source.

---

## 2. When it runs

- **At runtime:** every layer imports these modules. They are pure definitions
  and small helpers: no network, no vault access, no domain logic.
- **At generation time:** `generate.regenerar(...)` is run by a developer (or
  CI) whenever a contract changes, producing `generated/schemas/*.json` and
  `generated/ts/*.ts`. These outputs are committed to the repository so the
  frontend can consume them without running Python.

---

## 3. How it is resolved

### 3.1 `__init__.py` — the constants everything agrees on

```python
SCHEMA_VERSION = "2.0.0"
ENTITY_PREFIXES = {
    "concept": "c_", "area": "a_", "relation": "r_", "journey": "j_",
    "evidence": "e_", "source": "s_", "tour": "t_",
}
SCHEMA_GENERATION_VERSION = 1
```

A uid's prefix tells you the entity type at a glance (`c_...` is a concept,
`r_...` is a relation). `SCHEMA_VERSION` is embedded in the contracts so a
release produced by an old pipeline can be detected and refused by a newer
backend instead of being silently misread.

### 3.2 `ids.py` — identity that does not depend on the title

```python
def nuevo_uid(tipo: str) -> str:
    prefijo = ENTITY_PREFIXES.get(tipo)
    if prefijo is None:
        raise ValueError(f"tipo de entidad desconocido: {tipo!r}")
    raw = secrets.token_bytes(8)
    cuerpo = base64.b32encode(raw).decode("ascii").rstrip("=")[:10]
    return prefijo + cuerpo

def uid_relacion(source_uid: str, target_uid: str) -> str:
    clave = f"{source_uid}|{target_uid}".encode("utf-8")
    return "r_" + hashlib.sha256(clave).hexdigest()
```

Two very different rules, on purpose:

- **Entities get a random uid**, assigned once and then stored forever in an
  external registry (C2). It is *opaque*: it carries no title, no path, no
  meaning. Renaming a note does not change its identity.
- **Relations get a derived uid**: `sha256(source|target)`. A relation has no
  independent existence; it *is* the pair of endpoints. Deriving it makes
  duplicates impossible: the same pair always produces the same uid.

The separator `|` matters. Without it, `abc` + `def` and `ab` + `cdef` would
collide. And because the pair is ordered, `(A,B)` and `(B,A)` are different
relations: the graph is **directed**.

`slugify` is explicitly cosmetic: it is for URLs only, never for identity.

### 3.3 `release.py` — the public content

Every model inherits from a strict base:

```python
class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
```

`extra="forbid"` means an unexpected field is an error, not silently ignored.
That is deliberate: a typo like `content_hsah` should fail loudly at validation
time, not produce a release with a missing hash.

Key entities and the decisions baked into them:

| Model | Decision | Why |
|---|---|---|
| `Area` | `uid` matches `^a_[0-9A-Z]{10}$` | prefix + format are enforced by schema, not convention |
| `Concept` | `sections` is a typed `ConceptSections`, not `Dict[str, str]` | the 10 v1 sections are a contract; a dict would accept typos |
| `Concept` | `verification_marks` keeps `sin verificar` / `⚠️ verificar` | these are integrity signals from the source, never stripped |
| `Relation` | `uid` must equal `sha256(source|target)` by construction | `determinar_uid()` exposes the rule, tests pin it |
| `Relation` | `cross_area` is a field but is **computed**, never declared | C3 calculates it; a human cannot lie about it |
| `JourneyRecord` | `publication` defaults to `approved` in the model, but the pipeline only publishes explicit `approved` | the gate is the real filter; the default is a schema convenience |
| `Evidence` | `review` is `manually_reviewed` | no evidence is published without human review |
| `ExplorationState` | lives in the client, versioned with `release_id` | exploration history needs no account and no server |

The `Period.basis` enum (`documented` vs `confirmed_from_metadata`) is a small
but important honesty mechanism: a date taken from file metadata is not the
same as a date the author documented, and the UI can say which one it is.

### 3.4 `service.py` — the database contracts

These are the tables the chat service will need: `User`, `Session`,
`UsageWindow`, `GlobalUsage`, `Conversation`, `Message`, `AbuseEvent`,
`IpWindow`. They are contracts, not SQL: no queries, no migrations.

Three security invariants are fixed here, *before* any code can violate them:

- `User.google_sub` is the identity. The spec is explicit: find or create a
  user by Google's `sub`, never by email (emails can change).
- `Session.id_hash`: the database stores a **hash** of the session cookie, never
  the cookie itself. A database leak does not hand out live sessions.
- `IpWindow.ip_hash`: IPs are stored hashed, never in clear text.
- `Message.expires_at`: messages have a retention date (30 days by default).

### 3.5 `config.py` — every tunable in one place

```python
class Config(_Base):
    feature_flags: FeatureFlags = Field(default_factory=FeatureFlags)
    limites: LimitsConfig = Field(default_factory=LimitsConfig)
    plan_modelo: PlanModelo = Field(default_factory=PlanModelo)
    schema_version: str = "2.0.0"

    def hash_config(self) -> str:
        ...
```

`LimitsConfig` holds every quota (message length, tokens per day, concurrency,
retention...). `PlanModelo` holds the model choice and temperature.
`hash_config()` serializes the config canonically (sorted keys) and hashes it;
that hash is part of the cache key of every pipeline stage. Consequence: change
a limit or a flag, and cached stages are invalidated automatically, because
their output could depend on it.

### 3.6 `errors.py` — a taxonomy, not ad-hoc exceptions

Five outcomes are defined once:

| Class | Meaning | Effect |
|---|---|---|
| `AbortStage` | a content stage failed | stop that stage, keep previous outputs |
| `Warning` | a signal worth recording | does not stop anything |
| `RateLimited` | a quota was hit | maps to HTTP 429 + `reason` + `retry_after` |
| `DegradeResponse` | the model is unavailable | answer with retrieval only |
| `FailClosed` | an essential service is down | HTTP 503; the static site keeps working |

The point is that every layer reacts to failure the same way. "Degrade before
inventing" is not a slogan; it is an exception class with defined behavior.

### 3.7 `utils.py` — the four primitives everyone shares

```python
def escritura_atomica(path: PathLike, data: bytes) -> None:
    destino = Path(path)
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(destino.parent), prefix=destino.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, destino)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
```

- **`escritura_atomica`**: write to a temp file, fsync, then `os.replace`.
  `os.replace` is atomic on the same filesystem: a reader either sees the old
  file or the new one, never half a file. This is why an interrupted pipeline
  cannot corrupt a release.
- **`escribir_json_atomico`**: deterministic JSON (`sort_keys=True`, no
  timestamps), so the same data always produces the same bytes and therefore
  the same hash.
- **`clave_cache`**: `sha256(entrada) : version_etapa : hash_config`. If any of
  the three changes, the stage re-runs.
- **`hash_arbol_vault`**: walks the vault in sorted order, hashing each relative
  path and each file's sha256. This is the "vault fingerprint" used to prove the
  vault was not modified during a run.

### 3.8 `validate.py` and `generate.py`

`validar_contra_esquema` turns a Pydantic `ValidationError` into an
`AbortStage("schema_invalid")`: no layer decides on its own to ignore invalid
data.

`generate.py` is the most interesting file in the layer. It takes the Pydantic
models and emits:

1. **JSON Schemas** with `$defs` rewritten to `definitions` (a compatibility
   detail: some validators only understand `definitions`).
2. **TypeScript types**, converting JSON Schema nodes to TS:
   - `anyOf` with `null` becomes `(T) | null`
   - arrays become `Array<T>`
   - objects with properties become `{ field: T; ... }`
   - enums become string literal unions
3. **A manifest** with a hash of all generated schemas.

The TS writer also adds the imports each generated file needs:

```python
conocidos = [n for n in _RELEASE + _SERVICE if n != nombre and (_es_enum(n, mod) or _es_modelo(n, mod))]
refs = sorted({n for n in conocidos if re.search(r"\b" + re.escape(n) + r"\b", cuerpo)})
imports = "".join(f"import type {{ {n} }} from './{n}';\n" for n in refs)
```

That `re.search` is a pragmatic solution to a real bug (DR-L10-04): generated
files referenced types they never imported, so they did not compile as modules.

---

## 4. Why this way and not another

**Why Pydantic and not plain dataclasses or JSON Schema handwritten?**
Pydantic gives runtime validation, JSON Schema generation and TS-friendly
introspection from one definition. Handwritten JSON Schema drifts from the
Python code; with generation, drift is impossible.

**Why `extra="forbid"`?** Because silent extra fields hide bugs. The cost is
that adding a field requires updating the schema version and regenerating; that
cost is intentional discipline.

**Why opaque uids instead of slugs?** v1 used the path slug as identity: rename
a note and every link breaks. v2 separates identity from presentation. The slug
still exists, but only for pretty URLs.

**Why is relation uid derived and entity uid random?** A relation has no
attributes of its own beyond its endpoints; deriving its uid guarantees
uniqueness. An entity does have an independent existence, so its uid must be
assignable once and stable forever, even if the title changes.

**Why are database contracts defined if there is no database yet?** Because
security decisions (hash the cookie, hash the IP, identify by `sub`) are cheap
to write down and expensive to retrofit. Defining them before the code exists
prevents the code from ever storing a raw cookie "just for now".

**Why a config hash in the cache key?** Because a stage's output can depend on
configuration. If you change a limit and the cache does not notice, you get a
deterministic but *wrong* release.

---

## 5. Pseudocode

```text
generate():
    import release + service models
    for each model:
        schema = pydantic_json_schema(model)
        rewrite "$defs" -> "definitions"
        write schemas/<Model>.json
    manifest = { schema_version, generation_version, hash(all schemas) }
    write schemas/_manifest.json

    for each enum:
        write ts/<Enum>.ts as a string union
    for each model:
        read schemas/<Model>.json
        body = to_typescript(schema)
        imports = types referenced in body
        write ts/<Model>.ts = imports + body
    write ts/index.ts re-exporting everything

uid_relacion(a, b):
    return "r_" + sha256(a + "|" + b)

atomic_write(path, bytes):
    tmp = create_temp_file(next to path)
    write bytes to tmp; flush; fsync
    os.replace(tmp, path)          # atomic
    on error: delete tmp; re-raise

vault_hash(root):
    h = sha256()
    for file in sorted(all files under root):
        h.update(relative_path + "\0" + sha256(file))
    return h

cache_key(input, stage_version, config_hash):
    return sha256(canonical(input)) + ":" + stage_version + ":" + config_hash
```

---

## 6. Annotated real code

The strict base model, and what it buys:

```python
# ikm/contracts/release.py
class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
```

`str_strip_whitespace=False` is less obvious: by default Pydantic trims strings.
For content that is quoted verbatim from the vault, trimming would silently
change the text and therefore its hash. Keeping whitespace preserves fidelity.

The relation uid rule, exposed as a method so it can be tested and reused:

```python
# ikm/contracts/release.py
def determinar_uid(self) -> str:
    return uid_relacion(self.source_uid, self.target_uid)
```

The cache key, which is the entire idempotency mechanism:

```python
# ikm/contracts/utils.py
def clave_cache(entrada: Any, version_etapa: Union[int, str], hash_config: str) -> str:
    if isinstance(entrada, (dict, list)):
        crudo = json.dumps(entrada, ensure_ascii=False, sort_keys=True)
    else:
        crudo = entrada if isinstance(entrada, str) else str(entrada)
    return f"{sha256_text(crudo)}:{version_etapa}:{hash_config}"
```

Note `sort_keys=True`: two dictionaries with the same content but different
insertion order must produce the same key, or the cache would miss randomly.

---

## 7. Edge cases and failure modes

- **Unknown entity type**: `nuevo_uid("widget")` raises `ValueError` instead of
  producing a prefixless uid.
- **Duplicate uid**: the schema enforces the *format*, not uniqueness. A
  duplicate `c_...` would pass Pydantic but break the graph; C2 is responsible
  for detecting it (and aborts on duplicates).
- **Schema evolution**: a release from schema `2.0.0` is not automatically
  readable by a future `3.0.0` backend. `schema_version` is the handshake.
- **Config change**: `hash_config()` changes → every cached stage re-runs. This
  is correct but can be expensive; that cost is the price of correctness.
- **TS generation false positives**: the import detector matches type names as
  whole words inside the generated body. A field named exactly like a type
  (e.g. a field called `User`) could produce an unnecessary import. Harmless
  (TS erases unused type imports), but worth knowing.
- **Atomic write on a different filesystem**: `os.replace` is only atomic
  within the same filesystem. The temp file is created in the destination
  directory precisely to guarantee that.

---

## 8. How to verify it yourself

```powershell
# Contracts test suite (round-trips, ids, config, schemas)
py -m pytest ikm/tests/test_l0_contracts.py -q

# Regenerate schemas + TS and compare with what is committed
py -c "from ikm.contracts import generate; print(generate.regenerar('ikm/contracts/generated'))"

# Inspect a generated schema
Get-Content ikm/contracts/generated/schemas/Relation.json -Raw | ConvertFrom-Json

# Inspect a generated TS type
Get-Content ikm/contracts/generated/ts/Relation.ts
```

If regeneration produces a different `hash` than the committed manifest, the
contracts and the generated artifacts are out of sync.

---

## 9. What this means for the product

**What it protects:** consistency. Every bug fixed here is fixed once for the
pipeline, the API and the frontend. The identity rules are what make renames
safe and the graph stable.

**What to watch when changing it:**
- Changing a uid format is a breaking change for every release ever produced.
- Adding a field to a release model requires regenerating TS and bumping
  `SCHEMA_VERSION` if old releases must still validate.
- `extra="forbid"` means backward compatibility is not free: old releases with
  removed fields will fail validation.

**Known limits:**
- The service contracts are defined but the database layer that would use them
  is not implemented yet (sessions are in memory today).
- Uniqueness of entity uids is not enforced by the schema; it is enforced by
  the stages that create them.
