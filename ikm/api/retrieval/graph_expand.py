# -*- coding: utf-8 -*-
"""Expansion por grafo (L3, capa 16)."""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List

MAX_HOPS = 3
MAX_RELATIONS = 12
KEY_SECTIONS = ("objetivo", "ideas_clave", "como_funciona", "estado_actual")


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _shortest_path(adjacency: Dict[str, List[str]], source: str, target: str) -> List[str]:
    """Camino mas corto de hasta MAX_SALTOS; [] si no hay."""
    queue = deque([[source]])
    seen = {source}
    while queue:
        path_uids = queue.popleft()
        if path_uids[-1] == target:
            return path_uids
        if len(path_uids) > MAX_HOPS:
            continue
        for neighbor in adjacency.get(path_uids[-1], []):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(path_uids + [neighbor])
    return []


def expand_by_graph(entities: List[str], relations: List[Any],
                       chunks: List[Any]) -> List[Dict[str, Any]]:
    """Contexto que aporta el grafo a los conceptos nombrados.

    Devuelve primero `{"type": "chunk", "chunk"}` (lo esencial de cada concepto
    nombrado y el objetivo de los intermedios del camino) y despues
    `{"type": "relation", source_uid, target_uid, explanation}`: las del camino
    entre los dos primeros conceptos y luego las propias de cada uno.
    """
    if not entities:
        return []
    adjacency: Dict[str, List[str]] = {}
    for r in relations:
        su, tu = _get_field(r, "source_uid"), _get_field(r, "target_uid")
        if su and tu:
            adjacency.setdefault(su, []).append(tu)
            adjacency.setdefault(tu, []).append(su)

    path_uids = _shortest_path(adjacency, entities[0], entities[1]) if len(entities) >= 2 else []
    path_pairs = {frozenset(pair) for pair in zip(path_uids, path_uids[1:])}
    named = set(entities)

    result: List[Dict[str, Any]] = []
    by_uid: Dict[str, List[Any]] = {}
    for ch in chunks:
        by_uid.setdefault(_get_field(ch, "entity_uid"), []).append(ch)
    sections = KEY_SECTIONS if len(entities) == 1 else KEY_SECTIONS[:2]
    requested = [(uid, s) for uid in entities for s in sections]
    requested += [(uid, "objetivo") for uid in path_uids[1:-1] if uid not in named]
    for uid, section in requested:
        ch = next((c for c in by_uid.get(uid, []) if _get_field(c, "section") == section), None)
        if ch is not None:
            result.append({"type": "chunk", "chunk": ch})

    own_relations = []
    for r in relations:
        su, tu = _get_field(r, "source_uid"), _get_field(r, "target_uid")
        on_path = frozenset((su, tu)) in path_pairs
        if not (on_path or su in named or tu in named):
            continue
        text = _get_field(_get_field(r, "explanation"), "text", "") or ""
        own_relations.append((not on_path, not text, {
            "type": "relation", "source_uid": su, "target_uid": tu,
            "relation_type": str(getattr(_get_field(r, "type"), "value", _get_field(r, "type")) or "untyped"),
            "explanation": text,
        }))
    own_relations.sort(key=lambda x: x[:2])
    return result + [r for _c, _t, r in own_relations[:MAX_RELATIONS]]
