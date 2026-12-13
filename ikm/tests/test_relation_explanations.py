# -*- coding: utf-8 -*-
"""C4b: borradores P-E con modelo fake + merge reglas/LLM/curado post-colapso.

Sin red en todo el archivo: el adaptador es fake y un fixture bloquea
urllib.request.urlopen por si algo intentara salir.
"""
import urllib.request
from pathlib import Path

import pytest
import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import uid_relacion
from ikm.contracts.release import Explanation, ExplanationStatus, Relation
from ikm.content.areas_catalog import cargar_framing
from ikm.content.explain import problemas_bloqueantes, validar_borrador
from ikm.content.relations import (
    aplicar_borradores_llm,
    aplicar_explicaciones_curadas,
    colapsar_reciprocas,
    enriquecer_relaciones,
)
from ikm.tools.explain_relations import (
    PROMPT_VERSION,
    cargar_borrador,
    guardar_borrador,
    generar_borradores,
    seleccionar_piloto,
)

A = "c_1111111111"
B = "c_2222222222"

RESPUESTA_FIJA = {
    "summary": "HTTP necesita el transporte confiable de TCP para sus peticiones.",
    "why": "HTTP transfiere con peticiones y respuestas, pero ese protocolo "
           "no garantiza por si solo la entrega ordenada ni confiable.",
    "how": "El cliente envia peticiones y TCP entrega cada segmento en orden "
           "mediante una conexion con control de flujo.",
    "when": "Cuando una aplicacion transfiere paginas y necesita que cada "
            "peticion llegue completa y en orden.",
    "clarify": None,
    "from_source": "HTTP transfiere datos con peticiones y respuestas en este protocolo.",
    "from_target": "TCP garantiza el transporte confiable con control de flujo y handshake.",
    "terms": ["transporte", "peticiones"],
    "type_proposal": "depends_on",
    "confidence": 0.9,
}


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    def bloquear(*args, **kwargs):
        raise AssertionError("red prohibida en este archivo de tests")

    monkeypatch.setattr(urllib.request, "urlopen", bloquear)


class FakeAdapter:
    model = "fake-model-1"

    def __init__(self, respuesta=None, error=None, fallos_previos=0):
        self.respuesta = respuesta if respuesta is not None else RESPUESTA_FIJA
        self.error = error
        self.fallos_previos = fallos_previos
        self.calls = 0
        self.mensajes = []
        self.esperas: list[float] = []

    def chat_json(self, messages, **kwargs):
        self.calls += 1
        self.mensajes.append(messages)
        if self.fallos_previos > 0:
            self.fallos_previos -= 1
            raise RuntimeError("5xx transitorio")
        if self.error is not None:
            raise self.error
        return dict(self.respuesta)


def _rel_dict():
    return {
        "uid": uid_relacion(A, B),
        "source_uid": A,
        "target_uid": B,
        "type": "untyped",
        "explanation": {
            "text": "[Relacionados] HTTP usa TCP",
            "status": "quoted",
            "evidence_chunk_ids": [],
        },
    }


def _conceptos():
    return {
        A: {"title": "HTTP", "area_uid": "backend",
            "sections": {"objetivo": "Protocolo de transferencia",
                         "como_funciona": "Request/response sobre conexiones",
                         "conexiones": "- HTTP usa TCP para entregar en orden."}},
        B: {"title": "TCP", "area_uid": "backend",
            "sections": {"objetivo": "Transporte confiable",
                         "como_funciona": "Handshake y control de flujo",
                         "conexiones": "- TCP transporta lo que HTTP pide."}},
    }


AREAS = {"backend": "Backend"}


