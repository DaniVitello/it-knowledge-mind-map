# -*- coding: utf-8 -*-
"""Missing connections: proposes similar pairs that are not linked.

Similarity (TF-IDF) only SUGGESTS. Nothing is published until a person approves
it in `curated/links.yml` with a text that explains it.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

import yaml

from ikm.content.relations import VALID_TYPES
from ikm.content.vocabulary import read_yaml
from ikm.contracts.errors import AbortStage
from ikm.contracts.text import tokenize
from ikm.contracts.utils import atomic_write

COMPARED_SECTIONS = ("objetivo", "ideas_clave", "como_funciona", "detalles")
HEADER = ("# Suggested connections and their review. status: pending | approved | rejected.\n"
              "# Only `approved` reaches the map, and it requires `text` (why they are connected).\n"
              "# Managed with: py -m ikm.content.cli links <suggest|list|approve|reject>\n")


def _build_vectors(payloads: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    tfs: Dict[str, Counter] = {}
    for c in payloads["release.json"]["concepts"]:
        s = payloads[f"concepts/{c['uid']}.json"].get("sections") or {}
        tfs[c["uid"]] = Counter(t for t in tokenize(" ".join(s.get(k) or "" for k in COMPARED_SECTIONS)) if len(t) > 2)
    df = Counter(t for tf in tfs.values() for t in tf)
    n = len(tfs)
    out = {}
    for uid, tf in tfs.items():
        v = {t: (1 + math.log(k)) * math.log(n / df[t]) for t, k in tf.items() if df[t] > 1}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        out[uid] = {t: x / norm for t, x in v.items()}
    return out


def suggest(payloads: Dict[str, Any], already_seen: List[Dict[str, Any]], limit: int = 30,
            minimum: float = 0.2) -> List[Dict[str, Any]]:
    key = {c["uid"]: f"{c['area_uid']}/{c['title']}" for c in payloads["release.json"]["concepts"]}
    linked = {frozenset((key[r["source_uid"]], key[r["target_uid"]])) for r in payloads["relations.json"]}
    linked |= {frozenset((e["source"], e["target"])) for e in already_seen}
    postings: Dict[str, List[tuple]] = defaultdict(list)
    for uid, v in sorted(_build_vectors(payloads).items()):
        for t, x in v.items():
            postings[t].append((uid, x))
    score: Dict[tuple, float] = defaultdict(float)
    for items in postings.values():
        for i, (a, xa) in enumerate(items):
            for b, xb in items[i + 1:]:
                score[(a, b)] += xa * xb
    order = sorted(((round(p, 3), key[a], key[b]) for (a, b), p in score.items() if p >= minimum),
                   key=lambda x: (-x[0], x[1:]))
    return [{"source": a, "target": b, "status": "pending", "score": p}
            for p, a, b in order if frozenset((a, b)) not in linked][:limit]


def load(path: Path) -> List[Dict[str, Any]]:
    return list(read_yaml(Path(path)).get("links") or [])


def save(path: Path, links: List[Dict[str, Any]]) -> None:
    body = yaml.safe_dump({"version": 1, "links": links}, allow_unicode=True, sort_keys=False)
    atomic_write(Path(path), (HEADER + body).encode("utf-8"))


def review(path: Path, source: str, target: str, status: str, relation_type: str = "untyped", text: str = "") -> Dict[str, Any]:
    """Approves or rejects a suggestion. Approving a new pair adds it."""
    if status == "approved" and (relation_type not in VALID_TYPES or not text.strip()):
        raise AbortStage("curated_link_invalid", stage="links",
                         detail={"motivo": "aprobar exige --text y un --type valido", "tipos": sorted(VALID_TYPES)})
    links = load(path)
    entry = next((e for e in links if {e["source"], e["target"]} == {source, target}), None)
    if entry is None:
        entry = {}
        links.append(entry)
    entry.update({"source": source, "target": target, "status": status})
    if status == "approved":
        entry.update({"type": relation_type, "text": text.strip()})
    save(path, links)
    return entry
