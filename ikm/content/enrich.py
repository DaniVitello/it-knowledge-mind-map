# -*- coding: utf-8 -*-
"""C4b — Deterministic enrichment of the connections.

Works on the files of a release (just built or already published) and uses only
what the notes say: every type and every explanation cites the chunk it comes
from. No model and no network. What a person approved takes priority:
reviewed > prerequisite > typed > untyped. One relation remains per pair.

`A prerequisite B` reads "A is a prerequisite of B".
"""
from __future__ import annotations

import copy
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from ikm.content.derived_data import compute_graph_positions
from ikm.content.gaps import load_missing, build_knowledge
from ikm.content.graph_health import measure, has_explanation
from ikm.content.relations import VALID_TYPES, apply_curated_explanations
from ikm.content.release_files import add_neighbors, build_graph_json
from ikm.content.sources import is_real_url, extract_sources
from ikm.content.vocabulary import Vocabulary, name_key, read_yaml
from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import relation_uid
from ikm.contracts.release import Relation
from ikm.contracts.text import normalize

CURATED_DIR = Path(__file__).resolve().parent / "curated"

_CONNECTION = re.compile(r"^\s*[-*]\s+\*\*(.+?)\*\*\s*(.*)$")
_PREREQUISITE = re.compile(r"pre-?r+equisitos?\W*(.+)$", re.IGNORECASE)
_LINK = re.compile(r"\[\[([^\]|#]+)")

VERBS = {
    "depends_on": r"dependen? de|se apoyan? en|se basan? en|se construyen? sobre|requieren?|necesitan?",
    "uses": r"usan?|utilizan?|emplean?",
    "implements": r"implementan?",
    "complements": r"complementan?",
    "communicates_with": r"se comunican? con",
    "specializes": r"es un tipo de|es una forma de|es un caso (?:particular|especial) de|especializan? (?:a )?",
    "applied_in": r"se aplican? (?:en|a)|se (?:usan?|utilizan?) en",
}

_VERBS_RE = {t: re.compile(rf"(?<![a-z0-9])(?:{v})(?= )") for t, v in VERBS.items()}


class RelationEvidence(NamedTuple):
    source: str
    target: str
    relation_type: str
    text: str
    chunk: Optional[str]


def _starts_with(text: str, names: List[str], hops: int) -> bool:
    """`text` names one of `names` after at most `hops` words."""
    for _ in range(hops + 1):
        text = text.lstrip(" ,:`*\"(")
        for n in names:
            if text.startswith(n) and not re.match(r"[a-z0-9]", text[len(n):len(n) + 1]):
                return True
        m = re.match(r"[a-z0-9]+ ", text)
        if not m:
            return False
        text = text[m.end():]
    return False


def _ends_with(text: str, names: List[str], hops: int) -> bool:
    for _ in range(hops + 1):
        text = text.rstrip(" ,:`*\")")
        for n in names:
            if text.endswith(n) and not re.search(r"[a-z0-9]$", text[:-len(n)]):
                return True
        m = re.search(r" [a-z0-9]+$", text)
        if not m or re.search(r" (?:no|nunca|sin|ni|se)$", text):
            return False
        text = text[:m.start()]
    return False


def _explicit_type(phrase: str, a: List[str], b: List[str], a_is_subject: bool) -> Optional[str]:
    """Type of `a -> b` if the phrase says "A <verb> B"; never by approximation.

    `a_is_subject`: the phrase talks about A, so it may start with the verb.
    The impersonal form ("se implementa como") reverses the meaning: it does not count.
    """
    for relation_type, verbs in _VERBS_RE.items():
        for m in verbs.finditer(phrase):
            before = phrase[:m.start()]
            if re.search(r"\b(?:no|nunca|sin|ni|se)\s*$", before):
                continue
            subject = (a_is_subject and not before.strip()) or _ends_with(before, a, 1)
            if subject and _starts_with(phrase[m.end():], b, 3):
                return relation_type
    return None


def _chunk_for(chunks: Dict[Tuple[str, str], List[Dict[str, Any]]], uid: str, section: str, line: str) -> Optional[str]:
    items = chunks.get((uid, section)) or []
    return next((c["chunk_id"] for c in items if line in c["text"]), items[0]["chunk_id"] if items else None)


