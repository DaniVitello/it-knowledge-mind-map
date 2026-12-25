# -*- coding: utf-8 -*-
"""CLI of the content plane: ikm <cmd>.

Commands: inventory (C0), parse (C1), identity (C2), graph (C3),
package (C9), release (build|enrich|diff|health|publish), links
(suggest|list|approve|reject), knowledge (status|plan|add|reject|run).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ikm.contracts.config import Config
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import write_json_atomic, sha256_text

from .identity import assign_uids
from .inventory import build_inventory
from .parse import parse_vault
from .pipeline import ContentRunner, run_stage
from .enrich import CURATED_DIR, enrich
from .gaps import load_missing, decide_missing, plan_jobs
from .link_suggestions import load, save, review, suggest
from .orchestrate import complete, v1_runner
from .release_build import WORKDIR, release_build
from .release_ops import PUBLISHED_DIR, differences, write_release, read_release, publish, health
from .publish_config import PublishConfig
from .schemas import IdentifiedConcept, Inventory, ParsedConcept
from .vocabulary import Vocabulary, name_key, read_yaml

CURATED_LINKS = CURATED_DIR / "links.yml"


def _configure() -> tuple[Config, PublishConfig, ContentRunner]:
    pc = PublishConfig.load()
    cfg = Config()
    runner = ContentRunner(WORKDIR, cfg, pc.vault_root)
    return cfg, pc, runner


def cmd_inventory(args: argparse.Namespace) -> int:
    cfg, pc, runner = _configure()

    def run():
        return build_inventory(pc)

    def validate(x):
        return Inventory.model_validate(x.model_dump() if hasattr(x, "model_dump") else x)

    stage = run_stage("C0", {"vault": pc.vault_root, "config": cfg.config_hash()},
                           cfg, WORKDIR, run, validate, runner.cache)
    runner.save_output("inventory", stage.output)
    runner.record(stage)
    s = stage.output.summary
    print(f"inventory: {s.total} elementos | por_tipo={s.por_tipo} | con_senales={s.con_senales}")
    for k, v in s.por_origen.items():
        print(f"  {k}: {v}")
    return 0


def cmd_parse(args: argparse.Namespace) -> int:
    from .inventory import _iter_files

    cfg, pc, runner = _configure()
    paths = _iter_files([pc.vault_root], pc)
    notes = [(r, sha256_text(r.as_posix())[:16]) for r in paths]

    def run():
        return parse_vault(notes, pc)

    def validate(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]

    stage = run_stage("C1", {"notas": len(notes), "config": cfg.config_hash()},
                           cfg, WORKDIR, run, validate, runner.cache)
    out = WORKDIR / "parsed"
    out.mkdir(parents=True, exist_ok=True)
    for c in stage.output:
        write_json_atomic(out / f"{c.note_id}.json", c.model_dump())
    runner.record(stage)
    total_wl = sum(len(c.wikilinks) for c in stage.output)
    total_marks = sum(len(c.marks) for c in stage.output)
    with_sections = sum(1 for c in stage.output if not c.sections_missing)
    print(f"parse: {len(stage.output)} notas | wikilinks={total_wl} | marcas={total_marks} | "
          f"con_secciones={with_sections} | sin_secciones={len(stage.output)-with_sections}")
    return 0


def cmd_identity(args: argparse.Namespace) -> int:
    from .inventory import _iter_files

    cfg, pc, runner = _configure()
    paths = _iter_files([pc.vault_root], pc)
    notes = [(r, sha256_text(r.as_posix())[:16]) for r in paths]

    def run_parse():
        return parse_vault(notes, pc)

    def validate_parse(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]

    parse_stage = run_stage("C1", {"notas": len(notes), "config": cfg.config_hash()},
                                 cfg, WORKDIR, run_parse, validate_parse, runner.cache)
    parsed = parse_stage.output
    out = WORKDIR / "parsed"
    out.mkdir(parents=True, exist_ok=True)
    for c in parsed:
        write_json_atomic(out / f"{c.note_id}.json", c.model_dump())
    runner.record(parse_stage)

    registry_path = WORKDIR / "identity-registry.yml"

    def run():
        return assign_uids(parsed, registry_path)

    def validate(x):
        out = []
        for c in x:
            if isinstance(c, IdentifiedConcept):
                out.append(c)
            elif hasattr(c, "model_dump"):
                out.append(IdentifiedConcept.model_validate(c.model_dump()))
            else:
                out.append(IdentifiedConcept.model_validate(c))
        return out

    stage = run_stage("C2", {"notas": len(parsed), "config": cfg.config_hash()},
                           cfg, WORKDIR, run, validate, None)
    runner.save_output("identity", stage.output)
    runner.record(stage)
    total = len(stage.output)
    uids = [c.uid for c in stage.output]
    print(f"identity: {total} conceptos | uids_unicos={len(set(uids))} | registry={registry_path}")
    return 0


def cmd_graph(args: argparse.Namespace) -> int:
    from .inventory import _iter_files
    from .graph import resolve_links

    cfg, pc, runner = _configure()
    paths = _iter_files([pc.vault_root], pc)
    notes = [(r, sha256_text(r.as_posix())[:16]) for r in paths]

    def run_parse():
        return parse_vault(notes, pc)

    def validate_parse(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]

    parse_stage = run_stage("C1", {"notas": len(notes), "config": cfg.config_hash()},
                                 cfg, WORKDIR, run_parse, validate_parse, runner.cache)
    parsed = parse_stage.output
    runner.record(parse_stage)

    registry_path = WORKDIR / "identity-registry.yml"
    import yaml
    reg_data = yaml.safe_load(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"entries": []}
    uid_to_path = {e["uid"]: e["ruta"] for e in reg_data.get("entries", [])}

    def run_identity():
        return assign_uids(parsed, registry_path)

    def validate_identity(x):
        out = []
        for c in x:
            if isinstance(c, IdentifiedConcept):
                out.append(c)
            elif hasattr(c, "model_dump"):
                out.append(IdentifiedConcept.model_validate(c.model_dump()))
            else:
                out.append(IdentifiedConcept.model_validate(c))
        return out

    identity_stage = run_stage("C2", {"notas": len(parsed), "config": cfg.config_hash()},
                              cfg, WORKDIR, run_identity, validate_identity, None)
    concepts = identity_stage.output
    runner.record(identity_stage)

    def run():
        rels, broken = resolve_links(parsed, concepts, uid_to_path)
        return rels, broken

    def validate(x):
        return x

    stage = run_stage("C3", {"notas": len(parsed), "config": cfg.config_hash()},
                           cfg, WORKDIR, run, validate, None)
    rels, broken = stage.output
    runner.save_output("graph", {
        "relations": [r.model_dump() if hasattr(r, "model_dump") else r for r in rels],
        "broken_links": broken,
    })
    runner.record(stage)
    print(f"graph: {len(rels)} relaciones | {len(broken)} links rotos | {len(set(r.source_uid for r in rels))} nodos con salida")
    return 0


def cmd_package(args: argparse.Namespace) -> int:
    from .package import package_release, save_manifest
    import yaml

    cfg, pc, runner = _configure()
    registry_path = WORKDIR / "identity-registry.yml"
    reg_data = yaml.safe_load(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"entries": []}

    # Read the graph if it exists
    graph_path = WORKDIR / "graph.json"
    graph_data = {}
    if graph_path.exists():
        graph_data = json.loads(graph_path.read_text(encoding="utf-8"))

    rels = graph_data.get("relations", []) if isinstance(graph_data, dict) else []
    files = [{"path": "graph.json", "sha256": __import__("hashlib").sha256(graph_path.read_bytes()).hexdigest()}] if graph_path.exists() else []

    manifest = package_release(
        workdir=WORKDIR,
        concepts=len(reg_data.get("entries", [])),
        areas=10,
        relations=len(rels),
        journey_records=0,
        evidence_items=0,
        chunks=0,
        files=files,
    )
    dest = save_manifest(WORKDIR, manifest)
    print(f"package: release_id={manifest['release_id']} | manifest={dest}")
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    sub = args.release_cmd
    if sub == "build":
        return cmd_release_build(args)
    if sub == "enrich":
        manifest, payloads = read_release(Path(args.source))
        new_items, report = enrich(payloads)
        new = write_release(new_items, WORKDIR, manifest.get("vault_hash", ""))
        write_json_atomic(WORKDIR / "enrich-report.json", report)
        _print_health(report["antes"], report["ahora"])
        print(f"release enriquecido: {new['release_id']} | informe={WORKDIR / 'enrich-report.json'}")
        return 0
    if sub == "health":
        s = health(read_release(Path(args.source))[1])
        _print_health(s, s)
        return 0
    if sub == "diff":
        d = differences(read_release(PUBLISHED_DIR)[1], read_release(_release_dir(args.id))[1])
        _print_health(d["salud_antes"], d["salud_ahora"])
        for key, value in d.items():
            if isinstance(value, list) and value:
                sample = ", ".join(value[:5]) + (" …" if len(value) > 5 else "")
                print(f"  {key}: {len(value)} ({sample})")
        return 1 if d["regresiones"] else 0
    if sub == "publish":
        manifest = publish(_release_dir(args.id), PUBLISHED_DIR, allow_regression=args.allow_regression)
        print(f"publicado en {PUBLISHED_DIR}: {manifest['release_id']} (falta commit y deploy)")
        return 0
    return 1


def _release_dir(release_id) -> Path:
    if not release_id:
        latest = WORKDIR / "releases" / "latest.json"
        if not latest.exists():
            raise AbortStage("no_release", stage="release", detail={"motivo": "correr `release build` o `release enrich`"})
        release_id = json.loads(latest.read_text(encoding="utf-8"))["release_id"]
    return WORKDIR / "releases" / release_id


def _print_health(before: dict, now: dict) -> None:
    for k in ("conceptos", "relaciones", "tipadas", "explicadas", "entre_areas", "aislados", "componentes"):
        print(f"  {k}: {before[k]}" + (f" -> {now[k]}" if now[k] != before[k] else ""))


def cmd_links(args: argparse.Namespace) -> int:
    links = load(CURATED_LINKS)
    if args.links_cmd == "suggest":
        new_items = suggest(read_release(PUBLISHED_DIR)[1], links, args.limit)
        save(CURATED_LINKS, links + new_items)
        print(f"{len(new_items)} sugerencias nuevas en {CURATED_LINKS}")
    elif args.links_cmd == "list":
        for e in links:
            if e["status"] == args.status:
                print(f"{e.get('score', '')}\t{e['source']}\t{e['target']}\t{e.get('text', '')}")
    else:
        approve = args.links_cmd == "approve"
        e = review(CURATED_LINKS, args.source, args.target, "approved" if approve else "rejected",
                    args.type if approve else "untyped", args.text if approve else "")
        print(f"{e['status']}: {e['source']} -> {e['target']}")
    return 0


def cmd_knowledge(args: argparse.Namespace) -> int:
    """What the map is missing, and how to complete it."""
    payloads, report = enrich(read_release(PUBLISHED_DIR)[1], CURATED_DIR)
    k, sub = payloads["knowledge.json"], args.knowledge_cmd
    areas = {a["uid"]: a["name"] for a in payloads["areas.json"]}
    if getattr(args, "area", None) and args.area not in areas:
        print(f"area desconocida: {args.area}. Opciones: {', '.join(areas)}", file=sys.stderr)
        return 1

    if sub == "status":
        for a in k["by_area"]:
            print(f"  {areas[a['uid']]}: {a['concepts']} notas | con fuentes {a['with_sources']} | completas {a['complete']}")
        decided = {name_key(e["title"]) for e in load_missing(CURATED_DIR)}
        named = [n for n in report["conceptos_faltantes"] if name_key(n) not in decided]
        if named:
            print("Las notas mencionan conceptos que no existen (knowledge add | reject):")
            for n in named:
                print(f"  {n}")
        return 0

    if sub in ("add", "reject"):
        if sub == "add":
            voc = Vocabulary(payloads["release.json"]["concepts"], read_yaml(CURATED_DIR / "aliases.yml"))
            if any(voc.search(args.title, "")):
                print(f"ya existe: {args.title}", file=sys.stderr)
                return 1
        decide_missing(CURATED_DIR, args.title, "approved" if sub == "add" else "rejected",
                         getattr(args, "area", ""), getattr(args, "idea", None))
        print(f"{'en el plan' if sub == 'add' else 'rechazado'}: {args.title}")
        return 0

    all_items = plan_jobs(payloads, args.area)
    jobs = all_items[:args.limit]
    for t in jobs:
        print(f"  {'crear    ' if t['action'] == 'create' else 'completar'} {t['title']} ({t['area']}): {', '.join(t['reasons'])}")
    print(f"{len(jobs)} de {len(all_items)} trabajos pendientes")
    if sub == "plan" or not jobs:
        return 0

    vault = Path(PublishConfig.load().vault_root)
    if not vault.is_dir():
        print(f"no existe el vault: {vault}. Definir IKM_VAULT_ROOT.", file=sys.stderr)
        return 1
    r = complete(jobs, v1_runner(vault))
    print(f"completados {len(r['done'])} | fallidos {len(r['failed'])} | "
          f"esperan revision {len(r['review'])} | pendientes {len(r['pending'])}")
    if r["done"]:
        release_id = release_build(workdir=WORKDIR)["release_id"]
        if args.publish:
            publish(_release_dir(release_id), PUBLISHED_DIR)
            print(f"publicado en {PUBLISHED_DIR}: {release_id} (falta commit y deploy)")
        else:
            print(f"release listo: {release_id}. Revisar con `release diff` y publicar con `release publish`.")
    if r["paused"]:
        print("En pausa: resolver lo indicado arriba y repetir el comando; retoma donde quedo.")
        return 2
    return 1 if r["failed"] else 0


def cmd_release_build(args: argparse.Namespace) -> int:
    manifest = release_build(workdir=WORKDIR)
    print(f"release build completado: {manifest['release_id']}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="ikm", description="IT Knowledge Map v2 - plano de contenido")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("inventory", help="C0: inventario y clasificacion")
    sub.add_parser("parse", help="C1: parseo de la Knowledge Base")
    sub.add_parser("identity", help="C2: identidad estable (uid + renombres)")
    sub.add_parser("graph", help="C3: grafo (resolucion de links)")
    sub.add_parser("package", help="C9: empaquetado (manifest + release_id)")
    # release subcommands
    rel_parser = sub.add_parser("release", help="Release: build|enrich|diff|health|publish")
    rel_sub = rel_parser.add_subparsers(dest="release_cmd", required=True)
    rel_sub.add_parser("build", help="C0-C9 desde el vault")
    for name, help_text in (("enrich", "Mejora las conexiones de un release sin el vault"),
                          ("health", "Metricas del grafo de un release")):
        p = rel_sub.add_parser(name, help=help_text)
        p.add_argument("--from", dest="source", default=str(PUBLISHED_DIR), help="carpeta del release (default: el publicado)")
    p = rel_sub.add_parser("diff", help="Compara contra lo publicado; sale con 1 si hay regresiones")
    p.add_argument("id", nargs="?", help="release_id (default: el ultimo)")
    p = rel_sub.add_parser("publish", help="Copia un release al sitio si no empeora el mapa")
    p.add_argument("id", nargs="?", help="release_id (default: el ultimo)")
    p.add_argument("--allow-regression", action="store_true", help="publicar aunque la salud del grafo empeore")
    links = sub.add_parser("links", help="Conexiones sugeridas: suggest|list|approve|reject")
    links_sub = links.add_subparsers(dest="links_cmd", required=True)
    links_sub.add_parser("suggest", help="Agrega sugerencias pendientes").add_argument("--limit", type=int, default=30)
    links_sub.add_parser("list", help="Lista por estado").add_argument(
        "--status", default="pending", choices=["pending", "approved", "rejected"])
    for name in ("approve", "reject"):
        p = links_sub.add_parser(name, help=f"{name} <area/titulo> <area/titulo>")
        p.add_argument("source")
        p.add_argument("target")
        if name == "approve":
            p.add_argument("--type", default="untyped")
            p.add_argument("--text", required=True, help="por que se conectan")
    know = sub.add_parser("knowledge", help="Que falta en el mapa: status|plan|add|reject|run")
    know_sub = know.add_subparsers(dest="knowledge_cmd", required=True)
    know_sub.add_parser("status", help="Cobertura por area y conceptos mencionados que no existen")
    p = know_sub.add_parser("add", help="Pedir un concepto nuevo")
    p.add_argument("title")
    p.add_argument("--area", required=True, help="uid del area, ej. networking")
    p.add_argument("--idea", action="append", help="que abarca (repetible)")
    know_sub.add_parser("reject", help="No volver a proponer un concepto").add_argument("title")
    for name, help_text in (("plan", "Que se completaria, en orden"),
                          ("run", "Investiga, redacta y arma un release nuevo (usa cuota)")):
        p = know_sub.add_parser(name, help=help_text)
        p.add_argument("--area", help="uid del area")
        p.add_argument("--limit", type=int, default=5 if name == "run" else 20)
        if name == "run":
            p.add_argument("--publish", action="store_true", help="dejarlo en el sitio si no empeora el mapa")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "inventory":
            return cmd_inventory(args)
        if args.cmd == "parse":
            return cmd_parse(args)
        if args.cmd == "identity":
            return cmd_identity(args)
        if args.cmd == "graph":
            return cmd_graph(args)
        if args.cmd == "package":
            return cmd_package(args)
        if args.cmd == "knowledge":
            return cmd_knowledge(args)
        if args.cmd == "links":
            return cmd_links(args)
        if args.cmd == "release":
            return cmd_release(args)
    except AbortStage as e:
        print(f"ABORT[{e.cause}] etapa={e.etapa} detalle={e.detail}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