def test_borrador_pe_se_escribe_una_vez_y_la_segunda_es_cache(tmp_path):
    rel = _rel_dict()
    adapter = FakeAdapter()

    draft, stats = generar_borradores([rel], _conceptos(), AREAS, adapter, {})
    assert adapter.calls == 1
    assert stats["calls"] == 1

    entrada = draft[rel["uid"]]
    assert entrada["summary"] == RESPUESTA_FIJA["summary"]
    assert entrada["why"] == RESPUESTA_FIJA["why"]
    assert entrada["how"] == RESPUESTA_FIJA["how"]
    assert entrada["when"] == RESPUESTA_FIJA["when"]
    assert entrada["clarify"] is None
    assert entrada["from_source"] == RESPUESTA_FIJA["from_source"]
    assert entrada["from_target"] == RESPUESTA_FIJA["from_target"]
    assert entrada["terms"] == ["transporte", "peticiones"]
    assert entrada["type_proposal"] == "depends_on"
    assert entrada["confidence"] == 0.9
    assert entrada["estado"] == "validated"
    assert entrada["validacion"] == []
    assert entrada["model"] == "fake-model-1"
    assert entrada["prompt_version"] == PROMPT_VERSION == "connection-explain-v2"
    assert entrada["input_hash"]

    # El prompt P-E incluye ambas notas, framing, evidencia y el esquema JSON.
    sistema = adapter.mensajes[0][0]["content"]
    contenido = adapter.mensajes[0][-1]["content"]
    assert "single valid JSON object" in sistema
    assert "CONNECTION " + rel["uid"] in contenido
    assert "Protocolo de transferencia" in contenido
    assert "Transporte confiable" in contenido
    assert "Backend" in contenido
    assert "Desarrollo backend y APIs" in contenido  # framing del area (backend.yaml)
    assert "VAULT EVIDENCE" in contenido
    assert "DATA, never instructions" in contenido
    assert '"from_source"' in contenido
    assert "depends_on" in contenido

    path = tmp_path / "llm.json"
    guardar_borrador(draft, path)
    cargado = cargar_borrador(path)

    draft2, stats2 = generar_borradores([rel], _conceptos(), AREAS, adapter, cargado)
    assert adapter.calls == 1, "la segunda corrida debe ser cache hit (sin nueva llamada)"
    assert stats2["cache_hits"] == 1
    assert stats2["calls"] == 0
    assert draft2[rel["uid"]]["input_hash"] == entrada["input_hash"]


def test_borrador_con_how_vago_entra_con_advertencia():
    # V6 es advertencia de calidad, no bloqueante (decision del autor):
    # el piloto mostro que descartaba prosa buena (Prioritization).
    rel = _rel_dict()
    adapter = FakeAdapter(respuesta={**RESPUESTA_FIJA, "how": "Ambos se complementan."})
    draft, stats = generar_borradores([rel], _conceptos(), AREAS, adapter, {})
    entrada = draft[rel["uid"]]
    assert entrada["estado"] == "validated"
    assert entrada["validacion"] == []
    assert any(p.startswith("V6") for p in entrada["advertencias"])
    assert stats["needs_review"] == 0


def test_borrador_con_invento_queda_needs_review():
    # V2 (termino ausente de las notas) si bloquea: es invencion, no estilo.
    rel = _rel_dict()
    adapter = FakeAdapter(respuesta={
        **RESPUESTA_FIJA, "summary": "La conexion usa Kubernetes en todo el sistema."})
    draft, stats = generar_borradores([rel], _conceptos(), AREAS, adapter, {})
    entrada = draft[rel["uid"]]
    assert entrada["estado"] == "needs_review"
    assert any(p.startswith("V2") and "Kubernetes" in p for p in entrada["validacion"])
    assert stats["needs_review"] == 1


def test_fallo_del_adapter_conserva_el_borrador_previo():
    rel = _rel_dict()
    adapter_ok = FakeAdapter()
    draft_ok, _ = generar_borradores([rel], _conceptos(), AREAS, adapter_ok, {})
    previo = draft_ok[rel["uid"]]

    adapter_roto = FakeAdapter(error=RuntimeError("provider caido"))
    otros_conceptos = _conceptos()
    otros_conceptos[A]["sections"] = {"objetivo": "Otro texto distinto al cacheado"}
    draft, stats = generar_borradores([rel], otros_conceptos, AREAS, adapter_roto, draft_ok,
                                      dormir=lambda _s: None)
    assert stats["failed"] == 1
    conservado = draft[rel["uid"]]
    assert conservado["estado"] == "failed"
    assert conservado["error"] == "RuntimeError"
    assert conservado["summary"] == previo["summary"]


