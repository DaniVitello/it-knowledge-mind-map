# -*- coding: utf-8 -*-
"""C8 — Derivados (L1, capa 10).

Chunks, indice BM25, indice de busqueda del cliente, posiciones del grafo.
No llama a modelos. Todo determinista (orden estable, sin fechas).
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Any, Dict, List

from ikm.contracts.text import tokenize as _tokenizar
from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import relation_uid

CONTRACT_SECTIONS = [
    "objetivo", "ideas_clave", "como_funciona", "detalles",
    "ejemplo_minimo", "errores_comunes", "estado_actual",
    "conexiones", "ruta_estudio", "preguntas_repaso",
]

TOKENS_PER_CHUNK = 400
CHUNK_OVERLAP = 50

# Layout del grafo (DR-L10-02): phyllotaxis por area, centros en circulo.
CENTERS_RADIUS = 560.0
PHYLLOTAXIS_STEP = 26.0
GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))


def _split_into_chunks(text: str, max_tokens: int = TOKENS_PER_CHUNK,
                       overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Divide texto en chunks de ~max_tokens palabras con solapamiento.

    Los cortes caen entre palabras del texto ORIGINAL: cada chunk es un
    recorte textual (substring), asi que puntuacion, saltos de linea y
    formato se preservan. Determinista: mismo texto => mismos chunks.
    """
    if not text or not text.strip():
        return []
    words = list(re.finditer(r"\S+", text))
    if not words:
        return []
    if len(words) <= max_tokens:
        return [text.strip()]
    chunks = []
    step = max(1, max_tokens - overlap)
    i = 0
    while i < len(words):
        block = words[i:i + max_tokens]
        chunks.append(text[block[0].start():block[-1].end()])
        if i + max_tokens >= len(words):
            break
        i += step
    return chunks


def generate_chunks(concepts: List[Any]) -> List[Dict[str, Any]]:
    """Un chunk por seccion del contrato; secciones largas se dividen.

    Formato chunk_id: {uid}#{seccion}#{n}. preguntas_repaso queda fuera
    del corpus (pregunta, no explica).
    """
    chunks: List[Dict[str, Any]] = []
    for c in concepts:
        uid = getattr(c, "uid", None) or (c.get("uid") if isinstance(c, dict) else None)
        if not uid:
            continue
        title = getattr(c, "title", None) or (c.get("title") if isinstance(c, dict) else "")
        area_uid = getattr(c, "area_uid", None) or (c.get("area_uid") if isinstance(c, dict) else None)
        sections = getattr(c, "sections", None) or (c.get("sections") if isinstance(c, dict) else {}) or {}
        # Aceptar modelos Pydantic (ConceptSections) ademas de dicts:
        # sin esto, un modelo se trataba como vacio y producia 0 chunks.
        if hasattr(sections, "model_dump"):
            sections = sections.model_dump()
        if not isinstance(sections, dict):
            sections = {}

        for section in CONTRACT_SECTIONS:
            text = sections.get(section)
            if not text:
                continue
            if section == "preguntas_repaso":
                continue
            text = str(text).strip()
            if not text:
                continue
            sub_chunks = _split_into_chunks(text)
            if not sub_chunks:
                sub_chunks = [text]
            for idx, sub in enumerate(sub_chunks):
                chunk_id = f"{uid}#{section}#{idx}"
                chunks.append({
                    "chunk_id": chunk_id,
                    "entity_uid": uid,
                    "entity_type": "concept",
                    "source_class": "A",
                    "area_uid": area_uid,
                    "section": section,
                    "text": f"Concepto: {title} | Area: {area_uid or ''} | Seccion: {section}\n{sub}",
                    "flags": [],
                    "content_hash": hashlib.sha256(sub.encode("utf-8")).hexdigest(),
                })
    return chunks


