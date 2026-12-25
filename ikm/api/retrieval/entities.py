# -*- coding: utf-8 -*-
"""Enlace de entidades contra titulos y alias (L3, capa 16)."""
from __future__ import annotations

from typing import Any, List, Tuple

from ikm.contracts.text import normalize, phrase_position


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def link_entities(question: str, concepts: List[Any]) -> List[str]:
    """uids de los conceptos nombrados por titulo o alias, como palabra completa.

    El nombre mas especifico va primero ("Testing Backend" antes que "Testing");
    a igual largo, el orden en que aparecen en la pregunta.
    """
    normalized_question = normalize(question)
    hits: List[Tuple[int, int, str]] = []
    seen: set[str] = set()
    for c in concepts:
        uid = _get_field(c, "uid")
        if not uid or uid in seen:
            continue
        best = None
        for name in [_get_field(c, "title") or "", *(_get_field(c, "aliases") or [])]:
            pos = phrase_position(normalized_question, name)
            if pos >= 0:
                key = (-len(normalize(name)), pos)
                best = min(best, key) if best else key
        if best:
            seen.add(uid)
            hits.append((*best, uid))
    hits.sort(key=lambda h: h[:2])
    return [uid for _l, _p, uid in hits]
