# -*- coding: utf-8 -*-
"""Batch 2 (§4.6): borradores con modelo fake + merge curado post-colapso.

Sin red en todo el archivo: el adaptador es fake y un fixture bloquea
urllib.request.urlopen por si algo intentara salir.
"""
import urllib.request

import pytest
import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import uid_relacion
from ikm.contracts.release import Explanation, ExplanationStatus, Relation
from ikm.content.relations import aplicar_explicaciones_curadas, colapsar_reciprocas
from ikm.tools.explain_relations import (
    cargar_borrador,
    guardar_borrador,
    generar_borradores,
)

A = "c_1111111111"
B = "c_2222222222"

RESPUESTA_FIJA = {
    "why": "HTTP funciona sobre TCP porque necesita entrega confiable y ordenada.",
    "how": "El cliente abre una conexion TCP y envia peticiones; el servidor responde.",
    "shared": ["TCP", "conexion"],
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

    def __init__(self, respuesta=None):
        self.respuesta = respuesta or RESPUESTA_FIJA
        self.calls = 0
        self.mensajes = []

    def chat_json(self, messages, **kwargs):
        self.calls += 1
        self.mensajes.append(messages)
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
            "sections": {"objetivo": "Protocolo de transferencia", "como_funciona": "Request/response"}},
        B: {"title": "TCP", "area_uid": "backend",
            "sections": {"objetivo": "Transporte confiable", "como_funciona": "Handshake y control de flujo"}},
    }


AREAS = {"backend": "Backend"}


def test_borrador_se_escribe_una_vez_y_la_segunda_es_cache(tmp_path):
    rel = _rel_dict()
    adapter = FakeAdapter()

    draft, stats = generar_borradores([rel], _conceptos(), AREAS, adapter, {})
    assert adapter.calls == 1
    assert stats["calls"] == 1

    entrada = draft[rel["uid"]]
    assert entrada["why"] == RESPUESTA_FIJA["why"]
    assert entrada["how"] == RESPUESTA_FIJA["how"]
    assert entrada["shared"] == ["TCP", "conexion"]
    assert entrada["type_proposal"] == "depends_on"
    assert entrada["confidence"] == 0.9
    assert entrada["model"] == "fake-model-1"
    assert entrada["prompt_version"]
    assert entrada["input_hash"]

    # El prompt incluye secciones de ambas notas, la cita y las areas.
    contenido = adapter.mensajes[0][-1]["content"]
    assert "Protocolo de transferencia" in contenido
    assert "Transporte confiable" in contenido
    assert "HTTP usa TCP" in contenido
    assert "Backend" in contenido

    path = tmp_path / "draft.json"
    guardar_borrador(draft, path)
    cargado = cargar_borrador(path)

    draft2, stats2 = generar_borradores([rel], _conceptos(), AREAS, adapter, cargado)
    assert adapter.calls == 1, "la segunda corrida debe ser cache hit (sin nueva llamada)"
    assert stats2["cache_hits"] == 1
    assert stats2["calls"] == 0
    assert draft2[rel["uid"]]["input_hash"] == entrada["input_hash"]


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
