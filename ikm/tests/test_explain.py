# -*- coding: utf-8 -*-
"""Tests del motor de explicaciones de conexiones (determinista, sin modelo)."""
from __future__ import annotations

from ikm.content.explain import (
    SECCIONES,
    explicar_relacion,
    explicar_relaciones,
    terminos_compartidos,
    validar_borrador,
    validar_explicacion,
)
from ikm.content.textmatch import contenedores_de, nombres_de
from ikm.tools.explain_relations import (
    PROMPT_VERSION,
    _normalizar_salida,
    construir_entradas,
    construir_mensajes,
    contexto_relevante,
    secciones_texto,
)


def _ficha(uid, titulo, area, secciones=None, aliases=None):
    secs = {s: "" for s in SECCIONES}
    secs.update(secciones or {})
    return {"uid": uid, "title": titulo, "area_uid": area,
            "aliases": aliases or [], "sections": secs}


def _rel(a, b, uid="r_" + "a" * 64):
    return {"uid": uid, "source_uid": a["uid"], "target_uid": b["uid"]}


def _exp(a, b, areas=None):
    return explicar_relacion(_rel(a, b), {a["uid"]: a, b["uid"]: b}, areas or {})


def test_vista_usa_conexiones_y_queda_quoted():
    a = _ficha("c_A", "HTTP", "backend",
               {"conexiones": "- **TCP**: HTTP se apoya en TCP para entregar."})
    b = _ficha("c_B", "TCP", "networking")
    exp = _exp(a, b)
    assert exp["views"]["source"]["text"] == "HTTP se apoya en TCP para entregar."
    assert exp["views"]["source"]["status"] == "quoted"
    assert exp["status"] == "derived"  # la otra vista no es cita


def test_perspectiva_no_cruza_texto_entre_notas():
    a = _ficha("c_A", "HTTP", "backend", {"conexiones": "- HTTP habla con TCP."})
    b = _ficha("c_B", "TCP", "networking", {"objetivo": "TCP transporta mensajes de HTTP."})
    exp = _exp(a, b)
    assert "transporta" not in exp["views"]["source"]["text"]
    assert "transporta" in exp["views"]["target"]["text"]
    assert exp["views"]["source"]["text"] != exp["views"]["target"]["text"]


def test_gemelos_core_y_vistas_por_area():
    sec = {"objetivo": "texto generico compartido", "ideas_clave": "otro texto generico"}
    a = _ficha("c_A", "SQL", "database", sec)
    b = _ficha("c_B", "SQL", "backend", sec)
    areas = {"database": "Database & Data Analytics", "backend": "Backend"}
    exp = _exp(a, b, areas)
    assert exp["core"] == "Mismo concepto, dos areas: Database & Data Analytics y Backend."
    assert exp["views"]["source"]["text"].startswith("Mismo nombre")
    assert "Backend" in exp["views"]["source"]["text"]
    assert "Database & Data Analytics" in exp["views"]["target"]["text"]


def test_sin_evidencia_declara_silencio():
    a = _ficha("c_A", "Alfa", "area1", {"objetivo": "Explica variables y tipos."})
    b = _ficha("c_B", "Beta", "area2", {"objetivo": "Cubre redes y protocolos."})
    exp = _exp(a, b)
    assert "No menciona a Beta" in exp["views"]["source"]["text"]
    assert "No menciona a Alfa" in exp["views"]["target"]["text"]
    assert exp["core"].startswith("Sin texto compartido")


def test_ruta_estudio_se_cita_con_quoted():
    a = _ficha("c_A", "HTTP", "backend",
               {"ruta_estudio": "1. Prerequisitos: comprension de TCP y puertos."})
    b = _ficha("c_B", "TCP", "networking", {"objetivo": "Transporte confiable."})
    exp = _exp(a, b)
    assert "Prerequisitos" in exp["views"]["source"]["text"]
    assert "TCP" in exp["views"]["source"]["text"]
    assert exp["views"]["source"]["status"] == "quoted"


def test_terminos_compartidos_como_fallback():
    a = _ficha("c_A", "HTTP", "backend", {"ideas_clave": "mensajes fiables con formato"})
    b = _ficha("c_B", "TCP", "networking", {"ideas_clave": "mensajes fiables entre extremos"})
    assert "mensajes" in terminos_compartidos(a, b, ["HTTP", "TCP"])
    exp = _exp(a, b)
    assert "Comparte con TCP" in exp["views"]["source"]["text"]
    assert exp["core"].startswith("Comparten")


def test_determinista():
    a = _ficha("c_A", "HTTP", "backend", {"conexiones": "- HTTP usa TCP."})
    b = _ficha("c_B", "TCP", "networking", {"objetivo": "TCP entrega."})
    assert (explicar_relaciones([_rel(a, b)], {a["uid"]: a, b["uid"]: b}) ==
            explicar_relaciones([_rel(a, b)], {a["uid"]: a, b["uid"]: b}))


