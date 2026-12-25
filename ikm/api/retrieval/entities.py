# -*- coding: utf-8 -*-
"""Entity linking against titles and aliases (L3, layer 16)."""
from __future__ import annotations

from typing import Any, List, Tuple

from ikm.contracts.text import normalize, phrase_position


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def link_entities(question: str, concepts: List[Any]) -> List[str]:
    """uids of the concepts named by title or alias, as a whole word.

    The most specific name goes first ("Testing Backend" before "Testing");
    for equal length, the order in which they appear in the question.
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