def generate_bm25_index(chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Indice lexical BM25 sobre los chunks: doc_count, avg_dl, idf, postings."""
    doc_tokens: List[List[str]] = []
    for ch in chunks:
        doc_tokens.append(_tokenizar(ch.get("text", "")))

    n = len(doc_tokens)
    if n == 0:
        return {"doc_count": 0, "avg_dl": 0, "idf": {}, "postings": {}}

    df: Dict[str, int] = {}
    for toks in doc_tokens:
        for t in set(toks):
            df[t] = df.get(t, 0) + 1

    idf: Dict[str, float] = {}
    for t, d in df.items():
        idf[t] = math.log((n - d + 0.5) / (d + 0.5) + 1)

    postings: Dict[str, List[List[int]]] = {}
    for i, toks in enumerate(doc_tokens):
        tf_map: Dict[str, int] = {}
        for t in toks:
            tf_map[t] = tf_map.get(t, 0) + 1
        for t, tf in tf_map.items():
            postings.setdefault(t, []).append([i, tf])

    avg_dl = sum(len(t) for t in doc_tokens) / n if n else 0
    chunk_ids = [ch["chunk_id"] for ch in chunks]
    return {
        "doc_count": n,
        "avg_dl": avg_dl,
        "idf": idf,
        "postings": postings,
        "chunk_ids": chunk_ids,
    }


def generate_client_index(chunks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Indice de busqueda del cliente: {chunk_id, entity_uid, text truncado}."""
    out = []
    for ch in chunks:
        out.append({
            "chunk_id": ch["chunk_id"],
            "entity_uid": ch["entity_uid"],
            "area_uid": ch.get("area_uid"),
            "section": ch.get("section"),
            "text": ch.get("text", "")[:200],
        })
    return {"chunks": out, "total": len(out)}


def compute_graph_positions(relations: List[Any], concepts: List[Any]) -> Dict[str, Any]:
    """Posiciones precalculadas del grafo (layout determinista, legible).

    Cada area es un cluster phyllotaxis (angulo aureo, radio ~ sqrt(i))
    centrado en un circulo mayor. Sin semillas ni timestamps: el mismo
    input produce exactamente las mismas coordenadas.
    """
    def _get_field(obj: Any, name: str, default: Any = None) -> Any:
        return getattr(obj, name, None) or (obj.get(name) if isinstance(obj, dict) else None) or default

    by_area: Dict[str, List[Dict[str, Any]]] = {}
    for c in concepts:
        uid = _get_field(c, "uid")
        if not uid:
            continue
        area = _get_field(c, "area_uid") or "sin-area"
        by_area.setdefault(area, []).append(c)

    ordered_areas = sorted(by_area.keys())
    num_areas = max(len(ordered_areas), 1)
    positions: Dict[str, Dict[str, float]] = {}
    for ai, area in enumerate(ordered_areas):
        area_angle = (2 * math.pi * ai) / num_areas
        cx = CENTERS_RADIUS * math.cos(area_angle)
        cy = CENTERS_RADIUS * math.sin(area_angle)
        uids = sorted((_get_field(c, "uid") for c in by_area[area]))
        for i, uid in enumerate(uids):
            r = PHYLLOTAXIS_STEP * math.sqrt(i + 0.5)
            theta = i * GOLDEN_ANGLE
            positions[uid] = {
                "x": round(cx + r * math.cos(theta), 2),
                "y": round(cy + r * math.sin(theta), 2),
            }

    degree: Dict[str, int] = {}
    for r in relations:
        su = _get_field(r, "source_uid")
        tu = _get_field(r, "target_uid")
        if su:
            degree[su] = degree.get(su, 0) + 1
        if tu:
            degree[tu] = degree.get(tu, 0) + 1

    nodes = []
    for c in concepts:
        uid = _get_field(c, "uid")
        if not uid:
            continue
        pos = positions.get(uid, {"x": 0.0, "y": 0.0})
        nodes.append({
            "uid": uid,
            "title": _get_field(c, "title", ""),
            "slug": _get_field(c, "slug", ""),
            "area_uid": _get_field(c, "area_uid"),
            "grado": degree.get(uid, 0),
            "x": pos["x"],
            "y": pos["y"],
        })

    pairs = []
    for r in relations:
        su = _get_field(r, "source_uid")
        tu = _get_field(r, "target_uid")
        if su and tu:
            pairs.append({
                "uid": _get_field(r, "uid") or relation_uid(su, tu),
                "source": su,
                "target": tu,
            })
    return {"nodes": nodes, "edges": pairs}


class DerivedDataError(AbortStage):
    pass