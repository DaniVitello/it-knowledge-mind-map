"""Pipeline CLI (interface for people and agents).

  check     what is missing before it can run (spends no quota)
  plan      what a run would do, per phase (executes nothing)
  run       completes what is pending; if interrupted, repeating it resumes where it stopped
  retry     only what failed
  approve   accepts a note edited by hand
  add       creates the note of a missing concept, ready to be completed
  status, list, validate, report, reset, dry-run, pilot

Exit code of run/retry: 0 all good, 1 there were failures, 2 paused (it can be
resumed), 3 there are notes edited by hand waiting for approval.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import pipeline.runner as RN
import state
from llm import llm_groq


def _load_cfg(args):
    import yaml
    with open(getattr(args, "config", None) or "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if getattr(args, "workdir", None):
        cfg["workdir"] = args.workdir
    if getattr(args, "vault", None):
        cfg["vault_path"] = args.vault
    cfg["_config_path"] = getattr(args, "config", None) or "config.yaml"
    return cfg


def _load_concepts(cfg):
    import registry
    try:
        return registry.load_concepts(cfg["vault_path"], cfg)
    except Exception as e:
        raise RuntimeError(f"No se pudo cargar el vault '{cfg.get('vault_path')}': {e}") from e


def _area_key(name):
    """'UX / UI' and 'UX & UI' are the same area: the note and the folder spell it differently."""
    return re.sub(r"[\W_]+", "", name.casefold())


def _select(args, concepts):
    wanted = getattr(args, "concept_flag", None) or getattr(args, "concept", None)
    if getattr(args, "area", None):
        areas = sorted({c.area for c in concepts})
        concepts = [c for c in concepts if _area_key(c.area) == _area_key(args.area)]
        if not concepts:
            raise RuntimeError(f"Area sin conceptos: {args.area}. Areas: {', '.join(areas)}")
    if wanted:
        low = wanted.casefold()
        exact = [c for c in concepts if low in (c.id.casefold(), c.title.casefold())]
        concepts = exact or [c for c in concepts if low in c.id.casefold() or low in c.title.casefold()]
        if not concepts:
            raise RuntimeError(f"Concepto no encontrado: {wanted}")
    return concepts


def _make_llm(cfg):
    llm_groq.load_keys(cfg["_config_path"], reload=True)
    return llm_groq.groq_llm


def _llm_problem(cfg):
    if not llm_groq.load_keys(cfg["_config_path"], reload=True):
        return "no hay claves de Groq: groq.api_keys en la config o la variable GROQ_API_KEYS"
    return None


def preflight(cfg):
    """(errors, warnings). An error prevents running; a warning only affects some notes."""
    errors, warnings = [], []
    vault = Path(str(cfg.get("vault_path") or ""))
    if not cfg.get("vault_path") or not vault.is_dir():
        errors.append(f"no existe el vault: {vault}")
    else:
        import registry
        try:
            concepts, ignored = registry.scan_vault(vault, cfg)
        except Exception as exc:  # noqa: BLE001 - cualquier problema del vault se informa, no se lanza
            concepts, ignored = [], []
            errors.append(f"no se pudo leer el vault: {exc}")
        else:
            if not concepts:
                errors.append(f"el vault no tiene conceptos: {vault}")
        if ignored:
            warnings.append(f"{len(ignored)} notas que el pipeline no ve (sin bloque ai:start/ai:end valido o sin "
                            "encabezado): " + ", ".join(p.name for p in ignored[:5]))
    backend = cfg.get("backend") or {}
    if backend.get("provider") == "notebooklm":
        if importlib.util.find_spec("notebooklm") is None:
            errors.append("falta notebooklm-py: py -m pip install -e .[nlm]")
        nlm = backend.get("notebooklm") or {}
        files = nlm.get("auth_files") or ([nlm["auth_file"]] if nlm.get("auth_file") else [])
        missing = [str(f) for f in files if not Path(os.path.expanduser(str(f))).is_file()]
        if files and len(missing) == len(files):
            errors.append("no existe ninguna credencial de NotebookLM: " + ", ".join(missing))
        elif missing:
            warnings.append("credenciales de NotebookLM que no existen: " + ", ".join(missing))
    problem = _llm_problem(cfg)
    if problem:
        errors.append(problem)
    return errors, warnings


def cmd_check(args):
    errors, warnings = preflight(_load_cfg(args))
    for w in warnings:
        print(f"AVISO  {w}")
    for e in errors:
        print(f"ERROR  {e}")
    if not errors:
        print("Listo para correr.")
    return 1 if errors else 0


def cmd_plan(args):
    cfg = _load_cfg(args)
    runner = RN.Runner(cfg=cfg)
    plans = [(c, *runner.plan(c)) for c in _select(args, _load_concepts(cfg))]
    print(" | ".join(f"{k}: {v}" for k, v in sorted(Counter(
        phase or situation for _, situation, phase in plans if situation != "stale").items())) or "nada pendiente")
    stale = [c.id for c, situation, _ in plans if situation == "stale"]
    if stale:
        print(f"vencidos: {len(stale)} (se rehacen solo con run --stale)")
    for c, situation, phase in plans:
        if situation != "completed":
            print(f"  {c.id}: {situation} -> {phase or 'espera aprobacion'}")
    return 0


def _run(cfg, concepts, args, **options):
    errors, warnings = preflight(cfg)
    if errors:
        print("No se puede correr:\n" + "\n".join(f"  - {e}" for e in errors))
        return 1
    for w in warnings:
        print(f"AVISO  {w}")

    def progress(rep):
        if rep.status != "blocked":
            print(f"  {rep.concept_id}: {rep.status}" + (f" - {rep.error}" if rep.error else ""), flush=True)

    runner = RN.Runner(cfg=cfg, llm=_make_llm(cfg))
    batch = asyncio.run(runner.run_batch(concepts, on_result=progress, dry_run=args.dry_run, **options))
    print(f"Total: {batch.total} | completed: {batch.completed} | failed: {batch.failed} | "
          f"needs_review: {batch.needs_review} | blocked: {batch.blocked} | skipped: {batch.skipped}")
    if batch.paused_reason:
        print(f"En pausa: {batch.paused_reason}\nCuando se resuelva, volver a ejecutar el mismo comando: retoma donde quedo.")
        return 2
    return 1 if batch.failed else 3 if batch.needs_review else 0


def cmd_run(args):
    cfg = _load_cfg(args)
    concepts = _select(args, _load_concepts(cfg)) if Path(str(cfg.get("vault_path"))).is_dir() else []
    refresh = "all" if getattr(args, "redo", False) else "stale" if getattr(args, "stale", False) else None
    if not args.force and not args.force_phase:
        # The limit counts actual work, not notes that are already complete.
        runner = RN.Runner(cfg=cfg)
        done = {"all": (), "stale": ("completed",), None: ("completed", "stale")}[refresh]
        concepts = [c for c in concepts if runner.plan(c)[0] not in done]
    return _run(cfg, concepts[:args.limit], args, force=args.force, force_phase=args.force_phase, refresh=refresh)


def cmd_retry(args):
    cfg = _load_cfg(args)
    failed = []
    for c in _select(args, _load_concepts(cfg)):
        st = state.load_state(c.id, workdir=cfg.get("workdir", "workdir"))
        if st is not None and st.status == state.ConceptStatus.FAILED:
            failed.append(c)
    if not failed:
        print("No hay conceptos fallidos.")
        return 0
    return _run(cfg, failed[:args.limit], args)


def cmd_approve(args):
    cfg = _load_cfg(args)
    concepts = _select(args, _load_concepts(cfg))
    if len(concepts) != 1:
        print("Indicar un solo concepto: " + ", ".join(c.id for c in concepts))
        return 1
    runner = RN.Runner(cfg=cfg)
    if not runner._current(concepts[0]):
        print(f"{concepts[0].id} tiene el bloque vacio: no hay nada que aprobar.")
        return 1
    runner.approve(concepts[0])
    print(f"Aprobado: {concepts[0].id}")
    return 0


def cmd_add(args):
    """Creates the note of a new concept. Never overwrites an existing one."""
    from utility.generate_it_vault import safe_filename, yaml_quote
    concepts = _load_concepts(_load_cfg(args))
    title = " ".join(args.title.split())
    repeated = [c.id for c in concepts if title.casefold() in [n.casefold() for n in (c.title, *c.aliases)]]
    if repeated:
        print(f"Ya existe: {repeated[0]}")
        return 1
    same_area = [c for c in concepts if _area_key(c.area) == _area_key(args.area)]
    if not safe_filename(title) or not same_area:
        print("Titulo vacio." if same_area else
              f"Area desconocida: {args.area}. Areas: {', '.join(sorted({c.area for c in concepts}))}")
        return 1
    folder, area = Path(same_area[0].note_path).parent, same_area[0].area
    numbers = [int(m.group(1)) for m in (re.match(r"(\d+)", f.name) for f in folder.glob("*.md")) if m]
    number = max(numbers, default=0) + 1
    ideas = "\n".join(f"- {i.strip()}" for i in (args.idea or [title]))
    tag = next((t for t in same_area[0].tags if "/" in t), None)
    path = folder / f"{number:02d} - {safe_filename(title)}.md"
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(f"---\ntitle: {yaml_quote(title)}\narea: {yaml_quote(area)}\nnumero: {number}\naliases: [{yaml_quote(title)}]\n"
                 f"tags: [concepto{', ' + tag.lstrip('#') if tag else ''}]\n---\n# {title}\n\n## Qué abarca\n{ideas}\n\n"
                 "## Mis notas\n- \n\n<!-- ai:start -->\n<!-- ai:end -->\n")
    print(f"Creada: {path}\nCompletarla: py cli.py run --concept \"{title}\"")
    return 0


def cmd_dry_run(args):
    args.dry_run = True
    return cmd_run(args)


def cmd_validate(args):
    import validation as V
    cfg = _load_cfg(args)
    invalid = 0
    for c in _select(args, _load_concepts(cfg))[:args.limit]:
        base = Path(cfg.get("workdir", "workdir")) / "concepts" / c.id
        if not (base / "synthesis.json").exists():
            print(f"{c.id}: sin sintesis")
            continue
        synth = json.loads((base / "synthesis.json").read_text(encoding="utf-8"))
        src = base / "sources.json"
        ok, issues, warnings = V.validate(c, synth, json.loads(src.read_text(encoding="utf-8")) if src.exists() else {})
        invalid += not ok
        print(f"{c.id}: valid={ok} issues={len(issues)} warnings={len(warnings)}")
        for it in issues:
            print(f"   issue: {it}")
    return 1 if invalid else 0


def cmd_pilot(args):
    """Short run with concepts from different areas, to try out the configuration."""
    cfg = _load_cfg(args)
    concepts = select_pilot_concepts(_select(args, _load_concepts(cfg)), n=args.limit or 8)
    return _run(cfg, concepts, args, force=args.force)


def cmd_status(args):
    cfg = _load_cfg(args)
    workdir = cfg.get("workdir", "workdir")
    concept = getattr(args, "concept", None)
    # If no concept, show live status from estado.json
    if not concept:
        concepts = _load_concepts(cfg)
        from collections import Counter, defaultdict
        by_area = defaultdict(Counter)
        for c in concepts:
            st_path = Path(workdir) / "concepts" / c.id / "estado.json"
            st = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else {}
            status = st.get("status", "pending")
            by_area[c.area][status] += 1
        total = Counter()
        for area in sorted(by_area):
            counts = by_area[area]
            parts = [f"{k}:{v}" for k, v in sorted(counts.items())]
            print(f"{area}: {', '.join(parts)}")
            for k, v in counts.items():
                total[k] += v
        print()
        print(f"TOTAL: {dict(sorted(total.items()))}")
        print(f"Completados: {total.get('completed', 0)} de {len(concepts)}")
        return 0
    st = state.load_state(concept, workdir=workdir)
    if st is None:
        print(f"Sin estado para: {concept}")
        return 1
    print(f"concept_id: {st.concept_id}")
    print(f"status: {st.status.value}")
    print(f"checkpoint: {st.checkpoint}")
    print(f"retries: {st.retries}")
    if st.error:
        print(f"last_error: {st.error}")
    if st.phase_data:
        print(f"phase_data: {json.dumps(st.phase_data, ensure_ascii=False)}")
    return 0


def cmd_list(args):
    cfg = _load_cfg(args)
    concepts = _load_concepts(cfg)
    workdir = cfg.get("workdir", "workdir")
    status_filter = args.status
    for c in concepts:
        st = state.load_state(c.id, workdir=workdir)
        st_status = st.status.value if st else "pending"
        if status_filter and st_status != status_filter:
            continue
        print(f"{c.id} | {c.title} | {c.area} | {st_status}")
    return 0


def cmd_reset(args):
    cfg = _load_cfg(args)
    workdir = cfg.get("workdir", "workdir")
    artifact_dir = Path(workdir) / "concepts" / args.concept
    state_file = artifact_dir / "estado.json"
    if state_file.exists():
        state_file.unlink()
        print(f"Estado reiniciado: {args.concept}")
    else:
        print(f"Sin estado para: {args.concept}")
    return 0

def cmd_report(args):
    cfg = _load_cfg(args)
    workdir = cfg.get("workdir", "workdir")
    rp = Path(workdir) / "run.jsonl"
    if not rp.exists():
        print("Sin run.jsonl")
        return 1
    lines = rp.read_text(encoding="utf-8").strip().splitlines()
    for ln in lines[-20:]:
        print(ln)
    return 0


def select_pilot_concepts(concepts, n=8):
    """Layer L: selects n varied concepts (diverse by area)."""
    by_area = {}
    for c in concepts:
        by_area.setdefault(c.area, []).append(c)
    selected = []
    # round-robin across areas
    areas = sorted(by_area.keys())
    while len(selected) < n and areas:
        progressed = False
        for a in areas:
            if by_area[a] and len(selected) < n:
                selected.append(by_area[a].pop(0))
                progressed = True
        if not progressed:
            break
    return selected


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kpipe", description="Pipeline de enriquecimiento de conceptos IT")
    parser.add_argument("--config", default="config.yaml", help="Ruta al config.yaml")
    parser.add_argument("--workdir", default=None, help="Override workdir")
    parser.add_argument("--vault", default=None, help="Override vault_path")
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name, func, help_text, select=True, limit=True):
        p = sub.add_parser(name, help=help_text, description=help_text)
        if select:
            p.add_argument("concept", nargs="?", default=None, help="id o titulo (opcional)")
            p.add_argument("--concept", dest="concept_flag", default=None, help="Igual que el argumento")
            p.add_argument("--area", default=None, help="Filtrar por area")
        if select and limit:
            p.add_argument("--limit", type=int, default=None, help="Limitar cantidad")
        p.set_defaults(func=func, dry_run=False, force=False, force_phase=None)
        return p

    command("check", cmd_check, "Revisar que falta para poder correr", select=False)
    command("plan", cmd_plan, "Mostrar que haria run, sin ejecutar", limit=False)
    p = command("run", cmd_run, "Completar lo pendiente (retoma donde quedo)")
    p.add_argument("--force", action="store_true", help="Rehacer desde la investigacion, aunque este editado a mano")
    p.add_argument("--force-phase", choices=RN.PHASES, help="Rehacer desde una fase, salvo lo editado a mano")
    p.add_argument("--stale", action="store_true", help="Incluir lo completado que ya vencio")
    p.add_argument("--redo", action="store_true", help="Rehacer lo completado, salvo lo editado a mano")
    p.add_argument("--dry-run", action="store_true", help="No escribir en el vault; deja preview.diff")
    p = command("retry", cmd_retry, "Reintentar lo fallido desde la fase que fallo")
    p.add_argument("--failed-only", action="store_true", help="(siempre activo; se mantiene por compatibilidad)")
    p.add_argument("--dry-run", action="store_true", help="No escribir en el vault")
    command("approve", cmd_approve, "Aceptar una nota editada a mano", limit=False)
    p = command("add", cmd_add, "Crear la nota de un concepto que falta", select=False)
    p.add_argument("title", help="Titulo del concepto")
    p.add_argument("--area", required=True, help="Area existente del vault")
    p.add_argument("--idea", action="append", help="Que abarca (repetible)")
    p = sub.add_parser("status", help="Ver estado (sin concepto = resumen global)")
    p.add_argument("concept", nargs="?", default=None, help="concept_id (opcional)")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("list", help="Listar conceptos por estado")
    p.add_argument("--status", default=None, help="Filtrar por estado (pending, completed, failed, ...)")
    p.set_defaults(func=cmd_list)
    p = sub.add_parser("reset", help="Reiniciar estado de un concepto")
    p.add_argument("concept", help="concept_id")
    p.set_defaults(func=cmd_reset)
    command("dry-run", cmd_dry_run, "Simular sin escribir en el vault")
    command("validate", cmd_validate, "Validar las sintesis guardadas")
    command("report", cmd_report, "Mostrar run.jsonl reciente", select=False)
    p = command("pilot", cmd_pilot, "Piloto con conceptos de areas distintas")
    p.add_argument("--force", action="store_true", help="Forzar re-ejecucion")
    p.add_argument("--dry-run", action="store_true", help="No escribir en el vault")

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (RuntimeError, FileNotFoundError) as exc:
        print(f"ERROR  {exc}")
        return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
