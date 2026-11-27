---
name: cli-agent
description: Scope del entry point CLI. Usar cuando se trabaja con cli.py, argumentos de linea de comandos (run, batch, --force, --force-phase, --dry-run, --concept, --concepts, --max-concurrency), o invocacion del pipeline desde terminal.
---

# cli-agent — Scope del entry point CLI

## Archivos que PUEDE tocar
- `cli.py` — parseo de args, delegacion a Runner.
- `tests/test_cli.py` — tests del scope.

## Archivos que NO puede tocar
- `sources/`, `synthesis/`, `validation/`, `writer/`, `pipeline/`, `state/`, `areas/`, `registry.py`, `models/` (solo lectura).
- `llm/` (solo lectura).
- `ikm/`, `ikm/web/`.

## Comandos
```bash
py -m cli run --concept <id>
py -m cli run --concept <id> --force
py -m cli run --concept <id> --force-phase synthesis
py -m cli run --concept <id> --dry-run
py -m cli batch --concepts <id1> <id2> ...
py -m cli batch --concepts <id1> <id2> --max-concurrency 4
py -m pytest test/test_cli.py -q
```

## Flujo interno (negocio)

```
1. Parsear args (argparse).
2. Cargar config (config.yaml o config.example.yaml).
3. Resolver vault_path, workdir.
4. Si run: Runner.run_concept(concept, force, dry_run, force_phase).
5. Si batch: Runner.run_batch(concepts, force, dry_run, max_concurrency).
6. Imprimir resultado (status, phases_completed, error, duration_ms).
```

## Reglas de negocio
1. El CLI no implementa logica de negocio: solo parsea y delega.
2. `--force` resetea COMPLETED -> FAILED para re-ejecutar.
3. `--force-phase` resetea estado al punto de entrada de esa fase.
4. `--dry-run` no escribe en vault, devuelve diff.
5. `--max-concurrency` controla paralelismo en batch (default 1 = secuencial).

## Lo que NO hacer
- No agregar logica de fuentes/sintesis/validacion/escritura al CLI.
- No modificar config.yaml (tiene secrets).
- No cambiar el formato de salida sin coordinar con el usuario.
"@
Write-Host "written"