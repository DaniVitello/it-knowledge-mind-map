# -*- coding: utf-8 -*-
"""Recuperacion del chat: conceptos nombrados + grafo + BM25.

Es el punto de enchufe del RAG: un recuperador por embeddings se suma como otra
lista de candidatos en `recuperar`, y `ikm/eval/retrieval.json` dice si mejora.
Espejo de `web/api/_lib/retrieval.ts`; las dos se miden con el mismo conjunto.
"""
from __future__ import annotations

from typing import Any, Dict, List, NamedTuple

from ikm.api.retrieval.bm25 import BM25Index
from ikm.api.retrieval.entities import link_entities
from ikm.api.retrieval.graph_expand import expand_by_graph

MAX_ENTITIES = 4
STOPWORDS = set("que para como cual cuales entre sobre una uno un del los las con por sus es el la de y en al se su lo mas "
             "menos favor hola explica explicame dime sabes a o e u son ser hay me mi te tu si no sirve sirven hace hacen "
             "the of and to in is are what how".split())


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


class Retrieved(NamedTuple):
    entities: List[str]
    chunks: List[Any]
    relations: List[Dict[str, Any]]


def retrieve(question: str, concepts: List[Dict[str, Any]], relations: List[Any], chunks: List[Any],
              index: BM25Index, max_chars: int = 8800) -> Retrieved:
    """Las fichas nombradas van primero; BM25 completa hasta `max_chars`."""
    entities = link_entities(question, concepts)[:MAX_ENTITIES]
    titles = {_get_field(c, "uid"): _get_field(c, "title") or "" for c in concepts}
    expansion = expand_by_graph(entities, relations, chunks)
    # Los titulos suman los terminos en ingles que la persona no escribio.
    query = " ".join([p for p in question.split() if p.lower().strip("¿?¡!.,") not in STOPWORDS]
                        + [titles.get(u, "") for u in entities])
    candidates = [x["chunk"] for x in expansion if x["type"] == "chunk"]
    candidates += [r["chunk"] for r in index.search(query, top_k=20)]

    seen: set[str] = set()
    chosen: List[Any] = []
    for ch in candidates:
        cid, length = _get_field(ch, "chunk_id"), len(_get_field(ch, "text") or "")
        if not cid or cid in seen or not length or length > max_chars:
            continue
        seen.add(cid)
        max_chars -= length
        chosen.append(ch)
    return Retrieved(entities, chosen, [x for x in expansion if x["type"] == "relation"])