def test_validar_acepta_explicacion_real():
    a = _ficha("c_A", "HTTP", "backend",
               {"conexiones": "- **TCP**: HTTP se apoya en TCP para entregar."})
    b = _ficha("c_B", "TCP", "networking", {"objetivo": "TCP transporta segmentos."})
    exp = _exp(a, b)
    assert validar_explicacion(exp, a, b) == []


def test_validar_detecta_termino_inventado():
    a = _ficha("c_A", "HTTP", "backend", {"objetivo": "HTTP habla con servidores."})
    b = _ficha("c_B", "TCP", "networking", {"objetivo": "TCP entrega segmentos."})
    exp = {
        "core": "Comparten red.",
        "views": {
            "source": {"text": "Esto usa Kubernetes para todo.", "status": "derived"},
            "target": {"text": "No menciona a HTTP.", "status": "derived"},
        },
    }
    problemas = validar_explicacion(exp, a, b)
    assert any("Kubernetes" in p for p in problemas)


def _par_http_tcp():
    a = _ficha("c_A", "HTTP", "backend", {
        "objetivo": "HTTP transfiere hipertexto con peticiones y respuestas.",
        "conexiones": "- HTTP usa TCP para entregar peticiones en orden.",
        "como_funciona": "El cliente envia una peticion y el servidor responde.",
    })
    b = _ficha("c_B", "TCP", "networking", {
        "objetivo": "TCP transporta segmentos con entrega confiable y ordenada.",
        "como_funciona": "TCP abre una conexion sobre IP con handshake y confirma recepcion.",
    })
    return a, b


def _borrador_ok(**cambios):
    base = {
        "summary": "HTTP necesita la entrega ordenada y confiable que TCP garantiza.",
        "why": "HTTP transfiere hipertexto con peticiones, pero no garantiza orden.",
        "how": "El cliente envia peticiones sobre una conexion TCP con handshake "
               "y cada segmento se entrega en orden.",
        "when": "Cuando una aplicacion web transfiere paginas y necesita respuesta confiable.",
        "clarify": None,
        "from_source": "HTTP envia peticiones y espera respuestas del servidor.",
        "from_target": "TCP transporta segmentos con handshake y confirma recepcion.",
        "terms": ["peticiones", "entrega"],
        "type_proposal": "depends_on",
        "confidence": 0.9,
    }
    base.update(cambios)
    return base


def test_validar_borrador_acepta_borrador_real():
    a, b = _par_http_tcp()
    assert validar_borrador(_borrador_ok(), a, b) == []


def test_validar_borrador_detecta_circularidad():
    a, b = _par_http_tcp()
    problemas = validar_borrador(_borrador_ok(summary="HTTP y TCP estan relacionados."), a, b)
    assert any(p.startswith("V4") for p in problemas)


def test_validar_borrador_detecta_how_vago():
    a, b = _par_http_tcp()
    problemas = validar_borrador(_borrador_ok(how="Ambos se complementan entre si."), a, b)
    assert any(p.startswith("V6") for p in problemas)


def test_validar_borrador_detecta_when_vago():
    a, b = _par_http_tcp()
    problemas = validar_borrador(_borrador_ok(when="Es util saberlo."), a, b)
    assert any(p.startswith("V7") for p in problemas)


def test_validar_borrador_detecta_capsula_excedida():
    a, b = _par_http_tcp()
    largo = " ".join(["peticion"] * 35)
    problemas = validar_borrador(_borrador_ok(summary=largo), a, b)
    assert any(p.startswith("V9") for p in problemas)


def test_validar_borrador_detecta_invento_y_cruce_de_perspectiva():
    a, b = _par_http_tcp()
    problemas = validar_borrador(
        _borrador_ok(from_source="HTTP usa Kubernetes en produccion."), a, b)
    assert any("Kubernetes" in p for p in problemas)
    # IP solo existe en la nota B: usarlo en from_source es cruce de perspectiva.
    problemas = validar_borrador(
        _borrador_ok(from_source="HTTP corre sobre IP en cada peticion."), a, b)
    assert any(p.startswith("V3") and "IP" in p for p in problemas)


def test_validar_borrador_sin_evidencia_debe_declararlo():
    a, b = _par_http_tcp()
    problemas = validar_borrador(_borrador_ok(), a, b, con_evidencia=False)
    assert any(p.startswith("V8") for p in problemas)
    declarado = _borrador_ok(
        summary="Sin evidencia textual: ninguna nota menciona el vinculo entre ambos.")
    problemas = validar_borrador(declarado, a, b, con_evidencia=False)
    assert not any(p.startswith("V8") for p in problemas)


def test_validar_detecta_cita_fuera_de_su_nota():
    a = _ficha("c_A", "HTTP", "backend", {"objetivo": "HTTP habla con servidores."})
    b = _ficha("c_B", "TCP", "networking", {"objetivo": "TCP entrega segmentos."})
    exp = {
        "core": "Comparten red.",
        "views": {
            "source": {"text": "TCP entrega segmentos.", "status": "quoted"},
            "target": {"text": "TCP entrega segmentos.", "status": "derived"},
        },
    }
    problemas = validar_explicacion(exp, a, b)
    assert any("cita no encontrada en su propia nota" in p for p in problemas)


