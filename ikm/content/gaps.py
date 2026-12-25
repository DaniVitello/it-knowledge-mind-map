# -*- coding: utf-8 -*-
"""What the map is missing: gaps per note, concepts to create and work plan.

`knowledge.json` travels in the release, so the site shows the reader the same
thing the orchestrator uses to decide what to complete.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ikm.content.vocabulary import Vocabulary, name_key, read_yaml
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import atomic_write

# From most to least serious. `conexiones` is solved by a person (`links`), not by research.
WEIGHT = {"secciones": 4, "sin_verificar": 2, "fuentes": 1}
MIN_NEIGHBORS = 2
HEADER = ("# Conceptos que faltan en el mapa. status: approved | rejected.\n"
              "# Solo `approved` se investiga y se crea.\n"
              "# Gestionado con: py -m ikm.content.cli knowledge <status|add|reject>\n")


def load_missing(curated_dir: Path) -> List[Dict[str, Any]]:
    return list(read_yaml(Path(curated_dir) / "missing.yml").get("concepts") or [])


def decide_missing(curated_dir: Path, title: str, status: str, area_uid: str = "",
                     ideas: Optional[List[str]] = None) -> None:
    entries = [e for e in load_missing(curated_dir) if name_key(e["title"]) != name_key(title)]
    new_item: Dict[str, Any] = {"title": title, "status": status}
    if status == "approved":
        new_item.update({"area": area_uid, "ideas": list(ideas or [])})
    body = yaml.safe_dump({"version": 1, "concepts": entries + [new_item]}, allow_unicode=True, sort_keys=False)
    atomic_write(Path(curated_dir) / "missing.yml", (HEADER + body).encode("utf-8"))


def _find_gaps(concept_page: Dict[str, Any]) -> List[str]:
    evidence_items = (("secciones", concept_page.get("sections_missing")),
               ("sin_verificar", concept_page.get("verification_marks")),
               ("fuentes", not concept_page.get("sources")),
               ("conexiones", len(concept_page.get("related_uids") or []) < MIN_NEIGHBORS))
    return [name for name, missing_item in evidence_items if missing_item]


def build_knowledge(payloads: Dict[str, Any], voc: Vocabulary, mentioned: Dict[str, List[str]],
                        curated: List[Dict[str, Any]]) -> Dict[str, Any]:
    """`mentioned`: name that the notes cite and does not exist -> uids that cite it."""
    index = payloads["release.json"]["concepts"]
    areas = {a["uid"] for a in payloads["areas.json"]}
    gaps, total, with_sources, complete_items = {}, Counter(), Counter(), Counter()
    for c in index:
        concept_page = payloads.get(f"concepts/{c['uid']}.json") or {}
        missing_items = _find_gaps(concept_page)
        total[c["area_uid"]] += 1
        with_sources[c["area_uid"]] += "fuentes" not in missing_items
        complete_items[c["area_uid"]] += not missing_items
        if missing_items:
            gaps[c["uid"]] = missing_items
    by_key: Dict[str, set] = {}
    for name, uids in mentioned.items():
        by_key.setdefault(name_key(name), set()).update(uids)
    missing = []
    for e in curated:
        if e["status"] != "approved" or any(voc.search(e["title"], "")):
            continue
        if e.get("area") not in areas:
            raise AbortStage("curated_missing_invalid", stage="knowledge", detail={"concepto": e["title"], "area": e.get("area")})
        missing.append({"title": e["title"], "area_uid": e["area"], "ideas": list(e.get("ideas") or []),
                          "mentioned_by": sorted(by_key.get(name_key(e["title"]), ()))})
    return {
        "schema_version": 1,
        "gaps": gaps,
        "missing": missing,
        "by_area": [{"uid": a["uid"], "concepts": total[a["uid"]], "with_sources": with_sources[a["uid"]],
                     "complete": complete_items[a["uid"]]} for a in payloads["areas.json"] if total[a["uid"]]],
    }


def plan_jobs(payloads: Dict[str, Any], area: Optional[str] = None) -> List[Dict[str, Any]]:
    """Jobs in order: first create what was approved; then the most serious and, for
    equal seriousness, whatever more concepts need before they can be studied.
    """
    k = payloads["knowledge.json"]
    area_name = {a["uid"]: a["name"] for a in payloads["areas.json"]}
    concepts = {c["uid"]: c for c in payloads["release.json"]["concepts"]}
    unlocks = Counter(r["source_uid"] for r in payloads["relations.json"] if r["type"] == "prerequisite")
    degree = Counter(u for r in payloads["relations.json"] for u in (r["source_uid"], r["target_uid"]))
    create = [{"action": "create", "title": m["title"], "area": area_name[m["area_uid"]], "area_uid": m["area_uid"],
              "reasons": ["falta"], "ideas": m["ideas"]} for m in k["missing"]]
    complete = []
    for uid, missing_items in k["gaps"].items():
        reasons = [f for f in missing_items if f in WEIGHT]
        if reasons:
            c = concepts[uid]
            order = (-sum(WEIGHT[m] for m in reasons), -unlocks[uid], -degree[uid], uid)
            complete.append((order, {"action": "complete", "title": c["title"], "area": area_name[c["area_uid"]],
                                      "area_uid": c["area_uid"], "uid": uid, "reasons": reasons}))
    jobs = create + [t for _, t in sorted(complete, key=lambda x: x[0])]
    return [t for t in jobs if area in (None, t["area_uid"])]


def compare_knowledge(before: Dict[str, Any], now: Dict[str, Any]) -> List[str]:
    """Notes that lost sources or sections compared with what is published."""
    if "knowledge.json" not in before or "knowledge.json" not in now:
        return []
    a, b = before["knowledge.json"]["gaps"], now["knowledge.json"]["gaps"]
    common = {c["uid"] for c in before["release.json"]["concepts"]} & {c["uid"] for c in now["release.json"]["concepts"]}
    reasons = []
    for gap, text in (("fuentes", "perdieron sus fuentes"), ("secciones", "perdieron secciones")):
        n = sum(1 for u in common if gap in b.get(u, []) and gap not in a.get(u, []))
        if n:
            reasons.append(f"{n} notas {text}")
    return reasons
