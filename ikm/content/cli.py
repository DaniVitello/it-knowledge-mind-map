# -*- coding: utf-8 -*-
"""CLI del plano de contenido: ikm <cmd>.

Comandos: inventory (C0), parse (C1), identity (C2), graph (C3),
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
from ikm.contracts.utils import escribir_json_atomico, sha256_text

from .identity import asignar_uids
from .inventory import C0_inventario
from .parse import C1_parseo
from .pipeline import ContentRunner, ejecutar_etapa
from .enrich import CURATED_DIR, enriquecer
from .gaps import cargar_faltantes, decidir_faltante, planear
from .link_suggestions import cargar, guardar, revisar, sugerir
from .orchestrate import completar, correr_v1
from .release_build import WORKDIR, release_build
from .release_ops import PUBLICADO, diferencias, escribir_release, leer_release, publicar, salud
from .publish_config import PublishConfig
from .schemas import IdentifiedConcept, Inventory, ParsedConcept
from .vocabulary import Vocabulario, clave_nombre, leer_yaml

CURATED_LINKS = CURATED_DIR / "links.yml"


def _configurar() -> tuple[Config, PublishConfig, ContentRunner]:
    pc = PublishConfig.cargar()
    cfg = Config()
    runner = ContentRunner(WORKDIR, cfg, pc.vault_root)
    return cfg, pc, runner


def cmd_inventory(args: argparse.Namespace) -> int:
    cfg, pc, runner = _configurar()

    def ejecutar():
        return C0_inventario(pc)

    def validar(x):
        return Inventory.model_validate(x.model_dump() if hasattr(x, "model_dump") else x)

    etapa = ejecutar_etapa("C0", {"vault": pc.vault_root, "config": cfg.hash_config()},
                           cfg, WORKDIR, ejecutar, validar, runner.cache)
    runner.guardar_salida("inventory", etapa.salida)
    runner.registrar(etapa)
    s = etapa.salida.summary
    print(f"inventory: {s.total} elementos | por_tipo={s.por_tipo} | con_senales={s.con_senales}")
    for k, v in s.por_origen.items():
        print(f"  {k}: {v}")
    return 0


def cmd_parse(args: argparse.Namespace) -> int:
    from .inventory import _iter_archivos

    cfg, pc, runner = _configurar()
    rutas = _iter_archivos([pc.vault_root], pc)
    notas = [(r, sha256_text(r.as_posix())[:16]) for r in rutas]

    def ejecutar():
        return C1_parseo(notas, pc)

    def validar(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]

    etapa = ejecutar_etapa("C1", {"notas": len(notas), "config": cfg.hash_config()},
                           cfg, WORKDIR, ejecutar, validar, runner.cache)
    out = WORKDIR / "parsed"
    out.mkdir(parents=True, exist_ok=True)
    for c in etapa.salida:
        escribir_json_atomico(out / f"{c.note_id}.json", c.model_dump())
    runner.registrar(etapa)
    total_wl = sum(len(c.wikilinks) for c in etapa.salida)
    total_marks = sum(len(c.marks) for c in etapa.salida)
    con_secciones = sum(1 for c in etapa.salida if not c.sections_missing)
    print(f"parse: {len(etapa.salida)} notas | wikilinks={total_wl} | marcas={total_marks} | "
          f"con_secciones={con_secciones} | sin_secciones={len(etapa.salida)-con_secciones}")
    return 0


def cmd_identity(args: argparse.Namespace) -> int:
    from .inventory import _iter_archivos

    cfg, pc, runner = _configurar()
    rutas = _iter_archivos([pc.vault_root], pc)
    notas = [(r, sha256_text(r.as_posix())[:16]) for r in rutas]

    def ejecutar_parse():
        return C1_parseo(notas, pc)

    def validar_parse(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]

    etapa_parse = ejecutar_etapa("C1", {"notas": len(notas), "config": cfg.hash_config()},
                                 cfg, WORKDIR, ejecutar_parse, validar_parse, runner.cache)
    parsed = etapa_parse.salida
    out = WORKDIR / "parsed"
    out.mkdir(parents=True, exist_ok=True)
    for c in parsed:
        escribir_json_atomico(out / f"{c.note_id}.json", c.model_dump())
    runner.registrar(etapa_parse)

    registry_path = WORKDIR / "identity-registry.yml"

    def ejecutar():
        return asignar_uids(parsed, registry_path)

    def validar(x):
        out = []
        for c in x:
            if isinstance(c, IdentifiedConcept):
                out.append(c)
            elif hasattr(c, "model_dump"):
                out.append(IdentifiedConcept.model_validate(c.model_dump()))
            else:
                out.append(IdentifiedConcept.model_validate(c))
        return out

    etapa = ejecutar_etapa("C2", {"notas": len(parsed), "config": cfg.hash_config()},
                           cfg, WORKDIR, ejecutar, validar, None)
    runner.guardar_salida("identity", etapa.salida)
    runner.registrar(etapa)
    total = len(etapa.salida)
    uids = [c.uid for c in etapa.salida]
    print(f"identity: {total} conceptos | uids_unicos={len(set(uids))} | registry={registry_path}")
    return 0


def cmd_graph(args: argparse.Namespace) -> int:
    from .inventory import _iter_archivos
    from .graph import resolver_links

    cfg, pc, runner = _configurar()
    rutas = _iter_archivos([pc.vault_root], pc)
    notas = [(r, sha256_text(r.as_posix())[:16]) for r in rutas]

    def ejecutar_parse():
        return C1_parseo(notas, pc)

    def validar_parse(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]

    etapa_parse = ejecutar_etapa("C1", {"notas": len(notas), "config": cfg.hash_config()},
                                 cfg, WORKDIR, ejecutar_parse, validar_parse, runner.cache)
    parsed = etapa_parse.salida
    runner.registrar(etapa_parse)

    registry_path = WORKDIR / "identity-registry.yml"
    import yaml
    reg_data = yaml.safe_load(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"entries": []}
    uid_to_ruta = {e["uid"]: e["ruta"] for e in reg_data.get("entries", [])}

    def ejecutar_identity():
        return asignar_uids(parsed, registry_path)

    def validar_identity(x):
        out = []
        for c in x:
            if isinstance(c, IdentifiedConcept):
                out.append(c)
            elif hasattr(c, "model_dump"):
                out.append(IdentifiedConcept.model_validate(c.model_dump()))
            else:
                out.append(IdentifiedConcept.model_validate(c))
        return out

    etapa_id = ejecutar_etapa("C2", {"notas": len(parsed), "config": cfg.hash_config()},
                              cfg, WORKDIR, ejecutar_identity, validar_identity, None)
    conceptos = etapa_id.salida
    runner.registrar(etapa_id)

    def ejecutar():
        rels, rotos = resolver_links(parsed, conceptos, uid_to_ruta)
        return rels, rotos

    def validar(x):
        return x

    etapa = ejecutar_etapa("C3", {"notas": len(parsed), "config": cfg.hash_config()},
                           cfg, WORKDIR, ejecutar, validar, None)
    rels, rotos = etapa.salida
    runner.guardar_salida("graph", {
        "relations": [r.model_dump() if hasattr(r, "model_dump") else r for r in rels],
        "broken_links": rotos,
    })
    runner.registrar(etapa)
    print(f"graph: {len(rels)} relaciones | {len(rotos)} links rotos | {len(set(r.source_uid for r in rels))} nodos con salida")
    return 0


def cmd_package(args: argparse.Namespace) -> int:
    from .package import empaquetar, guardar_manifest
    import yaml

    cfg, pc, runner = _configurar()
    registry_path = WORKDIR / "identity-registry.yml"
    reg_data = yaml.safe_load(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"entries": []}

    # Leer graph si existe
    graph_path = WORKDIR / "graph.json"
    graph_data = {}
    if graph_path.exists():
        graph_data = json.loads(graph_path.read_text(encoding="utf-8"))

    rels = graph_data.get("relations", []) if isinstance(graph_data, dict) else []
    archivos = [{"path": "graph.json", "sha256": __import__("hashlib").sha256(graph_path.read_bytes()).hexdigest()}] if graph_path.exists() else []

    manifest = empaquetar(
        workdir=WORKDIR,
        conceptos=len(reg_data.get("entries", [])),
        areas=10,
        relaciones=len(rels),
        journey_records=0,
        evidencias=0,
        chunks=0,
        archivos=archivos,
    )
    dest = guardar_manifest(WORKDIR, manifest)
    print(f"package: release_id={manifest['release_id']} | manifest={dest}")
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    sub = args.release_cmd
    if sub == "build":
        return cmd_release_build(args)
    if sub == "enrich":
        manifest, payloads = leer_release(Path(args.origen))
        nuevos, informe = enriquecer(payloads)
        nuevo = escribir_release(nuevos, WORKDIR, manifest.get("vault_hash", ""))
        escribir_json_atomico(WORKDIR / "enrich-report.json", informe)
        _imprimir_salud(informe["antes"], informe["ahora"])
        print(f"release enriquecido: {nuevo['release_id']} | informe={WORKDIR / 'enrich-report.json'}")
        return 0
    if sub == "health":
        s = salud(leer_release(Path(args.origen))[1])
        _imprimir_salud(s, s)
        return 0
    if sub == "diff":
        d = diferencias(leer_release(PUBLICADO)[1], leer_release(_dir_release(args.id))[1])
        _imprimir_salud(d["salud_antes"], d["salud_ahora"])
        for clave, valor in d.items():
            if isinstance(valor, list) and valor:
                muestra = ", ".join(valor[:5]) + (" …" if len(valor) > 5 else "")
                print(f"  {clave}: {len(valor)} ({muestra})")
        return 1 if d["regresiones"] else 0
    if sub == "publish":
        manifest = publicar(_dir_release(args.id), PUBLICADO, permitir_regresion=args.allow_regression)
        print(f"publicado en {PUBLICADO}: {manifest['release_id']} (falta commit y deploy)")
        return 0
    return 1


def _dir_release(release_id) -> Path:
    if not release_id:
        latest = WORKDIR / "releases" / "latest.json"
        if not latest.exists():
            raise AbortStage("no_release", etapa="release", detalle={"motivo": "correr `release build` o `release enrich`"})
        release_id = json.loads(latest.read_text(encoding="utf-8"))["release_id"]
    return WORKDIR / "releases" / release_id


def _imprimir_salud(antes: dict, ahora: dict) -> None:
    for k in ("conceptos", "relaciones", "tipadas", "explicadas", "entre_areas", "aislados", "componentes"):
        print(f"  {k}: {antes[k]}" + (f" -> {ahora[k]}" if ahora[k] != antes[k] else ""))


def cmd_links(args: argparse.Namespace) -> int:
    enlaces = cargar(CURATED_LINKS)
    if args.links_cmd == "suggest":
        nuevas = sugerir(leer_release(PUBLICADO)[1], enlaces, args.limit)
        guardar(CURATED_LINKS, enlaces + nuevas)
        print(f"{len(nuevas)} sugerencias nuevas en {CURATED_LINKS}")
    elif args.links_cmd == "list":
        for e in enlaces:
            if e["status"] == args.status:
                print(f"{e.get('score', '')}\t{e['source']}\t{e['target']}\t{e.get('text', '')}")
    else:
        aprobar = args.links_cmd == "approve"
        e = revisar(CURATED_LINKS, args.source, args.target, "approved" if aprobar else "rejected",
                    args.type if aprobar else "untyped", args.text if aprobar else "")
        print(f"{e['status']}: {e['source']} -> {e['target']}")
    return 0


def cmd_knowledge(args: argparse.Namespace) -> int:
    """Que falta en el mapa, y completarlo."""
    payloads, informe = enriquecer(leer_release(PUBLICADO)[1], CURATED_DIR)
    k, sub = payloads["knowledge.json"], args.knowledge_cmd
    areas = {a["uid"]: a["name"] for a in payloads["areas.json"]}
    if getattr(args, "area", None) and args.area not in areas:
        print(f"area desconocida: {args.area}. Opciones: {', '.join(areas)}", file=sys.stderr)
        return 1

    if sub == "status":
        for a in k["by_area"]:
            print(f"  {areas[a['uid']]}: {a['concepts']} notas | con fuentes {a['with_sources']} | completas {a['complete']}")
        decididos = {clave_nombre(e["title"]) for e in cargar_faltantes(CURATED_DIR)}
        nombrados = [n for n in informe["conceptos_faltantes"] if clave_nombre(n) not in decididos]
        if nombrados:
            print("Las notas mencionan conceptos que no existen (knowledge add | reject):")
            for n in nombrados:
                print(f"  {n}")
        return 0

    if sub in ("add", "reject"):
        if sub == "add":
            voc = Vocabulario(payloads["release.json"]["concepts"], leer_yaml(CURATED_DIR / "aliases.yml"))
            if any(voc.buscar(args.title, "")):
                print(f"ya existe: {args.title}", file=sys.stderr)
                return 1
        decidir_faltante(CURATED_DIR, args.title, "approved" if sub == "add" else "rejected",
                         getattr(args, "area", ""), getattr(args, "idea", None))
        print(f"{'en el plan' if sub == 'add' else 'rechazado'}: {args.title}")
        return 0

    todos = planear(payloads, args.area)
    trabajos = todos[:args.limit]
    for t in trabajos:
        print(f"  {'crear    ' if t['action'] == 'create' else 'completar'} {t['title']} ({t['area']}): {', '.join(t['reasons'])}")
    print(f"{len(trabajos)} de {len(todos)} trabajos pendientes")
    if sub == "plan" or not trabajos:
        return 0

    vault = Path(PublishConfig.cargar().vault_root)
    if not vault.is_dir():
        print(f"no existe el vault: {vault}. Definir IKM_VAULT_ROOT.", file=sys.stderr)
        return 1
    r = completar(trabajos, correr_v1(vault))
    print(f"completados {len(r['done'])} | fallidos {len(r['failed'])} | "
          f"esperan revision {len(r['review'])} | pendientes {len(r['pending'])}")
    if r["done"]:
        release_id = release_build(workdir=WORKDIR)["release_id"]
        if args.publish:
            publicar(_dir_release(release_id), PUBLICADO)
            print(f"publicado en {PUBLICADO}: {release_id} (falta commit y deploy)")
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
    for nombre, ayuda in (("enrich", "Mejora las conexiones de un release sin el vault"),
                          ("health", "Metricas del grafo de un release")):
        p = rel_sub.add_parser(nombre, help=ayuda)
        p.add_argument("--from", dest="origen", default=str(PUBLICADO), help="carpeta del release (default: el publicado)")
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
    for nombre in ("approve", "reject"):
        p = links_sub.add_parser(nombre, help=f"{nombre} <area/titulo> <area/titulo>")
        p.add_argument("source")
        p.add_argument("target")
        if nombre == "approve":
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
    for nombre, ayuda in (("plan", "Que se completaria, en orden"),
                          ("run", "Investiga, redacta y arma un release nuevo (usa cuota)")):
        p = know_sub.add_parser(nombre, help=ayuda)
        p.add_argument("--area", help="uid del area")
        p.add_argument("--limit", type=int, default=5 if nombre == "run" else 20)
        if nombre == "run":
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
        print(f"ABORT[{e.causa}] etapa={e.etapa} detalle={e.detalle}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