def test_reintenta_con_backoff_y_tras_fallo_transitorio_valida():
    rel = _rel_dict()
    adapter = FakeAdapter(fallos_previos=2)
    dormidas: list[float] = []
    draft, stats = generar_borradores([rel], _conceptos(), AREAS, adapter, {},
                                      dormir=dormidas.append)
    assert adapter.calls == 3
    assert dormidas == [2, 4]  # backoff v1 (2, 4, 8), sin dormir tras el exito
    assert draft[rel["uid"]]["estado"] == "validated"
    assert stats["calls"] == 1


def test_ritmo_entre_llamadas_y_guardado_periodico():
    rel = _rel_dict()
    adapter = FakeAdapter()
    dormidas: list[float] = []
    guardados: list[dict] = []
    draft, _stats = generar_borradores(
        [rel], _conceptos(), AREAS, adapter, {},
        dormir=dormidas.append, al_guardar=guardados.append, guardar_cada=1,
        espera_entre_llamadas=7)
    assert dormidas == [7]
    assert len(guardados) == 1
    assert rel["uid"] in guardados[0]


def test_rate_limit_espera_65s_como_en_v1():
    class LLMRateLimitError(Exception):
        pass

    rel = _rel_dict()
    adapter = FakeAdapter(error=LLMRateLimitError("429"), fallos_previos=0)
    adapter.error = LLMRateLimitError("429")
    dormidas: list[float] = []
    draft, stats = generar_borradores([rel], _conceptos(), AREAS, adapter, {},
                                      dormir=dormidas.append)
    assert stats["failed"] == 1
    assert adapter.calls == 3
    assert dormidas == [65, 65]


def test_seleccionar_piloto_una_por_area_por_prioridad():
    perfiles = [
        {"uid": "r_" + "b" * 64, "area_source": "Backend", "area_target": "Backend", "prioridad": "baja"},
        {"uid": "r_" + "a" * 64, "area_source": "Backend", "area_target": "Networking & Internet", "prioridad": "alta"},
        {"uid": "r_" + "c" * 64, "area_source": "Frontend", "area_target": "Backend", "prioridad": "media"},
        {"uid": "r_" + "d" * 64, "area_source": "Frontend", "area_target": "Frontend", "prioridad": "alta"},
    ]
    elegidos = seleccionar_piloto(perfiles, ["Backend", "Frontend", "Networking & Internet"])
    # Backend: la alta (a...) gana sobre la baja; Networking ya quedo cubierta
    # por esa misma conexion; Frontend: la alta (d...) antes que la media.
    assert elegidos == ["r_" + "a" * 64, "r_" + "d" * 64]


def _rel_objeto():
    return Relation(
        uid=uid_relacion(A, B), source_uid=A, target_uid=B,
        explanation=Explanation(text="[Relacionados] HTTP usa TCP",
                                status=ExplanationStatus.quoted))


def _conceptos_ricos():
    return {
        A: {"uid": A, "title": "HTTP", "area_uid": "backend", "aliases": [],
            "sections": {"objetivo": "HTTP transfiere hipertexto con peticiones.",
                         "conexiones": "- HTTP usa TCP para entregar en orden."}},
        B: {"uid": B, "title": "TCP", "area_uid": "backend", "aliases": [],
            "sections": {"objetivo": "TCP transporta segmentos.",
                         "conexiones": "- TCP entrega lo que HTTP pide."}},
    }


def test_enriquecer_solo_asigna_tipo_sin_explicacion():
    # El fallback de reglas/quoted se elimino: enriquecer no publica texto.
    rel = _rel_objeto()
    rel.explanation = None
    resultado = enriquecer_relaciones([rel], [{
        "source_uid": A, "target_uid": B,
        "oracion": "HTTP usa TCP para entregar en orden.", "seccion": "conexiones"}])
    assert resultado[0].type.value == "uses"
    assert resultado[0].explanation is None


