# -*- coding: utf-8 -*-
"""Release build: chains C0-C9 over the real vault and produces a self-contained
static release (design v3, section 15.2).

Output: workdir/releases/<release_id>/ with manifest.json, release.json,
areas.json, graph.json, relations.json, client-index.json, chunks.json,
graph-positions.json and concepts/<uid>.json. Hashes verified against disk.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from ikm.contracts.config import Config
from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import slugify
from ikm.contracts.utils import write_json_atomic, sha256_text, vault_tree_hash
from ikm.content.inventory import build_inventory, _iter_files
from ikm.content.parse import parse_vault
from ikm.content.identity import assign_uids
from ikm.content.enrich import CURATED_DIR, enrich
from ikm.content.graph import TargetIndex, resolve_links
from ikm.content.relations import enrich_relations, collapse_reciprocal
from ikm.content.derived_data import (
    generate_chunks, generate_bm25_index, generate_client_index, compute_graph_positions,
)
from ikm.content.areas_catalog import area_catalog, area_uid_from_path
from ikm.content.release_files import (
    build_areas_json, build_concept_page, add_neighbors, build_graph_json, build_release_json,
)
from ikm.content.release_ops import write_release
from ikm.content.pipeline import ContentRunner, run_stage
from ikm.content.publish_config import PublishConfig
from ikm.content.schemas import IdentifiedConcept, Inventory, ParsedConcept

WORKDIR = Path(os.environ.get("IKM_WORKDIR", str(Path(__file__).resolve().parent.parent / "workdir")))


def release_build(pc: Optional[PublishConfig] = None, workdir: Optional[Path] = None,
                  curated_dir: Path = CURATED_DIR) -> Dict[str, Any]:
    """Runs C0-C9 over the vault and produces a release. Returns the manifest.

    Deterministic: never calls the model; human input comes through `curated_dir`.
    """
    cfg = Config()
    pc = pc or PublishConfig.load()
    WORKDIR = Path(workdir or globals()["WORKDIR"])
    if not Path(pc.vault_root).is_dir():
        raise AbortStage("vault_not_found", stage="C0", detail={
            "vault_root": pc.vault_root, "motivo": "definir IKM_VAULT_ROOT o usar `release enrich` sobre lo publicado"})
    # Before reading anything: the gate compares against the final state.
    hash_before = vault_tree_hash(pc.vault_root)
    runner = ContentRunner(WORKDIR, cfg, pc.vault_root)
    catalog = area_catalog(pc.vault_root)

    # C0: Inventory
    print("[C0] Inventario...")
    def run_inventory():
        return build_inventory(pc)
    def validate_inventory(x):
        return Inventory.model_validate(x.model_dump() if hasattr(x, "model_dump") else x)
    inventory_stage = run_stage("C0", {"vault": pc.vault_root}, cfg, WORKDIR, run_inventory, validate_inventory, runner.cache)
    runner.save_output("inventory", inventory_stage.output)
    runner.record(inventory_stage)
    print(f"  -> {inventory_stage.output.summary.total} elementos")

    # C1: Parsing
    print("[C1] Parseo...")
    paths = _iter_files([pc.vault_root], pc)
    notes = [(r, sha256_text(r.as_posix())[:16]) for r in paths]
    def run_parse():
        return parse_vault(notes, pc)
    def validate_parse(x):
        return [ParsedConcept.model_validate(c.model_dump()) for c in x]
    parse_stage = run_stage("C1", {"notas": len(notes)}, cfg, WORKDIR, run_parse, validate_parse, runner.cache)
    parsed = parse_stage.output
    out = WORKDIR / "parsed"
    out.mkdir(parents=True, exist_ok=True)
    for c in parsed:
        write_json_atomic(out / f"{c.note_id}.json", c.model_dump())
    runner.record(parse_stage)
    print(f"  -> {len(parsed)} notas parseadas")

    # C2: Identity
    print("[C2] Identidad...")
    registry_path = WORKDIR / "identity-registry.yml"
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
    identity_stage = run_stage("C2", {"notas": len(parsed)}, cfg, WORKDIR, run_identity, validate_identity, None)
    concepts = identity_stage.output
    runner.save_output("identity", concepts)
    runner.record(identity_stage)
    print(f"  -> {len(concepts)} conceptos con uid")

    # C3: Graph
    print("[C3] Grafo...")
    reg_data = yaml.safe_load(registry_path.read_text(encoding="utf-8")) if registry_path.exists() else {"entries": []}
    uid_to_path = {e["uid"]: e["ruta"] for e in reg_data.get("entries", [])}
    def run_links():
        rels, broken = resolve_links(parsed, concepts, uid_to_path)
        return rels, broken
    def validate_links(x):
        return x
    links_stage = run_stage("C3", {"notas": len(parsed)}, cfg, WORKDIR, run_links, validate_links, None)
    rels, broken = links_stage.output
    runner.save_output("graph", {
        "relations": [r.model_dump() if hasattr(r, "model_dump") else r for r in rels],
        "broken_links": broken,
    })
    runner.record(links_stage)
    print(f"  -> {len(rels)} relaciones, {len(broken)} links rotos")

    # C4: Typed relations + quoted explanation
    print("[C4] Relaciones...")
    targets = TargetIndex(concepts)
    wikilinks_info = []
    uid_by_path = {e["ruta"]: e["uid"] for e in reg_data.get("entries", [])}
    for parsed_concept in parsed:
        path = getattr(parsed_concept, "ruta", "")
        source_uid = uid_by_path.get(path)
        if not source_uid:
            continue
        for wl in getattr(parsed_concept, "wikilinks", []) or []:
            target = wl.destino_textual if hasattr(wl, "destino_textual") else wl.get("destino_textual", "")
            sentence = wl.oracion if hasattr(wl, "oracion") else wl.get("oracion", "")
            section = wl.seccion if hasattr(wl, "seccion") else wl.get("seccion", "")
            target_uid = targets.resolve(target, path)
            if target_uid and target_uid != source_uid:
                wikilinks_info.append({
                    "source_uid": source_uid, "target_uid": target_uid,
                    "oracion": sentence, "seccion": section,
                })

    def run_relations():
        # Curated data is applied in C4b, when the direction is already final.
        return collapse_reciprocal(enrich_relations(list(rels), wikilinks_info))
    def validate_relations(x):
        return x
    relations_stage = run_stage("C4", {"notas": len(parsed)}, cfg, WORKDIR, run_relations, validate_relations, None)
    enriched = relations_stage.output
    runner.save_output("relations", [r.model_dump() if hasattr(r, "model_dump") else r for r in enriched])
    runner.record(relations_stage)
    quoted = sum(1 for r in enriched if r.explanation and r.explanation.status.value == "quoted")
    typed = sum(1 for r in enriched if r.type.value != "untyped")
    print(f"  -> {len(enriched)} conexiones únicas (de {len(rels)} dirigidas) | quoted={quoted} | tipificadas={typed}")

    # C5/C6: Journey (no curated records for now)
    print("[C5] Journey: sin registros curados, skip")
    print("[C6] Links: sin registros, skip")

    # C7: Gate
    print("[C7] Compuerta...")
    from ikm.content.gate import run_gate
    hash_after = vault_tree_hash(pc.vault_root)
    gate_report = run_gate(
        concepts=[c for c in concepts],
        relations=enriched,
        records=[],
        evidence_items=[],
        vault_hash_before=hash_before,
        vault_hash_after=hash_after,
    )
    runner.save_output("gate-report", gate_report)
    print("  -> compuerta PASSED")

    # C8: Derived data (with the actual area of each concept)
    print("[C8] Derivados...")
    release_concepts = []
    for ic in concepts:
        parsed_concept = ic.parsed
        fm = parsed_concept.frontmatter if isinstance(parsed_concept.frontmatter, dict) else {}
        area_uid = area_uid_from_path(ic.ruta or parsed_concept.ruta, catalog)
        release_concepts.append({
            "uid": ic.uid,
            "title": parsed_concept.titulo,
            "slug": slugify(parsed_concept.titulo),
            "area_uid": area_uid,
            "numero": fm.get("numero"),
            "aliases": fm.get("aliases") or [],
            "sections": parsed_concept.sections.model_dump() if hasattr(parsed_concept.sections, "model_dump") else dict(parsed_concept.sections or {}),
            "sections_missing": list(parsed_concept.sections_missing or []),
            "marks_count": len(parsed_concept.marks or []),
            "content_hash": parsed_concept.content_hash,
        })

    chunks = generate_chunks(release_concepts)
    bm25_index = generate_bm25_index(chunks)
    client_index = generate_client_index(chunks)
    positions = compute_graph_positions(enriched, release_concepts)

    derived_dir = WORKDIR / "derivados"
    derived_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(derived_dir / "chunks.json", chunks)
    write_json_atomic(derived_dir / "lexical-index.json", bm25_index)
    write_json_atomic(derived_dir / "client-index.json", client_index)
    write_json_atomic(derived_dir / "graph-positions.json", positions)
    print(f"  -> {len(chunks)} chunks, {len(positions.get('nodes', []))} nodos")

    # C9: Packaging — self-contained release with actual hashes
    print("[C9] Empaquetado...")
    areas_json = build_areas_json(catalog, release_concepts, Path(__file__).resolve().parent.parent / "areas")
    graph_json = build_graph_json(positions, enriched)
    concept_pages = {ic.uid: build_concept_page(ic, catalog) for ic in concepts}
    add_neighbors(concept_pages, enriched)
    counts = {
        "concepts": len(concepts),
        "areas": len([a for a in areas_json if a["count"] > 0]),
        "relations": len(enriched),
        "journey_records": 0,
        "evidence": 0,
        "chunks": len(chunks),
    }
    payloads: Dict[str, Any] = {
        "release.json": build_release_json(release_concepts, areas_json, counts),
        "areas.json": areas_json,
        "graph.json": graph_json,
        "relations.json": [r.model_dump(mode="json") for r in enriched],
        "client-index.json": client_index,
        "chunks.json": chunks,
        "graph-positions.json": positions,
    }
    for uid, concept_page in concept_pages.items():
        payloads[f"concepts/{uid}.json"] = concept_page

    # C4b: it needs the chunks to cite evidence, so it runs on the files.
    print("[C4b] Conexiones...")
    payloads, report = enrich(payloads, curated_dir)
    runner.save_output("enrich-report", report)
    print(f"  -> {report['ahora']['relaciones']} relaciones | explicadas={report['ahora']['explicadas']}"
          f" | tipificadas={report['ahora']['tipadas']} | aislados={report['ahora']['aislados']}")

    manifest = write_release(payloads, WORKDIR, hash_before)
    print(f"  -> release_id={manifest['release_id']} | {len(manifest['files'])} archivos verificados")
    return manifest
