# -*- coding: utf-8 -*-
"""C4b — Connections: links by folder, cited evidence, types and graph health."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from ikm.content.enrich import enrich
from ikm.content.graph import resolve_links
from ikm.content.graph_health import compare, measure
from ikm.content.identity import assign_uids
from ikm.content.relations import collapse_reciprocal
from ikm.content.schemas import ParsedConcept, WikiLink
from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import relation_uid
from ikm.contracts.release import Relation, RelationType, TypeBasis

AREAS = [("backend", "Backend"), ("networking", "Networking & Internet"), ("database", "Database")]


def _uid(n: int) -> str:
    return f"c_{n:010d}"


def _release(concepts, relations=()):
    """concepts: (n, title, area, connections, prerequisites)."""
    concept_pages, index, chunks = {}, [], []
    for n, title, area, connections, pre in concepts:
        uid = _uid(n)
        sections = {"objetivo": f"Entender {title}", "conexiones": connections,
                     "ruta_estudio": f"1. **Prerequisitos**: {pre}\n2. Practicar" if pre else None}
        base = {"uid": uid, "title": title, "slug": title.lower(), "area_uid": area, "numero": n}
        index.append({**base, "marks_count": 0, "sections_missing": []})
        concept_pages[f"concepts/{uid}.json"] = {**base, "aliases": [], "sections": sections, "related_uids": []}
        chunks += [{"chunk_id": f"{uid}#{s}#0", "entity_uid": uid, "section": s, "text": t}
                   for s, t in sections.items() if t]
    return {
        "release.json": {"schema_version": 1, "counts": {"relations": len(relations)}, "concepts": index,
                         "areas": [{"uid": u, "name": n, "order": i, "count": 1} for i, (u, n) in enumerate(AREAS)]},
        "areas.json": [{"uid": u, "name": n, "order": i, "count": 1} for i, (u, n) in enumerate(AREAS)],
        "relations.json": list(relations), "chunks.json": chunks, "graph.json": {"nodes": [], "edges": []},
        "graph-positions.json": {"nodes": [], "edges": []}, **concept_pages,
    }


def _link(a, b, text):
    return Relation(uid=relation_uid(_uid(a), _uid(b)), source_uid=_uid(a), target_uid=_uid(b),
                    explanation={"text": text, "status": "quoted"}).model_dump(mode="json")


@pytest.fixture()
def curated(tmp_path) -> Path:
    (tmp_path / "aliases.yml").write_text("version: 1\ncanonical: {}\naliases: {}\n", encoding="utf-8")
    return tmp_path


def _rels(payloads):
    return {(r["source_uid"], r["target_uid"]): r for r in payloads["relations.json"]}


def test_repairs_the_link_that_pointed_to_the_same_name_in_another_area(curated):
    p = _release([(1, "APIs", "backend", None, None), (2, "HTTP", "backend", None, None),
                  (3, "HTTP", "networking", None, None)],
                 [_link(1, 2, "[Relacionados] - [[05 - Networking & Internet/16 - HTTP|HTTP]]")])
    out, _ = enrich(p, curated)
    assert list(_rels(out)) == [(_uid(1), _uid(3))]
    assert out[f"concepts/{_uid(3)}.json"]["related_uids"] == [_uid(1)]
    assert out[f"concepts/{_uid(2)}.json"]["related_uids"] == []


def test_the_connections_sentence_is_the_quoted_explanation(curated):
    p = _release([(1, "HTTP", "networking", "- **TCP**: HTTP se apoya en TCP para entregar en orden.", None),
                  (2, "TCP", "networking", None, None)])
    out, _ = enrich(p, curated)
    r = _rels(out)[(_uid(1), _uid(2))]
    assert r["type"] == "depends_on" and r["type_basis"] == "explicit"
    assert r["explanation"] == {"text": "TCP: HTTP se apoya en TCP para entregar en orden.", "status": "quoted",
                                "evidence_chunk_ids": [f"{_uid(1)}#conexiones#0"]}
    edge = out["graph.json"]["edges"][0]
    assert (edge["type"], edge["has_explanation"]) == ("depends_on", True)
    assert out["release.json"]["counts"]["relations"] == 1


@pytest.mark.parametrize("phrase,relation_type,source", [
    ("- **TCP**: es usado y causa demoras en la red.", "untyped", 1),
    ("- **TCP**: HTTP no depende de TCP en todos los casos.", "untyped", 1),
    ("- **TCP**: depende de routers intermedios.", "untyped", 1),
    ("- **TCP** complementa HTTP con entrega ordenada.", "complements", 2),
    ("- **TCP**: HTTP se implementa como TCP extendido.", "untyped", 1),
])
def test_only_typed_with_an_explicit_marker_between_the_two_concepts(curated, phrase, relation_type, source):
    p = _release([(1, "HTTP", "networking", phrase, None), (2, "TCP", "networking", None, None)])
    (r,) = enrich(p, curated)[0]["relations.json"]
    assert r["type"] == relation_type and r["source_uid"] == _uid(source)


def test_prerequisites_are_directed_relations(curated):
    (curated / "aliases.yml").write_text(yaml.safe_dump({"aliases": {"database/SQL": ["consultas sql"]}}), encoding="utf-8")
    p = _release([(1, "Transactions", "database", "- **SQL**: agrupa sentencias.", "Consultas SQL y paciencia."),
                  (2, "SQL", "database", None, None)])
    out, _ = enrich(p, curated)
    r = _rels(out)[(_uid(2), _uid(1))]  # SQL is a prerequisite of Transactions
    assert r["type"] == "prerequisite"
    assert r["explanation"]["evidence_chunk_ids"] == [f"{_uid(1)}#ruta_estudio#0", f"{_uid(1)}#conexiones#0"]
    assert out["release.json"]["concepts"][1]["aliases"] == ["consultas sql"]
    assert len(out["relations.json"]) == 1


def test_a_local_word_does_not_link_from_another_area(curated):
    (curated / "aliases.yml").write_text("local: [eventos]\n", encoding="utf-8")
    p = _release([(1, "Colas", "backend", None, "programación orientada a eventos"), (2, "Eventos", "networking", None, None),
                  (3, "Sockets", "networking", None, "manejo de eventos")])
    out, _ = enrich(p, curated)
    assert list(_rels(out)) == [(_uid(2), _uid(3))]


def test_contradictory_prerequisites_are_not_asserted(curated):
    p = _release([(1, "TCP", "networking", None, "IP"), (2, "IP", "networking", None, "TCP")])
    out, report = enrich(p, curated)
    assert [r["type"] for r in out["relations.json"]] == ["untyped"]
    assert report["prerequisitos_contradictorios"] == [["IP", "TCP"]]


def test_an_ambiguous_name_is_not_linked(curated):
    p = _release([(1, "Cache", "database", "- **HTTP**: algo.\n- **Kubernetes**: algo.", None),
                  (2, "HTTP", "backend", None, None), (3, "HTTP", "networking", None, None)])
    out, report = enrich(p, curated)
    assert out["relations.json"] == []
    assert report["ambiguos"] == {"HTTP": ["Cache"]}
    assert report["conceptos_faltantes"] == {"Kubernetes": ["Cache"]}


def test_what_a_person_reviewed_takes_priority(curated):
    p = _release([(1, "HTTP", "networking", "- **TCP**: HTTP depende de TCP.", None), (2, "TCP", "networking", None, None)])
    (curated / "relation-explanations.yml").write_text(yaml.safe_dump({"explanations": {
        relation_uid(_uid(2), _uid(1)): {"text": "Revisada.", "type": "uses"}}}), encoding="utf-8")
    (r,) = enrich(p, curated)[0]["relations.json"]
    assert (r["type"], r["type_basis"], r["explanation"]["text"]) == ("uses", "reviewed", "Revisada.")


def test_approved_suggestions_are_published_and_rejected_ones_do_not_return(curated):
    base = [(1, "HTTP", "networking", None, None), (2, "TCP", "networking", None, None), (3, "UDP", "networking", None, None)]
    (curated / "links.yml").write_text(yaml.safe_dump({"links": [
        {"source": "networking/HTTP", "target": "networking/TCP", "status": "approved", "type": "depends_on", "text": "HTTP viaja sobre TCP."},
        {"source": "networking/HTTP", "target": "networking/UDP", "status": "rejected"},
        {"source": "networking/TCP", "target": "networking/UDP", "status": "pending"}]}), encoding="utf-8")
    out, _ = enrich(_release(base), curated)
    (r,) = out["relations.json"]
    assert (r["type"], r["type_basis"], r["explanation"]["status"]) == ("depends_on", "reviewed", "authored")


def test_alias_of_a_nonexistent_concept_aborts(curated):
    (curated / "aliases.yml").write_text("aliases: {backend/Nada: [x]}\n", encoding="utf-8")
    with pytest.raises(AbortStage):
        enrich(_release([(1, "HTTP", "networking", None, None)]), curated)


def test_enrich_is_idempotent_and_does_not_mutate_the_input(curated):
    p = _release([(1, "HTTP", "networking", "- **TCP**: HTTP usa TCP.", None), (2, "TCP", "networking", None, "HTTP")])
    first, _ = enrich(p, curated)
    assert p["relations.json"] == []
    assert enrich(first, curated)[0] == first


def test_graph_health_blocks_regressions():
    good = measure([_uid(1), _uid(2)], [_link(1, 2, "HTTP usa TCP.")])
    worse = measure([_uid(1), _uid(2)], [])
    assert good["aislados"] == 0 and good["explicadas"] == 1 and good["componentes"] == 1
    assert compare(good, good) == []
    assert any("aislados" in m for m in compare(good, worse))
    assert any("conceptos" in m for m in compare(good, measure([_uid(1)], [])))


# --- Build from the vault ----------------------------------------------------
def _note(n, path, title, links=(), h=None):
    return ParsedConcept(note_id=f"n{n}", ruta=path, titulo=title, content_hash=h or f"h{n}", wikilinks=[
        WikiLink(destino_textual=d, seccion="Relacionados", oracion=d, offset=0, zona="relacionados") for d in links])


def test_build_resolves_by_folder_and_by_proximity(tmp_path):
    notes = [_note(1, "/v/03 - Backend/02 - HTTP.md", "HTTP"), _note(2, "/v/05 - Networking/16 - HTTP.md", "HTTP"),
             _note(3, "/v/03 - Backend/07 - APIs.md", "APIs", ["05 - Networking/16 - HTTP"]),
             _note(4, "/v/03 - Backend/08 - Middleware.md", "Middleware", ["HTTP"])]
    ids = assign_uids(notes, tmp_path / "reg.yml")
    uid = {c.parsed.note_id: c.uid for c in ids}
    rels, broken = resolve_links(notes, ids, {})
    assert {(r.source_uid, r.target_uid) for r in rels} == {(uid["n3"], uid["n2"]), (uid["n4"], uid["n1"])}
    assert broken == []


def test_a_new_note_with_the_same_name_does_not_steal_the_identity(tmp_path):
    record = tmp_path / "reg.yml"
    old = _note(1, "/v/A/HTTP.md", "HTTP")
    (uid,) = [c.uid for c in assign_uids([old], record)]
    r = {c.ruta: c.uid for c in assign_uids([_note(2, "/v/B/HTTP.md", "HTTP"), old], record)}
    assert r["/v/A/HTTP.md"] == uid and r["/v/B/HTTP.md"] != uid


def test_collapsing_keeps_the_direction_of_the_type():
    a, b = _uid(1), _uid(2)
    ida = Relation(uid=relation_uid(a, b), source_uid=a, target_uid=b)
    round_trip = Relation(uid=relation_uid(b, a), source_uid=b, target_uid=a, type=RelationType.uses, type_basis=TypeBasis.explicit)
    (r,) = collapse_reciprocal([ida, round_trip])
    assert (r.source_uid, r.target_uid, r.type.value) == (b, a, "uses")