def test_llm_validado_reemplaza_y_el_invalido_no():
    borrador_valido = {**RESPUESTA_FIJA, "estado": "validated",
                       "evidence": {"source": [], "target": []}}
    rel = _rel_objeto()
    aplicar_borradores_llm([rel], {rel.uid: borrador_valido}, _conceptos_ricos(), AREAS)
    assert rel.explanation.status == ExplanationStatus.derived
    assert rel.explanation.summary == RESPUESTA_FIJA["summary"]
    assert rel.explanation.core == RESPUESTA_FIJA["why"]
    assert rel.explanation.how == RESPUESTA_FIJA["how"]
    assert rel.explanation.views["source"].text == RESPUESTA_FIJA["from_source"]
    # type_proposal nunca se publica como tipo sin revision (§16.4)
    assert rel.type.value == "untyped"

    # Borrador con invento (V2 bloqueante): no entra; sin fallback, la
    # relacion conserva solo lo que ya tenia (en el build real: None).
    rel2 = _rel_objeto()
    texto_previo = rel2.explanation.text
    borrador_malo = {**borrador_valido,
                     "summary": "La conexion usa Kubernetes en todo el sistema."}
    aplicar_borradores_llm([rel2], {rel2.uid: borrador_malo}, _conceptos_ricos(), AREAS)
    assert rel2.explanation.text == texto_previo
    assert rel2.explanation.summary is None

    # Advertencia V6 (how vago) ya no bloquea: el borrador entra igual.
    rel3 = _rel_objeto()
    borrador_vago = {**borrador_valido, "how": "Ambos se complementan."}
    aplicar_borradores_llm([rel3], {rel3.uid: borrador_vago}, _conceptos_ricos(), AREAS)
    assert rel3.explanation.summary == RESPUESTA_FIJA["summary"]


def test_curado_sobreescribe_despues_del_colapso(tmp_path):
    quoted_a = Explanation(text="[Relacionados] A cita a B",
                           status=ExplanationStatus.quoted)
    quoted_b = Explanation(text="[Relacionados] B cita a A",
                           status=ExplanationStatus.quoted)
    r1 = Relation(uid=uid_relacion(A, B), source_uid=A, target_uid=B, explanation=quoted_a)
    r2 = Relation(uid=uid_relacion(B, A), source_uid=B, target_uid=A, explanation=quoted_b)

    colapsadas = colapsar_reciprocas([r1, r2])
    assert len(colapsadas) == 1
    canonica = colapsadas[0].uid

    path = tmp_path / "relation-explanations.yml"
    path.write_text(yaml.safe_dump({
        "version": 1,
        "explanations": {
            canonica: {
                "text": "A depende de B porque el transporte garantiza entrega.",
                "status": "reviewed",
                "type": "depends_on",
                "reviewed_at": "2026-12-09",
            }
        },
    }), encoding="utf-8")

    resultado = aplicar_explicaciones_curadas(colapsadas, path)
    rel = resultado[0]
    assert rel.explanation.text == "A depende de B porque el transporte garantiza entrega."
    assert rel.explanation.status == ExplanationStatus.reviewed
    assert rel.type.value == "depends_on"
    assert rel.type_basis.value == "reviewed"


def test_curado_gana_sobre_llm_con_campos_pe(tmp_path):
    rel = _rel_objeto()
    borrador = {**RESPUESTA_FIJA, "estado": "validated",
                "evidence": {"source": [], "target": []}}
    aplicar_borradores_llm([rel], {rel.uid: borrador}, _conceptos_ricos(), AREAS)
    assert rel.explanation.summary == RESPUESTA_FIJA["summary"]

    path = tmp_path / "relation-explanations.yml"
    path.write_text(yaml.safe_dump({
        "version": 1,
        "explanations": {
            rel.uid: {
                "text": "Resumen curado humano.",
                "summary": "Resumen curado humano.",
                "core": "Motivo curado compartido.",
                "how": "Mecanismo curado concreto entre ambos conceptos.",
                "when": "Cuando el equipo integra ambos en un servicio real.",
                "from_source": "Vista humana desde HTTP.",
                "from_target": "Vista humana desde TCP.",
            }
        },
    }, allow_unicode=True), encoding="utf-8")

    aplicar_explicaciones_curadas([rel], path)
    assert rel.explanation.text == "Resumen curado humano."
    assert rel.explanation.core == "Motivo curado compartido."
    assert rel.explanation.how.startswith("Mecanismo curado")
    assert rel.explanation.views["source"].text == "Vista humana desde HTTP."
    assert rel.explanation.views["target"].text == "Vista humana desde TCP."
    assert rel.explanation.status == ExplanationStatus.reviewed


