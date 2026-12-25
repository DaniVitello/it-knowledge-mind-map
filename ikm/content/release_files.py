# -*- coding: utf-8 -*-
"""Armado de los archivos del release (C9, capa 11).

Funciones puras que construyen los payloads JSON del release estatico:
release.json (bootstrap), areas.json, graph.json y la ficha de cada
concepto. El release es autocontenido: el frontend y el backend consumen
exactamente estos archivos (diseno v3, seccion 15.2).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ikm.contracts.ids import slugify, relation_uid
from ikm.content.areas_catalog import area_uid_from_path

CONTRACT_SECTIONS = [
    "objetivo", "ideas_clave", "como_funciona", "detalles",
    "ejemplo_minimo", "errores_comunes", "estado_actual",
    "conexiones", "ruta_estudio", "preguntas_repaso",
]


def serialize_json(obj: Any) -> bytes:
    """Serializacion canonica del release (misma forma que escribir_json_atomico)."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


def _read_area_yaml(areas_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Lee el framing de cada area desde ikm/areas/<slug>.yaml (best-effort)."""
    out: Dict[str, Dict[str, Any]] = {}
    if not areas_dir.exists():
        return out
    for p in sorted(areas_dir.glob("*.yaml")):
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            continue
        out[p.stem] = data
    return out


def build_areas_json(catalog: List[Dict[str, Any]],
                         release_concepts: List[Dict[str, Any]],
                         areas_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """areas.json: contrato Area + conteo + framing profesional."""
    count: Dict[str, int] = {}
    for c in release_concepts:
        a = c.get("area_uid")
        if a:
            count[a] = count.get(a, 0) + 1
    framing = _read_area_yaml(areas_dir) if areas_dir is not None else {}
    out = []
    for a in catalog:
        area_yaml = framing.get(a["uid"], {})
        out.append({
            "uid": a["uid"],
            "name": a["name"],
            "order": a["order"],
            "color_token": a["color_token"],
            "count": count.get(a["uid"], 0),
            "context_framing": area_yaml.get("context_framing"),
            "professional_roles": area_yaml.get("professional_roles") or [],
        })
    return out


def build_concept_page(ic: Any, catalog: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Ficha publicable de un concepto (concepts/<uid>.json).

    Campos del contrato Concept + meta de navegacion (numero, tags,
    sections_missing, related_uids). Las marcas de verificacion se
    conservan SIEMPRE: son senales de integridad, no ruido.
    """
    parsed = ic.parsed
    fm = parsed.frontmatter if isinstance(parsed.frontmatter, dict) else {}
    area_uid = area_uid_from_path(ic.ruta or parsed.ruta, catalog)
    sections = parsed.sections.model_dump() if hasattr(parsed.sections, "model_dump") else dict(parsed.sections or {})
    markers = [
        {"section": m.section, "kind": m.kind}
        for m in (parsed.marks or [])
    ]
    sources = parsed.sources or []
    return {
        "uid": ic.uid,
        "title": parsed.titulo,
        "slug": slugify(parsed.titulo),
        "area_uid": area_uid,
        "aliases": fm.get("aliases") or [],
        "tags": fm.get("tags") or [],
        "numero": fm.get("numero"),
        "sections": {s: sections.get(s) for s in CONTRACT_SECTIONS},
        "sections_missing": list(parsed.sections_missing or []),
        "verification_marks": markers,
        "sources": [f.url if hasattr(f, "url") else str(f) for f in sources],
        "sources_detail": [
            {"url": f.url, "title": getattr(f, "title", None)}
            for f in sources if hasattr(f, "url")
        ],
        "content_hash": parsed.content_hash,
    }


def add_neighbors(concept_pages: Dict[str, Dict[str, Any]],
                    relations: List[Any]) -> None:
    """Agrega related_uids a cada ficha (ambas direcciones, orden estable)."""
    neighbors: Dict[str, set] = {uid: set() for uid in concept_pages}
    for r in relations:
        su = r.source_uid if hasattr(r, "source_uid") else r.get("source_uid")
        tu = r.target_uid if hasattr(r, "target_uid") else r.get("target_uid")
        if su in neighbors and tu in neighbors and su != tu:
            neighbors[su].add(tu)
            neighbors[tu].add(su)
    for uid, concept_page in concept_pages.items():
        concept_page["related_uids"] = sorted(neighbors.get(uid, set()))


def build_graph_json(positions: Dict[str, Any],
                         relations: List[Any]) -> Dict[str, Any]:
    """graph.json: nodos con posicion + aristas con uid de relacion.

    Las aristas carry el uid para abrir la explicacion quoted en <300 ms
    sin recomputar identidad (criterio 15.3).
    """
    by_pair: Dict[tuple, Any] = {}
    for r in relations:
        su = r.source_uid if hasattr(r, "source_uid") else r.get("source_uid")
        tu = r.target_uid if hasattr(r, "target_uid") else r.get("target_uid")
        by_pair[(su, tu)] = r
    edges = []
    for e in positions.get("edges", []):
        su, tu = e["source"], e["target"]
        r = by_pair.get((su, tu))
        if r is not None:
            uid = r.uid if hasattr(r, "uid") else r.get("uid")
            relation_type = r.type.value if hasattr(r.type, "value") else (r.get("type") or "untyped")
            cross = bool(r.cross_area if hasattr(r, "cross_area") else r.get("cross_area"))
            explanation = r.explanation if hasattr(r, "explanation") else r.get("explanation")
            has = bool(explanation and (explanation.text if hasattr(explanation, "text") else explanation.get("text")))
        else:
            uid = relation_uid(su, tu)
            relation_type, cross, has = "untyped", False, False
        edges.append({
            "uid": uid, "source": su, "target": tu,
            "type": relation_type, "cross_area": cross, "has_explanation": has,
        })
    edges.sort(key=lambda a: a["uid"])
    nodes = sorted(positions.get("nodes", []), key=lambda n: n["uid"])
    return {"nodes": nodes, "edges": edges}


def build_release_json(release_concepts: List[Dict[str, Any]],
                           areas_json: List[Dict[str, Any]],
                           counts: Dict[str, int]) -> Dict[str, Any]:
    """release.json: bootstrap del frontend (indice liviano de conceptos).

    No incluye release_id: vive en manifest.json y en el nombre del
    directorio (evita referencia circular con el hash de contenido).
    """
    index = []
    for c in sorted(release_concepts, key=lambda x: (x.get("area_uid") or "", x.get("numero") or 0, x["uid"])):
        index.append({
            "uid": c["uid"],
            "title": c["title"],
            "slug": c["slug"],
            "area_uid": c.get("area_uid"),
            "numero": c.get("numero"),
            "aliases": c.get("aliases") or [],
            "marks_count": c.get("marks_count", 0),
            "sections_missing": c.get("sections_missing") or [],
        })
    return {
        "schema_version": 1,
        "counts": counts,
        "areas": [
            {"uid": a["uid"], "name": a["name"], "order": a["order"], "count": a["count"]}
            for a in areas_json
        ],
        "concepts": index,
    }