# -*- coding: utf-8 -*-
"""Expansion por grafo (L3, capa 16)."""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List

MAX_SALTOS = 3
MAX_RELACIONES = 12
SECCIONES_CLAVE = ("objetivo", "ideas_clave", "como_funciona", "estado_actual")


def _campo(obj: Any, nombre: str, default: Any = None) -> Any:
    return obj.get(nombre, default) if isinstance(obj, dict) else getattr(obj, nombre, default)


def _camino(adjacency: Dict[str, List[str]], origen: str, destino: str) -> List[str]:
    """Camino mas corto de hasta MAX_SALTOS; [] si no hay."""
    cola = deque([[origen]])
    vistos = {origen}
    while cola:
        camino = cola.popleft()
        if camino[-1] == destino:
            return camino
        if len(camino) > MAX_SALTOS:
            continue
        for vecino in adjacency.get(camino[-1], []):
            if vecino not in vistos:
                vistos.add(vecino)
                cola.append(camino + [vecino])
    return []


def expandir_por_grafo(entidades: List[str], relaciones: List[Any],
                       chunks: List[Any]) -> List[Dict[str, Any]]:
    """Contexto que aporta el grafo a los conceptos nombrados.

    Devuelve primero `{"type": "chunk", "chunk"}` (lo esencial de cada concepto
    nombrado y el objetivo de los intermedios del camino) y despues
    `{"type": "relation", source_uid, target_uid, explanation}`: las del camino
    entre los dos primeros conceptos y luego las propias de cada uno.
    """
    if not entidades:
        return []
    adjacency: Dict[str, List[str]] = {}
    for r in relaciones:
        su, tu = _campo(r, "source_uid"), _campo(r, "target_uid")
        if su and tu:
            adjacency.setdefault(su, []).append(tu)
            adjacency.setdefault(tu, []).append(su)

    camino = _camino(adjacency, entidades[0], entidades[1]) if len(entidades) >= 2 else []
    pares_camino = {frozenset(par) for par in zip(camino, camino[1:])}
    nombradas = set(entidades)

    resultado: List[Dict[str, Any]] = []
    por_uid: Dict[str, List[Any]] = {}
    for ch in chunks:
        por_uid.setdefault(_campo(ch, "entity_uid"), []).append(ch)
    secciones = SECCIONES_CLAVE if len(entidades) == 1 else SECCIONES_CLAVE[:2]
    pedidos = [(uid, s) for uid in entidades for s in secciones]
    pedidos += [(uid, "objetivo") for uid in camino[1:-1] if uid not in nombradas]
    for uid, seccion in pedidos:
        ch = next((c for c in por_uid.get(uid, []) if _campo(c, "section") == seccion), None)
        if ch is not None:
            resultado.append({"type": "chunk", "chunk": ch})

    propias = []
    for r in relaciones:
        su, tu = _campo(r, "source_uid"), _campo(r, "target_uid")
        en_camino = frozenset((su, tu)) in pares_camino
        if not (en_camino or su in nombradas or tu in nombradas):
            continue
        texto = _campo(_campo(r, "explanation"), "text", "") or ""
        propias.append((not en_camino, not texto, {
            "type": "relation", "source_uid": su, "target_uid": tu,
            "relation_type": str(getattr(_campo(r, "type"), "value", _campo(r, "type")) or "untyped"),
            "explanation": texto,
        }))
    propias.sort(key=lambda x: x[:2])
    return resultado + [r for _c, _t, r in propias[:MAX_RELACIONES]]