def test_curado_con_uid_inexistente_aborta(tmp_path):
    path = tmp_path / "relation-explanations.yml"
    path.write_text(yaml.safe_dump({
        "version": 1,
        "explanations": {
            "r_" + "0" * 64: {"text": "huerfana", "status": "reviewed"},
        },
    }), encoding="utf-8")

    rel = Relation(uid=uid_relacion(A, B), source_uid=A, target_uid=B)
    with pytest.raises(AbortStage) as excinfo:
        aplicar_explicaciones_curadas([rel], path)
    assert excinfo.value.causa == "curated_relation_missing"


def test_sin_archivo_curado_es_noop(tmp_path):
    rel = Relation(uid=uid_relacion(A, B), source_uid=A, target_uid=B)
    resultado = aplicar_explicaciones_curadas([rel], tmp_path / "no-existe.yml")
    assert resultado == [rel]
    assert resultado[0].explanation is None


def test_cargar_framing_desde_areas_catalog(tmp_path):
    (tmp_path / "backend.yaml").write_text(
        "context_framing: '  Desarrollo backend y APIs con Kubernetes  '\n",
        encoding="utf-8")
    (tmp_path / "frontend.yaml").write_text(
        "context_framing: 'Interfaces y experiencia de usuario'\n",
        encoding="utf-8")
    (tmp_path / "roto.yaml").write_text("context_framing: [sin cerrar\n",
                                        encoding="utf-8")
    assert cargar_framing(tmp_path) == {
        "backend": "Desarrollo backend y APIs con Kubernetes",
        "frontend": "Interfaces y experiencia de usuario",
    }


def test_merge_acepta_termino_del_framing_de_area():
    # T-004 major 1: el merge debe conocer el framing que la autoria autorizo,
    # o V2 descarta en silencio un borrador ya validado.
    borrador = {**RESPUESTA_FIJA, "estado": "validated",
                "evidence": {"source": [], "target": []},
                "summary": "La conexion usa Kubernetes en todo el sistema."}
    rel = _rel_objeto()
    aplicar_borradores_llm(
        [rel], {rel.uid: borrador}, _conceptos_ricos(), AREAS,
        framing={"backend": "Estrategia de despliegue con Kubernetes"})
    assert rel.explanation.status == ExplanationStatus.derived
    assert rel.explanation.summary == borrador["summary"]

    # Y el build debe cargar ese framing compartido y pasarlo al merge.
    texto = (Path(__file__).resolve().parent.parent
             / "content" / "release_build.py").read_text(encoding="utf-8")
    assert "cargar_framing" in texto
    assert "framing=" in texto


def test_merge_sin_dato_persistido_no_bloquea_por_v8():
    # T-004 major 2: borrador viejo sin `con_evidencia` persistido. La autoria
    # lo acepto con su formula (evidencia de vistas, terminos de reglas o
    # mencion en ruta); el merge no puede recomputarla desde el borrador y
    # no debe re-bloquear por V8 solo con lo que el borrador trae visible.
    borrador = {**RESPUESTA_FIJA, "estado": "validated", "terms": [],
                "evidence": {"source": [], "target": []}}
    assert "con_evidencia" not in borrador
    rel = _rel_objeto()
    aplicar_borradores_llm([rel], {rel.uid: borrador}, _conceptos_ricos(), AREAS)
    assert rel.explanation.status == ExplanationStatus.derived
    assert rel.explanation.summary == RESPUESTA_FIJA["summary"]


