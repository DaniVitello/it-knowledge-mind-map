# -*- coding: utf-8 -*-
"""C4b — Conexiones: enlaces por carpeta, evidencia citada, tipos y salud del grafo."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from ikm.content.enrich import enriquecer
from ikm.content.graph import resolver_links
from ikm.content.graph_health import comparar, medir
from ikm.content.identity import asignar_uids
from ikm.content.relations import colapsar_reciprocas
from ikm.content.schemas import ParsedConcept, WikiLink
from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import uid_relacion
from ikm.contracts.release import Relation, RelationType, TypeBasis

AREAS = [("backend", "Backend"), ("networking", "Networking & Internet"), ("database", "Database")]


def _uid(n: int) -> str:
    return f"c_{n:010d}"


def _release(conceptos, relaciones=()):
    """conceptos: (n, titulo, area, conexiones, prerequisitos)."""
    fichas, indice, chunks = {}, [], []
    for n, titulo, area, conexiones, pre in conceptos:
        uid = _uid(n)
        secciones = {"objetivo": f"Entender {titulo}", "conexiones": conexiones,
                     "ruta_estudio": f"1. **Prerequisitos**: {pre}\n2. Practicar" if pre else None}
        base = {"uid": uid, "title": titulo, "slug": titulo.lower(), "area_uid": area, "numero": n}
        indice.append({**base, "marks_count": 0, "sections_missing": []})
        fichas[f"concepts/{uid}.json"] = {**base, "aliases": [], "sections": secciones, "related_uids": []}
        chunks += [{"chunk_id": f"{uid}#{s}#0", "entity_uid": uid, "section": s, "text": t}
                   for s, t in secciones.items() if t]
    return {
        "release.json": {"schema_version": 1, "counts": {"relations": len(relaciones)}, "concepts": indice,
                         "areas": [{"uid": u, "name": n, "order": i, "count": 1} for i, (u, n) in enumerate(AREAS)]},
        "areas.json": [{"uid": u, "name": n, "order": i, "count": 1} for i, (u, n) in enumerate(AREAS)],
        "relations.json": list(relaciones), "chunks.json": chunks, "graph.json": {"nodes": [], "edges": []},
        "graph-positions.json": {"nodes": [], "edges": []}, **fichas,
    }


def _link(a, b, texto):
    return Relation(uid=uid_relacion(_uid(a), _uid(b)), source_uid=_uid(a), target_uid=_uid(b),
                    explanation={"text": texto, "status": "quoted"}).model_dump(mode="json")


@pytest.fixture()
def curado(tmp_path) -> Path:
    (tmp_path / "aliases.yml").write_text("version: 1\ncanonical: {}\naliases: {}\n", encoding="utf-8")
    return tmp_path


def _rels(payloads):
    return {(r["source_uid"], r["target_uid"]): r for r in payloads["relations.json"]}


def test_repara_el_enlace_que_apuntaba_al_homonimo_de_otra_area(curado):
    p = _release([(1, "APIs", "backend", None, None), (2, "HTTP", "backend", None, None),
                  (3, "HTTP", "networking", None, None)],
                 [_link(1, 2, "[Relacionados] - [[05 - Networking & Internet/16 - HTTP|HTTP]]")])
    out, _ = enriquecer(p, curado)
    assert list(_rels(out)) == [(_uid(1), _uid(3))]
    assert out[f"concepts/{_uid(3)}.json"]["related_uids"] == [_uid(1)]
    assert out[f"concepts/{_uid(2)}.json"]["related_uids"] == []


def test_la_frase_de_conexiones_es_la_explicacion_citada(curado):
    p = _release([(1, "HTTP", "networking", "- **TCP**: HTTP se apoya en TCP para entregar en orden.", None),
                  (2, "TCP", "networking", None, None)])
    out, _ = enriquecer(p, curado)
    r = _rels(out)[(_uid(1), _uid(2))]
    assert r["type"] == "depends_on" and r["type_basis"] == "explicit"
    assert r["explanation"] == {"text": "TCP: HTTP se apoya en TCP para entregar en orden.", "status": "quoted",
                                "evidence_chunk_ids": [f"{_uid(1)}#conexiones#0"]}
    edge = out["graph.json"]["edges"][0]
    assert (edge["type"], edge["has_explanation"]) == ("depends_on", True)
    assert out["release.json"]["counts"]["relations"] == 1


@pytest.mark.parametrize("frase,tipo,origen", [
    ("- **TCP**: es usado y causa demoras en la red.", "untyped", 1),
    ("- **TCP**: HTTP no depende de TCP en todos los casos.", "untyped", 1),
    ("- **TCP**: depende de routers intermedios.", "untyped", 1),
    ("- **TCP** complementa HTTP con entrega ordenada.", "complements", 2),
    ("- **TCP**: HTTP se implementa como TCP extendido.", "untyped", 1),
])
def test_solo_se_tipa_con_marca_explicita_entre_los_dos_conceptos(curado, frase, tipo, origen):
    p = _release([(1, "HTTP", "networking", frase, None), (2, "TCP", "networking", None, None)])
    (r,) = enriquecer(p, curado)[0]["relations.json"]
    assert r["type"] == tipo and r["source_uid"] == _uid(origen)


def test_los_prerequisitos_son_relaciones_dirigidas(curado):
    (curado / "aliases.yml").write_text(yaml.safe_dump({"aliases": {"database/SQL": ["consultas sql"]}}), encoding="utf-8")
    p = _release([(1, "Transactions", "database", "- **SQL**: agrupa sentencias.", "Consultas SQL y paciencia."),
                  (2, "SQL", "database", None, None)])
    out, _ = enriquecer(p, curado)
    r = _rels(out)[(_uid(2), _uid(1))]  # SQL es prerequisito de Transactions
    assert r["type"] == "prerequisite"
    assert r["explanation"]["evidence_chunk_ids"] == [f"{_uid(1)}#ruta_estudio#0", f"{_uid(1)}#conexiones#0"]
    assert out["release.json"]["concepts"][1]["aliases"] == ["consultas sql"]
    assert len(out["relations.json"]) == 1


def test_una_palabra_local_no_enlaza_desde_otra_area(curado):
    (curado / "aliases.yml").write_text("local: [eventos]\n", encoding="utf-8")
    p = _release([(1, "Colas", "backend", None, "programación orientada a eventos"), (2, "Eventos", "networking", None, None),
                  (3, "Sockets", "networking", None, "manejo de eventos")])
    out, _ = enriquecer(p, curado)
    assert list(_rels(out)) == [(_uid(2), _uid(3))]


def test_prerequisitos_contradictorios_no_se_afirman(curado):
    p = _release([(1, "TCP", "networking", None, "IP"), (2, "IP", "networking", None, "TCP")])
    out, informe = enriquecer(p, curado)
    assert [r["type"] for r in out["relations.json"]] == ["untyped"]
    assert informe["prerequisitos_contradictorios"] == [["IP", "TCP"]]


def test_un_nombre_ambiguo_no_se_enlaza(curado):
    p = _release([(1, "Cache", "database", "- **HTTP**: algo.\n- **Kubernetes**: algo.", None),
                  (2, "HTTP", "backend", None, None), (3, "HTTP", "networking", None, None)])
    out, informe = enriquecer(p, curado)
    assert out["relations.json"] == []
    assert informe["ambiguos"] == {"HTTP": ["Cache"]}
    assert informe["conceptos_faltantes"] == {"Kubernetes": ["Cache"]}


def test_lo_revisado_por_una_persona_manda(curado):
    p = _release([(1, "HTTP", "networking", "- **TCP**: HTTP depende de TCP.", None), (2, "TCP", "networking", None, None)])
    (curado / "relation-explanations.yml").write_text(yaml.safe_dump({"explanations": {
        uid_relacion(_uid(2), _uid(1)): {"text": "Revisada.", "type": "uses"}}}), encoding="utf-8")
    (r,) = enriquecer(p, curado)[0]["relations.json"]
    assert (r["type"], r["type_basis"], r["explanation"]["text"]) == ("uses", "reviewed", "Revisada.")


def test_sugerencias_aprobadas_se_publican_y_las_rechazadas_no_vuelven(curado):
    base = [(1, "HTTP", "networking", None, None), (2, "TCP", "networking", None, None), (3, "UDP", "networking", None, None)]
    (curado / "links.yml").write_text(yaml.safe_dump({"links": [
        {"source": "networking/HTTP", "target": "networking/TCP", "status": "approved", "type": "depends_on", "text": "HTTP viaja sobre TCP."},
        {"source": "networking/HTTP", "target": "networking/UDP", "status": "rejected"},
        {"source": "networking/TCP", "target": "networking/UDP", "status": "pending"}]}), encoding="utf-8")
    out, _ = enriquecer(_release(base), curado)
    (r,) = out["relations.json"]
    assert (r["type"], r["type_basis"], r["explanation"]["status"]) == ("depends_on", "reviewed", "authored")


def test_alias_de_un_concepto_inexistente_aborta(curado):
    (curado / "aliases.yml").write_text("aliases: {backend/Nada: [x]}\n", encoding="utf-8")
    with pytest.raises(AbortStage):
        enriquecer(_release([(1, "HTTP", "networking", None, None)]), curado)


def test_enriquecer_es_idempotente_y_no_muta_la_entrada(curado):
    p = _release([(1, "HTTP", "networking", "- **TCP**: HTTP usa TCP.", None), (2, "TCP", "networking", None, "HTTP")])
    una, _ = enriquecer(p, curado)
    assert p["relations.json"] == []
    assert enriquecer(una, curado)[0] == una


def test_la_salud_del_grafo_bloquea_regresiones():
    buena = medir([_uid(1), _uid(2)], [_link(1, 2, "HTTP usa TCP.")])
    peor = medir([_uid(1), _uid(2)], [])
    assert buena["aislados"] == 0 and buena["explicadas"] == 1 and buena["componentes"] == 1
    assert comparar(buena, buena) == []
    assert any("aislados" in m for m in comparar(buena, peor))
    assert any("conceptos" in m for m in comparar(buena, medir([_uid(1)], [])))


# --- Build desde el vault ----------------------------------------------------
def _nota(n, ruta, titulo, links=(), h=None):
    return ParsedConcept(note_id=f"n{n}", ruta=ruta, titulo=titulo, content_hash=h or f"h{n}", wikilinks=[
        WikiLink(destino_textual=d, seccion="Relacionados", oracion=d, offset=0, zona="relacionados") for d in links])


def test_el_build_resuelve_por_carpeta_y_por_cercania(tmp_path):
    notas = [_nota(1, "/v/03 - Backend/02 - HTTP.md", "HTTP"), _nota(2, "/v/05 - Networking/16 - HTTP.md", "HTTP"),
             _nota(3, "/v/03 - Backend/07 - APIs.md", "APIs", ["05 - Networking/16 - HTTP"]),
             _nota(4, "/v/03 - Backend/08 - Middleware.md", "Middleware", ["HTTP"])]
    ids = asignar_uids(notas, tmp_path / "reg.yml")
    uid = {c.parsed.note_id: c.uid for c in ids}
    rels, rotos = resolver_links(notas, ids, {})
    assert {(r.source_uid, r.target_uid) for r in rels} == {(uid["n3"], uid["n2"]), (uid["n4"], uid["n1"])}
    assert rotos == []


def test_una_nota_nueva_homonima_no_roba_la_identidad(tmp_path):
    reg = tmp_path / "reg.yml"
    vieja = _nota(1, "/v/A/HTTP.md", "HTTP")
    (uid,) = [c.uid for c in asignar_uids([vieja], reg)]
    r = {c.ruta: c.uid for c in asignar_uids([_nota(2, "/v/B/HTTP.md", "HTTP"), vieja], reg)}
    assert r["/v/A/HTTP.md"] == uid and r["/v/B/HTTP.md"] != uid


def test_colapsar_conserva_la_direccion_del_tipo():
    a, b = _uid(1), _uid(2)
    ida = Relation(uid=uid_relacion(a, b), source_uid=a, target_uid=b)
    vuelta = Relation(uid=uid_relacion(b, a), source_uid=b, target_uid=a, type=RelationType.uses, type_basis=TypeBasis.explicit)
    (r,) = colapsar_reciprocas([ida, vuelta])
    assert (r.source_uid, r.target_uid, r.type.value) == (b, a, "uses")