def _mine_evidence(concept_pages: Dict[str, Dict[str, Any]], voc: Vocabulary, chunks: Any, report: Dict[str, Any]) -> List[RelationEvidence]:
    evidence_items: List[RelationEvidence] = []
    missing, ambiguous_items = defaultdict(set), defaultdict(set)
    for uid in sorted(concept_pages):
        sections = concept_pages[uid].get("sections") or {}
        for line in (sections.get("conexiones") or "").splitlines():
            m = _CONNECTION.match(line)
            if not m:
                continue
            name = m.group(1).strip(" :")
            other, ambiguous = voc.search(name, uid)
            if other is None:
                (ambiguous_items if ambiguous else missing)[name].add(uid)
                continue
            if other == uid:
                continue
            rest = re.sub(r"^[\s:–—-]+", "", m.group(2)).replace("**", "")
            following = bool(m.group(2)) and not re.match(r"[:–—-]", m.group(2)) and not m.group(1).rstrip().endswith(":")
            text = (f"{name} {rest}" if following else f"{name}: {rest}").strip()
            phrase = re.sub(r"\s*/\s*", "/", normalize(rest))
            own, foreign = voc.names(uid), sorted({name_key(name), *voc.names(other)}, key=lambda n: (-len(n), n))
            chunk = _chunk_for(chunks, uid, "conexiones", line.strip())
            relation_type = _explicit_type(phrase, own, foreign, False)
            if relation_type:
                evidence_items.append(RelationEvidence(uid, other, relation_type, text, chunk))
                continue
            relation_type = _explicit_type(phrase, foreign, own, True)
            evidence_items.append(RelationEvidence(other, uid, relation_type, text, chunk) if relation_type
                              else RelationEvidence(uid, other, "untyped", text, chunk))
        for line in (sections.get("ruta_estudio") or "").splitlines():
            m = _PREREQUISITE.search(line.replace("**", ""))
            if not m:
                continue
            chunk = _chunk_for(chunks, uid, "ruta_estudio", line.strip())
            for previous in voc.mentions(m.group(1), uid):
                evidence_items.append(RelationEvidence(previous, uid, "prerequisite",
                                            f"Prerequisitos de {voc.title(uid)}: {m.group(1).strip()}", chunk))
            break
    report["conceptos_faltantes"] = {k: sorted(v) for k, v in sorted(missing.items())}
    report["ambiguos"] = {k: sorted(map(voc.title, v)) for k, v in sorted(ambiguous_items.items())}
    return evidence_items


def _clean_sources(concept_page: Dict[str, Any]) -> None:
    """Removes what an old release took for a source and was a code example."""
    cited = {f.url for f in extract_sources("\n".join(t for t in (concept_page.get("sections") or {}).values() if t))}
    detail = [f for f in concept_page.get("sources_detail") or []
               if is_real_url(f["url"]) and (f.get("title") or f["url"] in cited)]
    concept_page["sources_detail"], concept_page["sources"] = detail, [f["url"] for f in detail]


def _repair_links(rel: Dict[str, Any], voc: Vocabulary, by_folder: Dict[Tuple[str, str], str]) -> Tuple[str, str]:
    """Correct endpoints of a link: the cited folder tells which area it belongs to."""
    su, tu = rel["source_uid"], rel["target_uid"]
    m = _LINK.search((rel.get("explanation") or {}).get("text") or "")
    if not m or "/" not in m.group(1):
        return su, tu
    folder, name = m.group(1).split("/", 1)
    without_number = lambda s: re.sub(r"^\d+\s*-\s*", "", s.strip())  # noqa: E731
    key = re.sub(r"[^a-z0-9]+", " ", normalize(without_number(name))).strip()
    area = re.sub(r"[^a-z0-9]+", " ", normalize(without_number(folder))).strip()
    correct = by_folder.get((area, key))
    if correct is None or correct in (su, tu):
        return su, tu
    same = lambda u: re.sub(r"[^a-z0-9]+", " ", normalize(voc.title(u))).strip() == key  # noqa: E731
    if same(tu):
        return su, correct
    return (correct, tu) if same(su) else (su, tu)


def _load_curated_links(data: Dict[str, Any], voc: Vocabulary) -> Dict[frozenset, Dict[str, Any]]:
    out: Dict[frozenset, Dict[str, Any]] = {}
    for e in data.get("links") or []:
        if e.get("status") != "approved":
            continue
        a, b = (voc.uid_for_key(e.get(k), "links.yml") for k in ("source", "target"))
        relation_type = e.get("type") or "untyped"
        if relation_type not in VALID_TYPES or not (e.get("text") or "").strip():
            raise AbortStage("curated_link_invalid", stage="C4b", detail={
                "enlace": f"{e.get('source')} -> {e.get('target')}", "motivo": "hace falta `text` y un `type` valido"})
        out[frozenset((a, b))] = {"source_uid": a, "target_uid": b, "type": relation_type, "type_basis": "reviewed",
                                  "explanation": {"text": e["text"].strip(), "status": "authored", "evidence_chunk_ids": []}}
    return out


