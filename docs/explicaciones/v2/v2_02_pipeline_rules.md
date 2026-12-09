# v2_02 — Common pipeline rules (L1.0): the constitution of the content plane

> `ikm/content/pipeline.py` + `ikm/content/runner.py` + the `RunLog` schemas in
> `ikm/content/schemas.py`.

---

## 1. What it is for

Every content stage (C0 inventory, C1 parse, ... C9 package) does something
different, but they all obey the same six rules. This layer fixes those rules
once, so no stage author has to reinvent them (and no stage can quietly break
them).

The rules, as stated at the top of `pipeline.py`:

1. **Vault read-only** — hash the vault tree before and after; if it changed,
   abort.
2. **Idempotency** — cache key = `hash(input) + stage_version + config_hash`;
   if nothing changed, skip the stage.
3. **Execution** — the stage output is validated against its schema.
4. **Verified read-only** — compare the vault hash.
5. **Determinism** — stable ordering, fixed seeds, no timestamps in content.
6. **Atomic save + run log** — write atomically and record the run in
   `run.json`.

Plus one promise about failure: **a failing stage keeps the outputs of the
previous stages**.

---

## 2. When it runs

It wraps every stage execution. The flow of a release build is:

```
ReleaseBuild (release_build.py)
   └─ ContentRunner (workdir, config, vault_root)
        └─ ejecutar_etapa(C0, ...) ─► Etapa ─► RunRecord ─► run.json
        └─ ejecutar_etapa(C1, ...)
        ...
```

`ConceptRunner` adds retries and resume on top of the same primitives.

---

## 3. How it is resolved

### 3.1 `Etapa` — the result of one stage

An `Etapa` carries the validated output, the input hash, the duration, whether
it was a cache hit, and any warnings/errors. `a_registro()` converts it into a
`RunRecord` for `run.json`:

```python
def a_registro(self) -> RunRecord:
    return RunRecord(
        etapa=self.nombre,
        version=ETAPA_VERSION.get(self.nombre, 1),
        hash_entrada=self.hash_entrada,
        hash_salida=sha256_text(str(self.salida)),
        duracion_s=round(self.duracion_s, 3),
        cache_hit=self.cache_hit,
        warnings=self.warnings,
        errores=self.errores,
    )
```

`ETAPA_VERSION` (`{"C0": 1, ..., "C9": 1}`) is the "stage implementation
version". Bump it when you change what a stage produces, so cached outputs from
the old implementation are not reused.

### 3.2 `ejecutar_etapa` — the wrapper every stage goes through

```python
def ejecutar_etapa(nombre, entrada, config, workdir, ejecutar, validador, cache=None):
    vault_root = getattr(config, "_vault_root", None)
    hash_vault_antes = hash_arbol_vault(vault_root) if vault_root else None

    cfg_hash = config.hash_config()
    clave = clave_cache(entrada, ETAPA_VERSION.get(nombre, 1), cfg_hash)
    if cache is not None and clave in cache:
        return Etapa(nombre, cache[clave], clave, 0.0, cache_hit=True)

    t0 = time.perf_counter()
    salida = ejecutar()
    salida = validador(salida)          # schema validation
    duracion = time.perf_counter() - t0

    if vault_root is not None:
        if hash_arbol_vault(vault_root) != hash_vault_antes:
            raise AbortStage("vault_modified", etapa=nombre, ...)

    if cache is not None:
        cache[clave] = salida
    return Etapa(nombre, salida, clave, duracion)
```

The order matters:

1. **Hash the vault before** running.
2. **Check the cache**; a hit returns immediately (no vault hashing after,
   because nothing ran).
3. **Run and validate** the stage.
4. **Hash the vault after**; a difference aborts *even if the stage output
   looked fine*. This is the read-only guarantee: a bug that writes to the
   vault is caught before its output can be used.

### 3.3 `ContentRunner` — workdir, cache and run log

```python
class ContentRunner:
    def __init__(self, workdir, config, vault_root):
        self.workdir = Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.config = config
        self.config._vault_root = vault_root     # used by ejecutar_etapa
        self.cache = {}
        self.runlog = RunLog()
        self._cargar_runlog()

    def guardar_salida(self, nombre, salida) -> Path:
        ...
        ruta = self.workdir / f"{nombre}.json"
        escribir_json_atomico(ruta, datos)
        return ruta
```

- `run.json` is loaded at startup if it exists: a previous run's log is
  preserved and appended to.
- `guardar_salida` serializes Pydantic models (single or list) and writes them
  atomically and deterministically.
- `etapas_completadas()` returns the stages recorded without errors; that is
  what resume uses.

### 3.4 `ConceptRunner` — retries and resume

```python
MAX_REINTENTOS = 3
BACKOFF_SECONDS = [2, 4, 8]
```

`ejecutar_etapa_con_reintento` retries an `AbortStage` up to 3 times with
exponential backoff. `reanudar()` compares the completed stages in `run.json`
against `["C0"..."C9"]` and returns the missing ones.

Retrying is safe **because** stages are idempotent and deterministic: running a
stage twice must produce the same output, otherwise retries would be a
correctness hazard.

---

## 4. Why this way and not another

