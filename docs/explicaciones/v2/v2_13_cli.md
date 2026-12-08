# v2_13 — The content CLI: one explicit command instead of a background process

> `ikm/content/cli.py`.

---

## 1. What it is for

A single entry point to run the content plane by hand or from scripts:

```
ikm inventory     C0
ikm parse         C1
ikm identity      C2
ikm graph         C3
ikm package       C9 (manifest only)
ikm release build C0..C9 + release directory
ikm release diff|publish|resume   (placeholders)
```

The guiding principle from the design: **synchronization is an explicit
command, not a continuous process**. Nothing runs in the background watching
the vault. You decide when to build.

---

## 2. When it runs

Manually, or from a script:

```powershell
py -m ikm.content.cli release build
```

The individual stage commands are debugging tools: they let you re-run one
stage and inspect its workdir output (`inventory.json`, `parsed/`,
`identity-registry.yml`, `graph.json`). The real product path is
`release build`.

---

## 3. How it is resolved

### 3.1 Wiring

```python
def _configurar():
    pc = PublishConfig.cargar()
    cfg = Config()
    runner = ContentRunner(WORKDIR, cfg, pc.vault_root)
    return cfg, pc, runner
```

Every command builds the same trio: config, publish config, runner. The
runner gives the vault hash check, the cache and the run log for free.

### 3.2 A stage command, step by step

`cmd_inventory` is the template:

```python
def cmd_inventory(args):
    cfg, pc, runner = _configurar()

    def ejecutar():
        return C0_inventario(pc)

    def validar(x):
        return Inventory.model_validate(x.model_dump() if hasattr(x, "model_dump") else x)

    etapa = ejecutar_etapa("C0", {"vault": pc.vault_root, "config": cfg.hash_config()},
                           cfg, WORKDIR, ejecutar, validar, runner.cache)
    runner.guardar_salida("inventory", etapa.salida)
    runner.registrar(etapa)
    print(f"inventory: {s.total} elementos ...")
    return 0
```

Pattern: execute → validate → save → register → print a human summary.

`cmd_identity` and `cmd_graph` are more verbose because they re-run the
previous stages inline (parse before identity, parse+identity before graph).
That duplication is deliberate for debugging (each command is usable standalone)
but it means the individual commands are not the efficient path; `release build`
is.

### 3.3 Release subcommands

```python
def cmd_release(args):
    sub = args.release_cmd
    if sub == "build":
        return cmd_release_build(args)
    if sub == "diff":
        print("release diff: comparar contra release anterior (pendiente)")
        return 0
    if sub == "publish":
        print("release publish: subir sitio estatico + evidencias + mover puntero (pendiente)")
        return 0
    if sub == "resume":
        print("release resume: reanudar desde etapa fallida (pendiente)")
        return 0
```

Only `build` is implemented. `diff`, `publish` and `resume` print a message and
return success. Do not mistake them for working commands.

### 3.4 Error handling

```python
try:
    ...
except AbortStage as e:
    print(f"ABORT[{e.causa}] etapa={e.etapa} detalle={e.detalle}", file=sys.stderr)
    return 2
```

Any pipeline abort becomes a readable message and exit code 2, which scripts
can check.

---

## 4. Why this way and not another

**Why a CLI and not a daemon?** The vault is edited by a human in Obsidian.
Rebuilding continuously would waste work and could publish half-edited notes.
An explicit command is predictable and cheap.

**Why subcommands per stage?** Because debugging a pipeline stage in isolation
is much easier than debugging the whole chain, and each stage writes its own
workdir artifact.

**Why hardcoded `WORKDIR`?** It is a convenience for this machine:
`C:/Users/DGVit/Proyectos/IT Career/ikm/workdir`. It makes the commands
zero-argument, at the cost of portability. A `--workdir` flag or an env var
would be the portable version.

**Why does `release build` not reuse the CLI stage commands?** Because
`release_build()` chains the stages in memory and writes the release payloads;
the stage commands were written for inspection, not for assembly. They share
the primitives (`ejecutar_etapa`) but not the flow.

---

## 5. Pseudocode

```text
main(argv):
    cmd = parse_subcommand(argv)
    try:
        switch cmd:
            inventory -> C0 -> save -> log
            parse     -> C1 -> save parsed/*.json -> log
            identity  -> C1 -> C2 -> save registry -> log
            graph     -> C1 -> C2 -> C3 -> save graph.json -> log
            package   -> manifest from existing graph + registry
            release build   -> release_build()
            release diff    -> print "pending"
            release publish -> print "pending"
            release resume  -> print "pending"
    except AbortStage as e:
        print error; return 2
    return 0
```

---

## 6. Annotated real code

The parser definition, which is the actual command surface:

```python
# ikm/content/cli.py
sub.add_parser("inventory", help="C0: inventario y clasificacion")
sub.add_parser("parse", help="C1: parseo de la Knowledge Base")
sub.add_parser("identity", help="C2: identidad estable (uid + renombres)")
sub.add_parser("graph", help="C3: grafo (resolucion de links)")
sub.add_parser("package", help="C9: empaquetado (manifest + release_id)")
rel_parser = sub.add_parser("release", help="Release: build|diff|publish|resume")
```

The abort-to-exit-code mapping:

```python
except AbortStage as e:
    print(f"ABORT[{e.causa}] etapa={e.etapa} detalle={e.detalle}", file=sys.stderr)
    return 2
```

The last lines of the file as they are today:

```python
if __name__ == "__main__":
    raise SystemExit(main())
```

(A stray `PYEOF` heredoc marker used to sit after this block; it was removed
in the hardening pass — see §7.)

---

## 7. Edge cases and failure modes

- **Stray `PYEOF` (fixed in the hardening pass)**: the last line of `cli.py`
  used to be a bare `PYEOF` (a heredoc marker that leaked when the file was
  written), so importing the module raised `NameError` and **every** CLI
  command failed. The marker was deleted from both `cli.py` and
  `ikm/config.example.yaml`; the module now imports cleanly. Check with:
  `py -c "import ikm.content.cli"`.
- **Hardcoded workdir**: on another machine the path does not exist; the runner
  creates it, but it would be created at a Windows path that may not make sense.
- **Placeholder commands return 0**: a script calling `release publish` would
  think it succeeded. Treat them as not implemented.
- **`package` without a prior graph**: it packages whatever `graph.json` exists
  (or an empty file list) and prints a manifest. It is a debugging command, not
  a safe release path.
- **Missing vault**: `PublishConfig` aborts with `invalid_config` when the
  configured vault does not exist? Actually `vault_root` defaults to the real
  path; a missing vault surfaces as an empty inventory / hash of empty tree.

---

## 8. How to verify it yourself

```powershell
# Does the module import at all?
py -c "import ikm.content.cli"

# Help
py -m ikm.content.cli --help
py -m ikm.content.cli release --help

# A real build
py -m ikm.content.cli release build
```

If the import check ever raises `NameError: PYEOF` again, a stray heredoc
marker leaked into the file: remove that line (that is a code change: ask
before doing it) and re-run. (Fixed in the hardening pass; CI now smoke-tests
the import.)

---

## 9. What this means for the product

**What it protects:** reproducibility. Anyone can rebuild the release with one
command, and every stage can be inspected independently.

**What to watch when changing it:**
- Keep `release build` as the single source of releases; do not let the debug
  commands drift into a second, inconsistent pipeline.
- Replace the hardcoded workdir with a flag when the project moves machines.
- Implement `diff`/`publish`/`resume` before advertising them.

**Known limits:**
- Three of the four release subcommands are placeholders.
- Stage commands duplicate work (they re-run their prerequisites).
