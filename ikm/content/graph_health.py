# -*- coding: utf-8 -*-
"""Salud del grafo: metricas de un conjunto de relaciones y comparacion entre
dos versiones. La compuerta usa `comparar` para no publicar un mapa peor."""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

TOLERANCE = 0.02


def _connected_components(uids: Sequence[str], pairs: List[tuple]) -> List[int]:
    parent = {u: u for u in uids}

    def root(u: str) -> str:
        while parent[u] != u:
            parent[u] = parent[parent[u]]
            u = parent[u]
        return u

    for a, b in pairs:
        if a in parent and b in parent:
            parent[root(a)] = root(b)
    sizes: Dict[str, int] = {}
    for u in uids:
        sizes[root(u)] = sizes.get(root(u), 0) + 1
    return sorted(sizes.values(), reverse=True)


def has_explanation(rel: Dict[str, Any]) -> bool:
    """Una linea cruda de 'Relacionados' ([[...]]) nombra el enlace, no lo explica."""
    text = (rel.get("explanation") or {}).get("text") or ""
    return bool(text) and "[[" not in text


def measure(uids: Sequence[str], relations: List[Dict[str, Any]]) -> Dict[str, Any]:
    degree = {u: 0 for u in uids}
    for r in relations:
        for u in (r["source_uid"], r["target_uid"]):
            if u in degree:
                degree[u] += 1
    comp = _connected_components(uids, [(r["source_uid"], r["target_uid"]) for r in relations])
    types: Dict[str, int] = {}
    for r in relations:
        types[r.get("type") or "untyped"] = types.get(r.get("type") or "untyped", 0) + 1
    return {
        "conceptos": len(degree),
        "relaciones": len(relations),
        "tipadas": len(relations) - types.get("untyped", 0),
        "explicadas": sum(has_explanation(r) for r in relations),
        "entre_areas": sum(bool(r.get("cross_area")) for r in relations),
        "aislados": sum(1 for g in degree.values() if g == 0),
        "componentes": len(comp),
        "mayor_componente": comp[0] if comp else 0,
        "por_tipo": dict(sorted(types.items())),
    }


def compare(before: Dict[str, Any], now: Dict[str, Any]) -> List[str]:
    """Motivos por los que `ahora` es una regresion frente a `antes`; [] si no lo es."""
    reasons = []
    if now["conceptos"] < before["conceptos"]:
        reasons.append(f"conceptos: {before['conceptos']} -> {now['conceptos']}")
    if now["aislados"] > before["aislados"]:
        reasons.append(f"aislados: {before['aislados']} -> {now['aislados']}")
    for m in ("relaciones", "tipadas", "explicadas", "mayor_componente"):
        if now[m] < before[m] * (1 - TOLERANCE):
            reasons.append(f"{m}: {before[m]} -> {now[m]}")
    return reasons
