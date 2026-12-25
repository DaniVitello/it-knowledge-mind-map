# -*- coding: utf-8 -*-
"""Enlace de entidades contra titulos y alias (L3, capa 16)."""
from __future__ import annotations

from typing import Any, List, Tuple

from ikm.contracts.text import normalizar, posicion_de_frase


def _campo(obj: Any, nombre: str, default: Any = None) -> Any:
    return obj.get(nombre, default) if isinstance(obj, dict) else getattr(obj, nombre, default)


def enlazar_entidades(pregunta: str, conceptos: List[Any]) -> List[str]:
    """uids de los conceptos nombrados por titulo o alias, como palabra completa.

    El nombre mas especifico va primero ("Testing Backend" antes que "Testing");
    a igual largo, el orden en que aparecen en la pregunta.
    """
    pregunta_n = normalizar(pregunta)
    hits: List[Tuple[int, int, str]] = []
    vistos: set[str] = set()
    for c in conceptos:
        uid = _campo(c, "uid")
        if not uid or uid in vistos:
            continue
        mejor = None
        for nombre in [_campo(c, "title") or "", *(_campo(c, "aliases") or [])]:
            pos = posicion_de_frase(pregunta_n, nombre)
            if pos >= 0:
                clave = (-len(normalizar(nombre)), pos)
                mejor = min(mejor, clave) if mejor else clave
        if mejor:
            vistos.add(uid)
            hits.append((*mejor, uid))
    hits.sort(key=lambda h: h[:2])
    return [uid for _l, _p, uid in hits]
