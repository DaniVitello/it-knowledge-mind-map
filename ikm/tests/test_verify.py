# -*- coding: utf-8 -*-
"""Tests de verificacion (L3)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.verify.verifier import ResponseVerifier, verificar


def test_verifier_v2_fuentes_invalidas():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [{"text": "test", "basis": "documented", "sources": ["chunk_invalido"]}], "ui_actions": [], "suggestions": []}
    result = rv.verificar(resp)
    # La fuente invalida se elimina
    assert result["blocks"][0]["sources"] == []


def test_verifier_v3_documented_sin_fuentes():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [{"text": "sin entidades", "basis": "documented", "sources": []}], "ui_actions": [], "suggestions": []}
    result = rv.verificar(resp)
    # Pasa a general
    assert result["blocks"][0]["basis"] == "general"


def test_verifier_v8_elimina_urls():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [{"text": "ver https://example.com mas", "basis": "general", "sources": []}], "ui_actions": [], "suggestions": []}
    result = rv.verificar(resp)
    assert "https://example.com" not in result["blocks"][0]["text"]


def test_verifier_v9_recorta():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    long_text = "a" * 3000
    resp = {"blocks": [{"text": long_text, "basis": "general", "sources": []}], "ui_actions": [], "suggestions": []}
    result = rv.verificar(resp)
    assert len(result["blocks"][0]["text"]) <= 2000


def test_verifier_v7_acciones_invalidas():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [], "ui_actions": [{"type": "invalid_action", "payload": {"uids": []}}], "suggestions": []}
    result = rv.verificar(resp)
    assert len(result["ui_actions"]) == 0


class FakeRelease:
    """Release minimo en memoria para el verificador."""

    def __init__(self, files):
        self._files = files
        self.manifest = {}

    def load_json(self, path):
        if path not in self._files:
            raise FileNotFoundError(path)
        return self._files[path]


UID_REL_REAL = "r_" + "a" * 64
UID_REC_REAL = "j_CCCCCCCCCC"


def _release_fake():
    return FakeRelease({
        "graph.json": {"nodes": [{"uid": "c_AAAAAAAAAA"}, {"uid": "c_BBBBBBBBBB"}]},
        "relations.json": [{"uid": UID_REL_REAL}, {"uid": "r_" + "b" * 64}],
        "journey.json": {"records": [{"uid": UID_REC_REAL}]},
    })


def test_verifier_v4_relacion_documentada_con_uid_real_se_mantiene():
    rv = ResponseVerifier(release=_release_fake(), retrieved_chunks=[])
    assert UID_REL_REAL in rv.valid_relation_uids
    assert UID_REC_REAL in rv.valid_record_uids
    assert "c_AAAAAAAAAA" in rv.valid_concept_uids
    resp = {"blocks": [], "relation_claims": [
        {"relation_uid": UID_REL_REAL, "basis": "documented"},
        {"relation_uid": "r_" + "z" * 64, "basis": "documented"},
    ]}
    result = rv.verificar(resp)
    assert result["relation_claims"][0]["basis"] == "documented"
    assert result["relation_claims"][1]["basis"] == "inferred"


def test_verifier_v6_journey_con_uid_real_se_conserva():
    rv = ResponseVerifier(release=_release_fake(), retrieved_chunks=[])
    resp = {"blocks": [], "journey_claims": [
        {"record_uid": UID_REC_REAL},
        {"record_uid": "j_UNKNOWN001"},
        {"record_uid": "j_UNKNOWN002"},
    ]}
    result = rv.verificar(resp)
    # Solo sobrevive el registro real; los dos desconocidos consecutivos
    # tambien deben salir (sin saltos por mutar la lista al iterarla).
    assert [c["record_uid"] for c in result["journey_claims"]] == [UID_REC_REAL]


def test_verifier_v3_bloques_documented_sin_fuente_se_eliminan_todos():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [
        {"text": "ver c_ABC123 aca", "basis": "documented", "sources": []},
        {"text": "ver c_DEF456 aca", "basis": "documented", "sources": []},
        {"text": "texto general", "basis": "general", "sources": []},
    ]}
    result = rv.verificar(resp)
    assert [b["text"] for b in result["blocks"]] == ["texto general"]


def test_verifier_sin_journey_en_release_no_falla():
    rel = FakeRelease({
        "graph.json": {"nodes": [{"uid": "c_AAAAAAAAAA"}]},
        "relations.json": [{"uid": UID_REL_REAL}],
    })
    rv = ResponseVerifier(release=rel, retrieved_chunks=[])
    assert rv.valid_record_uids == set()
    resp = {"blocks": [], "journey_claims": [{"record_uid": "j_UNKNOWN001"}]}
    result = rv.verificar(resp)
    assert result["journey_claims"] == []


def test_verificar_funcion():
    result = verificar({"blocks": [], "ui_actions": [], "suggestions": []}, [], None)
    assert isinstance(result, dict)
