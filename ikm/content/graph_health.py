# -*- coding: utf-8 -*-
"""Salud del grafo: metricas de un conjunto de relaciones y comparacion entre
dos versiones. La compuerta usa `comparar` para no publicar un mapa peor."""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

TOLERANCIA = 0.02


def _componentes(uids: Sequence[str], pares: List[tuple]) -> List[int]:
    padre = {u: u for u in uids}

    def raiz(u: str) -> str:
        while padre[u] != u:
            padre[u] = padre[padre[u]]
            u = padre[u]
        return u

    for a, b in pares:
        if a in padre and b in padre:
            padre[raiz(a)] = raiz(b)
    tamanios: Dict[str, int] = {}
    for u in uids:
        tamanios[raiz(u)] = tamanios.get(raiz(u), 0) + 1
    return sorted(tamanios.values(), reverse=True)


def tiene_explicacion(rel: Dict[str, Any]) -> bool:
    """Una linea cruda de 'Relacionados' ([[...]]) nombra el enlace, no lo explica."""
    texto = (rel.get("explanation") or {}).get("text") or ""
    return bool(texto) and "[[" not in texto


def medir(uids: Sequence[str], relaciones: List[Dict[str, Any]]) -> Dict[str, Any]:
    grado = {u: 0 for u in uids}
    for r in relaciones:
        for u in (r["source_uid"], r["target_uid"]):
            if u in grado:
                grado[u] += 1
    comp = _componentes(uids, [(r["source_uid"], r["target_uid"]) for r in relaciones])
    tipos: Dict[str, int] = {}
    for r in relaciones:
        tipos[r.get("type") or "untyped"] = tipos.get(r.get("type") or "untyped", 0) + 1
    return {
        "conceptos": len(grado),
        "relaciones": len(relaciones),
        "tipadas": len(relaciones) - tipos.get("untyped", 0),
        "explicadas": sum(tiene_explicacion(r) for r in relaciones),
        "entre_areas": sum(bool(r.get("cross_area")) for r in relaciones),
        "aislados": sum(1 for g in grado.values() if g == 0),
        "componentes": len(comp),
        "mayor_componente": comp[0] if comp else 0,
        "por_tipo": dict(sorted(tipos.items())),
    }


def comparar(antes: Dict[str, Any], ahora: Dict[str, Any]) -> List[str]:
    """Motivos por los que `ahora` es una regresion frente a `antes`; [] si no lo es."""
    motivos = []
    if ahora["conceptos"] < antes["conceptos"]:
        motivos.append(f"conceptos: {antes['conceptos']} -> {ahora['conceptos']}")
    if ahora["aislados"] > antes["aislados"]:
        motivos.append(f"aislados: {antes['aislados']} -> {ahora['aislados']}")
    for m in ("relaciones", "tipadas", "explicadas", "mayor_componente"):
        if ahora[m] < antes[m] * (1 - TOLERANCIA):
            motivos.append(f"{m}: {antes[m]} -> {ahora[m]}")
    return motivos
