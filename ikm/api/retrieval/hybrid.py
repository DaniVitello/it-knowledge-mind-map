# -*- coding: utf-8 -*-
"""Recuperacion del chat: conceptos nombrados + grafo + BM25.

Es el punto de enchufe del RAG: un recuperador por embeddings se suma como otra
lista de candidatos en `recuperar`, y `ikm/eval/retrieval.json` dice si mejora.
Espejo de `web/api/_lib/retrieval.ts`; las dos se miden con el mismo conjunto.
"""
from __future__ import annotations

from typing import Any, Dict, List, NamedTuple

from ikm.api.retrieval.bm25 import BM25Index
from ikm.api.retrieval.entities import enlazar_entidades
from ikm.api.retrieval.graph_expand import expandir_por_grafo

MAX_ENTIDADES = 4
VACIAS = set("que para como cual cuales entre sobre una uno un del los las con por sus es el la de y en al se su lo mas "
             "menos favor hola explica explicame dime sabes a o e u son ser hay me mi te tu si no sirve sirven hace hacen "
             "the of and to in is are what how".split())


def _campo(obj: Any, nombre: str, default: Any = None) -> Any:
    return obj.get(nombre, default) if isinstance(obj, dict) else getattr(obj, nombre, default)


class Recuperado(NamedTuple):
    entidades: List[str]
    chunks: List[Any]
    relaciones: List[Dict[str, Any]]


def recuperar(pregunta: str, conceptos: List[Dict[str, Any]], relaciones: List[Any], chunks: List[Any],
              indice: BM25Index, max_chars: int = 8800) -> Recuperado:
    """Las fichas nombradas van primero; BM25 completa hasta `max_chars`."""
    entidades = enlazar_entidades(pregunta, conceptos)[:MAX_ENTIDADES]
    titulos = {_campo(c, "uid"): _campo(c, "title") or "" for c in conceptos}
    expansion = expandir_por_grafo(entidades, relaciones, chunks)
    # Los titulos suman los terminos en ingles que la persona no escribio.
    consulta = " ".join([p for p in pregunta.split() if p.lower().strip("¿?¡!.,") not in VACIAS]
                        + [titulos.get(u, "") for u in entidades])
    candidatos = [x["chunk"] for x in expansion if x["type"] == "chunk"]
    candidatos += [r["chunk"] for r in indice.buscar(consulta, top_k=20)]

    vistos: set[str] = set()
    elegidos: List[Any] = []
    for ch in candidatos:
        cid, largo = _campo(ch, "chunk_id"), len(_campo(ch, "text") or "")
        if not cid or cid in vistos or not largo or largo > max_chars:
            continue
        vistos.add(cid)
        max_chars -= largo
        elegidos.append(ch)
    return Recuperado(entidades, elegidos, [x for x in expansion if x["type"] == "relation"])