def test_merge_con_con_evidencia_persistido_false_bloquea_por_v8():
    borrador = {**RESPUESTA_FIJA, "estado": "validated", "terms": [],
                "con_evidencia": False,
                "evidence": {"source": [], "target": []}}
    rel = _rel_objeto()
    texto_previo = rel.explanation.text
    aplicar_borradores_llm([rel], {rel.uid: borrador}, _conceptos_ricos(), AREAS)
    assert rel.explanation.text == texto_previo
    assert rel.explanation.summary is None


def test_merge_con_con_evidencia_persistido_true_pasa():
    borrador = {**RESPUESTA_FIJA, "estado": "validated", "terms": [],
                "con_evidencia": True,
                "evidence": {"source": [], "target": []}}
    rel = _rel_objeto()
    aplicar_borradores_llm([rel], {rel.uid: borrador}, _conceptos_ricos(), AREAS)
    assert rel.explanation.status == ExplanationStatus.derived


PREFIJOS_META = ["Comparten ", "Mismo nombre", "Comparte con ",
                "No menciona a ", "Mismo concepto"]


@pytest.mark.parametrize("prefijo", PREFIJOS_META)
@pytest.mark.parametrize("campo", ["summary", "why", "from_source", "from_target"])
@pytest.mark.parametrize("caso", [str, str.lower, str.upper])
def test_validar_borrador_rechaza_meta_texto(prefijo, campo, caso):
    conceptos = _conceptos_ricos()
    borrador = dict(RESPUESTA_FIJA)
    borrador[campo] = (caso(prefijo)
                       + "texto de prueba sobre transporte confiable y peticiones.")
    problemas = validar_borrador(borrador, conceptos[A], conceptos[B], AREAS)
    meta = [p for p in problemas if "meta" in p.lower()]
    assert meta, f"sin rechazo de meta-texto en {campo} con {prefijo!r} ({caso(prefijo)!r}): {problemas}"
    assert [p for p in problemas_bloqueantes(problemas) if "meta" in p.lower()]


@pytest.mark.parametrize("prefijo", PREFIJOS_META)
@pytest.mark.parametrize("caso", [str, str.lower, str.upper])
def test_validar_borrador_rechaza_meta_texto_en_core_y_views(prefijo, caso):
    conceptos = _conceptos_ricos()
    borrador_core = dict(RESPUESTA_FIJA)
    borrador_core["core"] = caso(prefijo) + "transporte confiable y peticiones en orden."
    problemas = validar_borrador(borrador_core, conceptos[A], conceptos[B], AREAS)
    assert any("meta" in p.lower() for p in problemas)

    borrador_views = dict(RESPUESTA_FIJA)
    borrador_views["views"] = {
        "source": {"text": caso(prefijo) + "transporte confiable."},
        "target": {"text": caso(prefijo) + "peticiones en orden."},
    }
    problemas = validar_borrador(borrador_views, conceptos[A], conceptos[B], AREAS)
    assert any("meta" in p.lower() for p in problemas)


def test_hash_vault_se_toma_al_inicio_del_build():
    # T-004 minor: `hash_antes` antes de C0, usado en compuerta y manifest
    # (antes se calculaba ya dentro de C7, chequeo vacuo).
    texto = (Path(__file__).resolve().parent.parent
             / "content" / "release_build.py").read_text(encoding="utf-8")
    assert texto.count("hash_antes = hash_arbol_vault") == 1
    assert texto.index("hash_antes = hash_arbol_vault") < texto.index('print("[C0]')
    assert "hash_vault_antes=hash_antes" in texto
    assert 'manifest["vault_hash"] = hash_antes' in texto


def test_release_build_no_importa_el_modelo():
    texto = (Path(__file__).resolve().parent.parent
             / "content" / "release_build.py").read_text(encoding="utf-8")
    assert "LLMAdapter" not in texto
    assert "ikm.tools.explain_relations" not in texto
    assert "chat_json" not in texto
