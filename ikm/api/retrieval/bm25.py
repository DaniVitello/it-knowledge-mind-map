# -*- coding: utf-8 -*-
"""BM25 sobre los chunks (L3, capa 16)."""
from __future__ import annotations

import math
from typing import Any, Dict, List

from ikm.contracts.text import tokenizar as _tokenizar


class BM25Index:
    """Indice BM25 sobre una lista de chunks.

    Puede construirse desde los chunks (tokeniza todo, una vez) o desde el
    indice precomputado del release (`lexical-index.json`: doc_count, avg_dl,
    idf, postings, chunk_ids). Si el precomputado no calza con los chunks
    dados, se cae a la construccion en memoria: degradar, no inventar.
    """

    def __init__(self, chunks: List[Any], precomputed: Any = None):
        self.chunks = chunks
        self.doc_tokens: List[List[str]] = []
        self.doc_lengths: List[int] = []
        self.avg_dl: float = 0.0
        self.idf: Dict[str, float] = {}
        self._postings_map: Any = None
        if precomputed is not None and self._load_precomputed(precomputed):
            return
        self._build()

    def _load_precomputed(self, data: Any) -> bool:
        """Carga el indice precomputado; False si no calza con los chunks."""
        try:
            chunk_ids = data["chunk_ids"]
            postings = data["postings"]
            if len(chunk_ids) != len(self.chunks):
                return False
            por_id: Dict[str, Any] = {}
            for ch in self.chunks:
                cid = getattr(ch, "chunk_id", None) or (ch.get("chunk_id") if isinstance(ch, dict) else None)
                if cid:
                    por_id[cid] = ch
            ordenados = []
            for cid in chunk_ids:
                if cid not in por_id:
                    return False
                ordenados.append(por_id[cid])
            self.chunks = ordenados
            self.avg_dl = float(data.get("avg_dl") or 0.0)
            self._postings_map = {}
            self.doc_lengths = [0] * len(ordenados)
            for term, entries in postings.items():
                # Releases viejos indexaron con tildes: se pliegan al cargar.
                for t in _tokenizar(str(term)):
                    mapa = self._postings_map.setdefault(t, {})
                    for doc_i, tf in entries:
                        mapa[int(doc_i)] = mapa.get(int(doc_i), 0) + int(tf)
                        self.doc_lengths[int(doc_i)] += int(tf)
            self._calcular_idf({t: len(m) for t, m in self._postings_map.items()})
            return True
        except Exception:
            self._postings_map = None
            return False

    def _build(self) -> None:
        for ch in self.chunks:
            texto = getattr(ch, "text", None) or (ch.get("text") if isinstance(ch, dict) else "") or ""
            toks = _tokenizar(texto)
            self.doc_tokens.append(toks)
            self.doc_lengths.append(len(toks))

        n = len(self.doc_tokens)
        if n == 0:
            return
        self.avg_dl = sum(self.doc_lengths) / n

        # Document frequency
        df: Dict[str, int] = {}
        for toks in self.doc_tokens:
            for t in set(toks):
                df[t] = df.get(t, 0) + 1

        self._calcular_idf(df)

    def _calcular_idf(self, df: Dict[str, int]) -> None:
        n = len(self.chunks)
        for t, d in df.items():
            self.idf[t] = math.log((n - d + 0.5) / (d + 0.5) + 1)

    def score(self, query: str, doc_index: int) -> float:
        """Calcula el score BM25 de un documento para una query."""
        if doc_index >= len(self.chunks):
            return 0.0
        k1 = 1.5
        b = 0.75
        dl = self.doc_lengths[doc_index] if doc_index < len(self.doc_lengths) else 0
        if self._postings_map is not None:
            tf_map = {qt: self._postings_map.get(qt, {}).get(doc_index, 0)
                      for qt in set(_tokenizar(query))}
        else:
            tf_map = {}
            for t in self.doc_tokens[doc_index]:
                tf_map[t] = tf_map.get(t, 0) + 1

        q_tokens = _tokenizar(query)
        score = 0.0
        for qt in q_tokens:
            if qt not in self.idf:
                continue
            tf = tf_map.get(qt, 0)
            idf = self.idf[qt]
            numerator = tf * (k1 + 1)
            denominator = tf + k1 * (1 - b + b * (dl / self.avg_dl)) if self.avg_dl > 0 else 1
            score += idf * (numerator / denominator)
        return score

    def buscar(self, query: str, top_k: int = 20) -> List[Dict[str, Any]]:
        """Devuelve los top_k chunks por BM25."""
        scores = []
        if self._postings_map is not None:
            # Solo candidatos con algun termino de la query (orden por
            # indice de documento, igual que el recorrido completo).
            candidatos = set()
            for qt in set(_tokenizar(query)):
                candidatos.update(self._postings_map.get(qt, {}).keys())
            for i in sorted(candidatos):
                s = self.score(query, i)
                if s > 0:
                    scores.append((s, i))
        else:
            for i in range(len(self.chunks)):
                s = self.score(query, i)
                if s > 0:
                    scores.append((s, i))
        scores.sort(key=lambda x: -x[0])
        result = []
        for s, i in scores[:top_k]:
            ch = self.chunks[i]
            result.append({
                "chunk": ch,
                "score": s,
                "index": i,
            })
        return result


def buscar_bm25(pregunta: str, chunks: List[Any], top_k: int = 20) -> List[Any]:
    """Funcion de conveniencia: busca en chunks por BM25."""
    index = BM25Index(chunks)
    return index.buscar(pregunta, top_k)