**Why hash the whole vault instead of trusting the code?** Because trust does
not scale. A single `open(path, "w")` anywhere in a stage would silently modify
the user's notes. The hash check turns that class of bug into a loud abort.
It is expensive (it reads every file), but correctness beats speed here.

**Why a cache key instead of timestamps?** Timestamps are non-deterministic and
break reproducibility. A content hash answers the real question: "did the input
actually change?"

**Why keep the cache in memory?** The persistent record is `run.json`; the
in-memory cache deduplicates stages within a single process run. Across
processes, resume uses the run log. This is a deliberate simplification: a
persistent cache would add invalidation complexity for little gain at this
scale.

**Why does a failing stage keep previous outputs?** Because stages are
independent and ordered. If C5 fails, C0–C4 outputs are valid and expensive;
throwing them away would force a full rerun for no reason.

**Why validate the output of every stage?** Because the next stage assumes the
schema. A malformed C1 output would surface as a confusing crash in C3; the
validator makes it a clear `schema_invalid` at the source.

---

## 5. Pseudocode

```text
run_stage(name, input, execute, validate):
    vault_before = hash_tree(vault_root) if vault_root else None
    key = sha256(canonical(input)) + ":" + stage_version(name) + ":" + config_hash

    if cache has key:
        return Result(cached_output, cache_hit=True)

    t0 = now()
    output = validate(execute())
    duration = now() - t0

    if vault_root and hash_tree(vault_root) != vault_before:
        abort("vault_modified", stage=name)

    cache[key] = output
    return Result(output, duration)

run_with_retry(stage):
    for attempt in 1..3:
        try: return run_stage(stage)
        catch AbortStage:
            if last attempt: raise
            sleep(backoff[attempt])

resume():
    done = run_log.completed_stages()
    return [s for s in C0..C9 if s not in done]
```

---

## 6. Annotated real code

The vault check is the heart of the read-only guarantee:

```python
# ikm/content/pipeline.py
if vault_root is not None:
    if hash_arbol_vault(vault_root) != hash_vault_antes:
        raise AbortStage("vault_modified", etapa=nombre,
                         detalle={"hash_antes": hash_vault_antes})
```

Note that it aborts even when `hash_vault_despues` is not stored in the error:
the detail records the *before* hash so a reproduction can compare.

The deterministic save:

```python
# ikm/content/pipeline.py
def guardar_salida(self, nombre: str, salida: Any) -> Path:
    if hasattr(salida, "model_dump"):
        datos = salida.model_dump()
    elif isinstance(salida, list):
        datos = [x.model_dump() if hasattr(x, "model_dump") else x for x in salida]
    else:
        datos = salida
    ruta = self.workdir / f"{nombre}.json"
    escribir_json_atomico(ruta, datos)
    return ruta
```

The retry loop:

```python
# ikm/content/runner.py
for intento in range(1, MAX_REINTENTOS + 1):
    try:
        return ejecutar_etapa(...)
    except AbortStage as e:
        last_error = e
        if intento < MAX_REINTENTOS:
            time.sleep(BACKOFF_SECONDS[intento - 1])
        else:
            raise
```

Only `AbortStage` is retried. A programming error (`ValueError`, `KeyError`)
is not retried, because repeating it would only waste time.

---

## 7. Edge cases and failure modes

- **Vault changed by an external program during a run** (e.g. Obsidian sync):
  the stage aborts with `vault_modified`, even though the pipeline did nothing
  wrong. This is a false positive by design: the safe response is to rerun.
- **Cache collision**: impossible in practice (`sha256` of canonical input),
  but note the key includes the stage version and config hash, so stale
  entries from an old implementation are not reused.
- **`run.json` corrupted**: `_cargar_runlog` catches the exception and starts a
  fresh `RunLog` instead of crashing. Resume then re-runs stages; because they
  are idempotent, that is safe.
- **Retry of a non-idempotent stage**: would be a bug. Stages must be
  idempotent; the retry mechanism assumes it.
- **`config._vault_root` is an ad-hoc attribute** attached at runtime. It works,
  but it is not part of the Pydantic schema (`Config` forbids extras, yet this
  is set on the instance via `setattr` after validation). If `Config` ever
  becomes strict about attribute assignment, this breaks.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_pipeline.py -q

# Inspect the run log of the last release build
Get-Content ikm/workdir/run.json -Raw | ConvertFrom-Json | Select-Object -ExpandProperty etapas

# Prove determinism: build twice and compare release hashes
py -m ikm.content.cli release build
py -m ikm.content.cli release build
# the release_id/hashes must be identical
```

---

## 9. What this means for the product

**What it protects:** your vault (never modified), reproducibility (same input →
same release), and your time (a failed stage does not throw away the work of
the previous ones).

**What to watch when changing it:**
- Never add a stage that writes outside `workdir/`. The vault hash check will
  catch it, but the abort is not a substitute for correct code.
- Bump `ETAPA_VERSION` when a stage's output changes.
- Keep stages deterministic: no `datetime.now()` in content, no random order,
  no reliance on filesystem iteration order.

**Known limits:**
- The vault hash is computed twice per stage; for a large vault this is the
  dominant cost. A future optimization could hash once per build and compare
  at the end, but per-stage granularity gives better error messages.
- The cache is in-memory only; cross-process idempotency relies on `run.json`
  and on the stages themselves being cheap to re-run.
