# -*- coding: utf-8 -*-
"""Tests de la auditoria de conexiones (observabilidad, sin vault real)."""
from __future__ import annotations

import re

from ikm.tools.relation_audit import (
    SECCIONES, _clase, _contenedores, _menciones, _menciones_por_seccion,
    _patron, _terminos_compartidos, escribir_reportes, perfil_conexion,
    render_csv, render_markdown, resumir,
)


def _ficha(uid, titulo, area, secciones=None, aliases=None):
    secs = {s: "" for s in SECCIONES}
    secs.update(secciones or {})
    return {"uid": uid, "title": titulo, "area_uid": area,
            "aliases": aliases or [], "sections": secs}


def _rel(a, b, uid="r_" + "a" * 64):
    return {"uid": uid, "source_uid": a, "target_uid": b,
            "explanation": {"text": "x", "status": "quoted"}}


def _perfil(a, b, dirigidas=None):
    conceptos = {a["uid"]: a, b["uid"]: b}
    cont = _contenedores([n for c in conceptos.values() for n in (c["title"],)])
    return perfil_conexion(_rel(a["uid"], b["uid"]), conceptos, {}, {}, cont, dirigidas)


def test_patron_tolera_tildes_y_mayusculas():
    pat = _patron("Programación")
    assert re.search(pat, "PROGRAMACION en serio", re.I)
    assert re.search(pat, "programación en serio", re.I)
    assert not re.search(pat, "miprogramacion", re.I)
    assert not re.search(pat, "programacionX", re.I)


def test_mencion_no_cuenta_dentro_de_titulo_mas_largo():
    cont = _contenedores(["HTTP", "HTTP Methods"])
    assert _menciones("HTTP Methods es una nota", ["HTTP"], cont) == []
    assert _menciones("HTTP define el protocolo", ["HTTP"], cont) == [0]


def test_menciones_por_seccion_registra_seccion_y_oracion():
    a = _ficha("c_A", "HTTP", "backend",
               {"conexiones": "- **TCP**: HTTP se apoya en TCP para entregar."})
    b = _ficha("c_B", "TCP", "networking")
    cont = _contenedores(["HTTP", "TCP"])
    ms = _menciones_por_seccion(a, b, cont)
    assert len(ms) == 1
    assert ms[0]["seccion"] == "conexiones"
    assert "se apoya en TCP" in ms[0]["oracion"]


def test_terminos_compartidos_excluye_titulos_y_stopwords():
    a = _ficha("c_A", "HTTP", "backend",
               {"ideas_clave": "HTTP usa TCP para enviar mensajes fiables"})
    b = _ficha("c_B", "TCP", "networking",
               {"ideas_clave": "TCP transporta mensajes fiables sobre IP"})
    term = _terminos_compartidos(a, b, ["HTTP", "TCP"])
    assert "mensajes" in term and "fiables" in term
    assert "http" not in term and "tcp" not in term and "para" not in term


def test_clase_evidencia():
    assert _clase([{"x": 1}], [{"x": 1}]) == "ambas_partes"
    assert _clase([{"x": 1}], []) == "una_parte"
    assert _clase([], []) == "solo_estructura"


def test_perfil_titulo_duplicado_y_contenido_identico():
    a = _ficha("c_A", "HTTP", "backend",
               {"objetivo": "texto generico", "ideas_clave": "texto generico",
                "detalles": "texto generico", "errores_comunes": "texto generico",
                "estado_actual": "texto generico"})
    b = _ficha("c_B", "HTTP", "networking",
               {"objetivo": "texto generico", "ideas_clave": "texto generico",
                "detalles": "texto generico", "errores_comunes": "texto generico",
                "estado_actual": "texto generico"})
    p = _perfil(a, b, dirigidas={(a["uid"], b["uid"])})
    assert p["mismo_titulo"] is True
    assert p["misma_area"] is False
    assert "titulo_duplicado" in p["diagnostico"]
    assert "contenido_identico" in p["diagnostico"]
    assert p["clase"] == "solo_estructura"
    assert p["prioridad"] == "alta"
    assert p["dirigida_source_target"] is True
    assert p["dirigida_target_source"] is False


def test_perfil_direccion_y_una_cara():
    a = _ficha("c_A", "HTTP", "backend",
               {"conexiones": "- **TCP**: HTTP se apoya en TCP."})
    b = _ficha("c_B", "TCP", "networking")
    p = _perfil(a, b, dirigidas=set())
    assert p["clase"] == "una_parte"
    assert p["conexiones_source"]
    assert p["conexiones_target"] == []
    assert p["dirigida_source_target"] is False
    assert p["dirigida_target_source"] is False


def _perfiles_de_ejemplo():
    a = _ficha("c_A", "HTTP", "backend", {"conexiones": "- **TCP**: HTTP se apoya en TCP."})
    b = _ficha("c_B", "TCP", "networking", {"ruta_estudio": "1. Prerequisitos: HTTP"})
    c = _ficha("c_C", "SQL", "database", {"objetivo": "SQL consulta datos."})
    d = _ficha("c_D", "Indexes", "database", {"objetivo": "Indexes aceleran consultas."})
    return [_perfil(a, b), _perfil(c, d), _perfil(a, c)]


def test_resumen_coherente():
    perfiles = _perfiles_de_ejemplo()
    res = resumir(perfiles, "2026-01-01-test")
    assert res["total"] == 3
    assert sum(res["por_clase"].values()) == 3
    assert sum(res["por_prioridad"].values()) == 3
    assert res["release_id"] == "2026-01-01-test"
    assert len(res["sin_mencion"]) == res["por_clase"].get("solo_estructura", 0)
    assert sum(x["conexiones"] for x in res["pares_de_area"]) == res["cross_area"]
    assert sum(res["conexiones_internas_por_area"].values()) == res["misma_area"]


def test_render_markdown_y_csv():
    perfiles = _perfiles_de_ejemplo()
    res = resumir(perfiles, "rel")
    md = render_markdown(perfiles, res)
    assert "## Resumen" in md
    assert "## Conexiones entre areas (cross-area)" in md
    assert "## Conexiones sin mencion textual" in md
    assert "## Hubs" in md
    csv_txt = render_csv(perfiles)
    assert csv_txt.splitlines()[0].startswith("uid,")
    assert "par_de_areas" in csv_txt.splitlines()[0]
    assert len(csv_txt.strip().splitlines()) == len(perfiles) + 1


def test_escritura_determinista(tmp_path):
    perfiles = _perfiles_de_ejemplo()
    res = resumir(perfiles, "rel")
    escribir_reportes(perfiles, res, tmp_path)
    primero = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    escribir_reportes(perfiles, res, tmp_path)
    segundo = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert primero == segundo
    assert set(primero) == {"report.json", "report.md", "report.csv"}
    assert not list(tmp_path.glob("*.tmp"))
