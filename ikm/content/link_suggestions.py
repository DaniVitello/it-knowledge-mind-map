# -*- coding: utf-8 -*-
"""Conexiones que faltan: propone pares parecidos sin enlazar.

La similitud (TF-IDF) solo SUGIERE. Nada se publica hasta que una persona lo
aprueba en `curated/links.yml` con un texto que lo explique.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

import yaml

from ikm.content.relations import TIPOS_VALIDOS
from ikm.content.vocabulary import leer_yaml
from ikm.contracts.errors import AbortStage
from ikm.contracts.text import tokenizar
from ikm.contracts.utils import escritura_atomica

SECCIONES = ("objetivo", "ideas_clave", "como_funciona", "detalles")
ENCABEZADO = ("# Conexiones sugeridas y su revision. status: pending | approved | rejected.\n"
              "# Solo `approved` llega al mapa, y exige `text` (por que se conectan).\n"
              "# Gestionado con: py -m ikm.content.cli links <suggest|list|approve|reject>\n")


def _vectores(payloads: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    tfs: Dict[str, Counter] = {}
    for c in payloads["release.json"]["concepts"]:
        s = payloads[f"concepts/{c['uid']}.json"].get("sections") or {}
        tfs[c["uid"]] = Counter(t for t in tokenizar(" ".join(s.get(k) or "" for k in SECCIONES)) if len(t) > 2)
    df = Counter(t for tf in tfs.values() for t in tf)
    n = len(tfs)
    out = {}
    for uid, tf in tfs.items():
        v = {t: (1 + math.log(k)) * math.log(n / df[t]) for t, k in tf.items() if df[t] > 1}
        norma = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out[uid] = {t: x / norma for t, x in v.items()}
    return out


def sugerir(payloads: Dict[str, Any], ya_vistos: List[Dict[str, Any]], limite: int = 30,
            minimo: float = 0.2) -> List[Dict[str, Any]]:
    clave = {c["uid"]: f"{c['area_uid']}/{c['title']}" for c in payloads["release.json"]["concepts"]}
    enlazados = {frozenset((clave[r["source_uid"]], clave[r["target_uid"]])) for r in payloads["relations.json"]}
    enlazados |= {frozenset((e["source"], e["target"])) for e in ya_vistos}
    postings: Dict[str, List[tuple]] = defaultdict(list)
    for uid, v in sorted(_vectores(payloads).items()):
        for t, x in v.items():
            postings[t].append((uid, x))
    puntaje: Dict[tuple, float] = defaultdict(float)
    for lista in postings.values():
        for i, (a, xa) in enumerate(lista):
            for b, xb in lista[i + 1:]:
                puntaje[(a, b)] += xa * xb
    orden = sorted(((round(p, 3), clave[a], clave[b]) for (a, b), p in puntaje.items() if p >= minimo),
                   key=lambda x: (-x[0], x[1:]))
    return [{"source": a, "target": b, "status": "pending", "score": p}
            for p, a, b in orden if frozenset((a, b)) not in enlazados][:limite]


def cargar(ruta: Path) -> List[Dict[str, Any]]:
    return list(leer_yaml(Path(ruta)).get("links") or [])


def guardar(ruta: Path, enlaces: List[Dict[str, Any]]) -> None:
    cuerpo = yaml.safe_dump({"version": 1, "links": enlaces}, allow_unicode=True, sort_keys=False)
    escritura_atomica(Path(ruta), (ENCABEZADO + cuerpo).encode("utf-8"))


def revisar(ruta: Path, source: str, target: str, status: str, tipo: str = "untyped", texto: str = "") -> Dict[str, Any]:
    """Aprueba o rechaza una sugerencia. Aprobar un par nuevo lo agrega."""
    if status == "approved" and (tipo not in TIPOS_VALIDOS or not texto.strip()):
        raise AbortStage("curated_link_invalid", etapa="links",
                         detalle={"motivo": "aprobar exige --text y un --type valido", "tipos": sorted(TIPOS_VALIDOS)})
    enlaces = cargar(ruta)
    entrada = next((e for e in enlaces if {e["source"], e["target"]} == {source, target}), None)
    if entrada is None:
        entrada = {}
        enlaces.append(entrada)
    entrada.update({"source": source, "target": target, "status": status})
    if status == "approved":
        entrada.update({"type": tipo, "text": texto.strip()})
    guardar(ruta, enlaces)
    return entrada