def _pick_best(previous: Optional[Dict[str, Any]], evs: List[RelationEvidence], pair: Tuple[str, str]) -> Dict[str, Any]:
    """One relation built from everything known about the pair."""
    if previous and (previous.get("type_basis") == "reviewed"
                   or (previous.get("explanation") or {}).get("status") in ("reviewed", "authored")):
        return previous
    pre = [e for e in evs if e.relation_type == "prerequisite"]
    if len({e.source for e in pre}) > 1:
        evs = [e for e in evs if e.relation_type != "prerequisite"] or [pre[0]._replace(relation_type="untyped")]
        pre = []
    typed_relations = [e for e in evs if e.relation_type not in ("prerequisite", "untyped")]
    main_evidence = (pre or typed_relations or evs or [None])[0]
    if main_evidence is None:
        # It only appears in 'Relacionados': the link exists, the explanation does not.
        exp = previous.get("explanation") if has_explanation(previous) else None
        return {"source_uid": pair[0], "target_uid": pair[1], "type": "untyped", "type_basis": "none", "explanation": exp}
    chunks = [e.chunk for e in [main_evidence, *evs] if e.chunk]
    return {
        "source_uid": main_evidence.source, "target_uid": main_evidence.target, "type": main_evidence.relation_type,
        "type_basis": "none" if main_evidence.relation_type == "untyped" else "explicit",
        "explanation": {"text": main_evidence.text, "status": "quoted", "evidence_chunk_ids": list(dict.fromkeys(chunks))},
    }


def enrich(payloads: Dict[str, Any], curated_dir: Path = CURATED_DIR) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(new release files, report). Does not modify the input."""
    out = copy.deepcopy(payloads)
    curated_dir = Path(curated_dir)
    index = out["release.json"]["concepts"]
    concept_pages = {p[len("concepts/"):-len(".json")]: f for p, f in out.items() if p.startswith("concepts/")}
    voc = Vocabulary(index, read_yaml(curated_dir / "aliases.yml"))
    areas = {a["uid"]: re.sub(r"[^a-z0-9]+", " ", normalize(a["name"])).strip() for a in out["areas.json"]}
    by_folder = {(areas.get(c["area_uid"], ""), re.sub(r"[^a-z0-9]+", " ", normalize(c["title"])).strip()): c["uid"]
                   for c in index}
    chunks: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for ch in out["chunks.json"]:
        chunks[(ch["entity_uid"], ch["section"])].append(ch)

    report: Dict[str, Any] = {"antes": measure([c["uid"] for c in index], out["relations.json"])}
    by_pair: Dict[Tuple[str, str], List[RelationEvidence]] = defaultdict(list)
    previous_items: Dict[Tuple[str, str], Dict[str, Any]] = {}
    repaired = 0
    for rel in out["relations.json"]:
        su, tu = _repair_links(rel, voc, by_folder)
        repaired += (su, tu) != (rel["source_uid"], rel["target_uid"])
        if su != tu:
            previous_items.setdefault(tuple(sorted((su, tu))), {**rel, "source_uid": su, "target_uid": tu})
    for ev in _mine_evidence(concept_pages, voc, chunks, report):
        by_pair[tuple(sorted((ev.source, ev.target)))].append(ev)
    approved = _load_curated_links(read_yaml(curated_dir / "links.yml"), voc)

    relations: List[Relation] = []
    area_of = {c["uid"]: c.get("area_uid") for c in index}
    for pair in sorted({*previous_items, *by_pair, *(tuple(sorted(p)) for p in approved)}):
        d = approved.get(frozenset(pair)) or _pick_best(previous_items.get(pair), by_pair.get(pair, []), pair)
        su, tu = d["source_uid"], d["target_uid"]
        relations.append(Relation(
            uid=relation_uid(su, tu), source_uid=su, target_uid=tu, type=d["type"], type_basis=d["type_basis"],
            explanation=d.get("explanation"), cross_area=area_of.get(su) != area_of.get(tu)))
    apply_curated_explanations(relations, curated_dir / "relation-explanations.yml")
    relations.sort(key=lambda r: r.uid)

    for c in index:
        c["aliases"] = voc.alias[c["uid"]]
        if c["uid"] in concept_pages:
            concept_pages[c["uid"]]["aliases"] = c["aliases"]
            _clean_sources(concept_pages[c["uid"]])
    add_neighbors(concept_pages, relations)
    positions = compute_graph_positions(relations, index)
    out["relations.json"] = [r.model_dump(mode="json") for r in relations]
    out["graph-positions.json"] = positions
    out["graph.json"] = build_graph_json(positions, relations)
    out["release.json"]["counts"]["relations"] = len(relations)

    out["knowledge.json"] = build_knowledge(out, voc, report["conceptos_faltantes"], load_missing(curated_dir))
    report["conceptos_faltantes"] = {k: sorted(map(voc.title, v)) for k, v in report["conceptos_faltantes"].items()}

    report["enlaces_reparados"] = repaired
    report["prerequisitos_contradictorios"] = sorted(
        sorted(map(voc.title, pair)) for pair, evs in by_pair.items()
        if len({e.source for e in evs if e.relation_type == "prerequisite"}) > 1)
    report["ahora"] = measure([c["uid"] for c in index], out["relations.json"])
    return out, report