# --- T-006: contexto reducido por llamada (sin modelo, solo fixtures) ---

_RELLENO_LARGO = ("Texto de fondo sin vinculo alguno, solo material "
                  "extenso para alargar la nota. " * 30)


def _entradas_contexto(a, b, citas_a=None, citas_b=None):
    conceptos = {a["uid"]: a, b["uid"]: b}
    contenedores = contenedores_de(
        n for c in conceptos.values() for n in nombres_de(c))
    reglas = {"views": {
        "source": {"evidence": list(citas_a or [])},
        "target": {"evidence": list(citas_b or [])},
    }}
    return construir_entradas(
        _rel(a, b), conceptos,
        {"backend": "Backend", "networking": "Networking"}, "modelo-x",
        framing={"backend": "Framing backend corto.",
                 "networking": "Framing networking."},
        contenedores=contenedores, reglas=reglas)


def _par_largo_con_menciones():
    cita_a = "HTTP usa TCP para entregar peticiones en orden."
    cita_b = "TCP transporta segmentos de HTTP con entrega ordenada."
    a = _ficha("c_A", "HTTP", "backend", {
        "objetivo": "HTTP transfiere hipertexto con peticiones y respuestas.",
        "ideas_clave": "Peticiones, respuestas y cabeceras.",
        "como_funciona": _RELLENO_LARGO,
        "detalles": _RELLENO_LARGO + "\n" + cita_a + "\n" + _RELLENO_LARGO,
        "ejemplo_minimo": _RELLENO_LARGO,
    })
    b = _ficha("c_B", "TCP", "networking", {
        "objetivo": "TCP transporta segmentos en una red.",
        "ideas_clave": "Segmentos, orden y confirmacion de recepcion.",
        "como_funciona": _RELLENO_LARGO,
        "detalles": _RELLENO_LARGO + "\n" + cita_b + "\n" + _RELLENO_LARGO,
        "ejemplo_minimo": _RELLENO_LARGO,
    })
    return a, b, cita_a, cita_b


def test_contexto_relevante_reduce_prompt_y_conserva_menciones_y_cita():
    a, b, cita_a, cita_b = _par_largo_con_menciones()
    entradas = _entradas_contexto(a, b, [cita_a], [cita_b])
    # Largo anterior: mismas entradas pero con la nota truncada actual.
    entradas_previas = dict(entradas)
    entradas_previas["secciones_a"] = secciones_texto(a)
    entradas_previas["secciones_b"] = secciones_texto(b)
    largo_previo = sum(len(m["content"])
                       for m in construir_mensajes(entradas_previas))
    mensajes = construir_mensajes(entradas)
    largo_nuevo = sum(len(m["content"]) for m in mensajes)
    assert largo_nuevo <= 0.6 * largo_previo
    # Objetivo + ideas acotados, mencion y cita en cada nota.
    assert "HTTP transfiere hipertexto" in entradas["secciones_a"]
    assert "Peticiones, respuestas y cabeceras." in entradas["secciones_a"]
    assert cita_a in entradas["secciones_a"]
    assert "TCP transporta segmentos en una red." in entradas["secciones_b"]
    assert cita_b in entradas["secciones_b"]
    # El framing del area sigue en el prompt (sin cambios).
    assert "Framing backend corto." in mensajes[1]["content"]


def test_sin_mencion_usa_fallback_nota_truncada():
    relleno = "Texto de fondo sin vinculo alguno. " * 120
    a = _ficha("c_A", "Alfa", "backend", {
        "objetivo": "Alfa estudia variables y tipos.",
        "como_funciona": relleno,
        "detalles": relleno,
    })
    b = _ficha("c_B", "Beta", "networking", {
        "objetivo": "Beta cubre redes y protocolos.",
        "como_funciona": relleno,
    })
    contenedores = contenedores_de(
        n for c in (a, b) for n in nombres_de(c))
    # Fallback por nota: identico al comportamiento previo (3000 chars).
    assert contexto_relevante(a, b, contenedores) == secciones_texto(a)
    assert len(secciones_texto(a)) == 3000
    entradas = _entradas_contexto(a, b)
    assert entradas["secciones_a"] == secciones_texto(a)
    assert entradas["secciones_b"] == secciones_texto(b)


def test_esquema_salida_no_cambio():
    a, b, cita_a, cita_b = _par_largo_con_menciones()
    entradas = _entradas_contexto(a, b, [cita_a], [cita_b])
    usuario = construir_mensajes(entradas)[1]["content"]
    for clave in ("summary", "why", "how", "when", "clarify", "from_source",
                  "from_target", "terms", "type_proposal", "confidence"):
        assert f'"{clave}"' in usuario
    salida = _normalizar_salida(_borrador_ok(), "modelo-x", "hash-x", [], [])
    assert set(salida) == {
        "summary", "why", "how", "when", "clarify", "from_source",
        "from_target", "terms", "type_proposal", "confidence", "evidence",
        "estado", "model", "prompt_version", "input_hash",
    }
    # Sin bump de version: el hash solo cambia donde cambia el material.
    assert PROMPT_VERSION == "connection-explain-v2"
