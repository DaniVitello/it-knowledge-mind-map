# -*- coding: utf-8 -*-
"""Batch 2 (§4.6): drafts with a fake model + curated merge after the collapse.

No network in the whole file: the adapter is fake and a fixture blocks
urllib.request.urlopen in case anything tries to go out.
"""
import urllib.request

import pytest
import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import relation_uid
from ikm.contracts.release import Explanation, ExplanationStatus, Relation
from ikm.content.relations import apply_curated_explanations, collapse_reciprocal
from ikm.tools.explain_relations import (
    load_draft,
    save_draft,
    generate_drafts,
)

A = "c_1111111111"
B = "c_2222222222"

FIXED_RESPONSE = {
    "why": "HTTP funciona sobre TCP porque necesita entrega confiable y ordenada.",
    "how": "El cliente abre una conexion TCP y envia peticiones; el servidor responde.",
    "shared": ["TCP", "conexion"],
    "type_proposal": "depends_on",
    "confidence": 0.9,
}


@pytest.fixture(autouse=True)
def without_network(monkeypatch):
    def block_network(*args, **kwargs):
        raise AssertionError("red prohibida en este archivo de tests")

    monkeypatch.setattr(urllib.request, "urlopen", block_network)


class FakeAdapter:
    model = "fake-model-1"

    def __init__(self, response=None):
        self.response = response or FIXED_RESPONSE
        self.calls = 0
        self.messages = []

    def chat_json(self, messages, **kwargs):
        self.calls += 1
        self.messages.append(messages)
        return dict(self.response)


def _rel_dict():
    return {
        "uid": relation_uid(A, B),
        "source_uid": A,
        "target_uid": B,
        "type": "untyped",
        "explanation": {
            "text": "[Relacionados] HTTP usa TCP",
            "status": "quoted",
            "evidence_chunk_ids": [],
        },
    }


def _concepts():
    return {
        A: {"title": "HTTP", "area_uid": "backend",
            "sections": {"objetivo": "Protocolo de transferencia", "como_funciona": "Request/response"}},
        B: {"title": "TCP", "area_uid": "backend",
            "sections": {"objetivo": "Transporte confiable", "como_funciona": "Handshake y control de flujo"}},
    }


AREAS = {"backend": "Backend"}


def test_draft_is_written_once_and_the_second_time_is_cache(tmp_path):
    rel = _rel_dict()
    adapter = FakeAdapter()

    draft, stats = generate_drafts([rel], _concepts(), AREAS, adapter, {})
    assert adapter.calls == 1
    assert stats["calls"] == 1

    entry = draft[rel["uid"]]
    assert entry["why"] == FIXED_RESPONSE["why"]
    assert entry["how"] == FIXED_RESPONSE["how"]
    assert entry["shared"] == ["TCP", "conexion"]
    assert entry["type_proposal"] == "depends_on"
    assert entry["confidence"] == 0.9
    assert entry["model"] == "fake-model-1"
    assert entry["prompt_version"]
    assert entry["input_hash"]

    # The prompt includes sections of both notes, the quote and the areas.
    content = adapter.messages[0][-1]["content"]
    assert "Protocolo de transferencia" in content
    assert "Transporte confiable" in content
    assert "HTTP usa TCP" in content
    assert "Backend" in content

    path = tmp_path / "draft.json"
    save_draft(draft, path)
    loaded = load_draft(path)

    draft2, stats2 = generate_drafts([rel], _concepts(), AREAS, adapter, loaded)
    assert adapter.calls == 1, "la segunda corrida debe ser cache hit (sin nueva llamada)"
    assert stats2["cache_hits"] == 1
    assert stats2["calls"] == 0
    assert draft2[rel["uid"]]["input_hash"] == entry["input_hash"]


def test_curated_overrides_after_the_collapse(tmp_path):
    quoted_a = Explanation(text="[Relacionados] A cita a B",
                           status=ExplanationStatus.quoted)
    quoted_b = Explanation(text="[Relacionados] B cita a A",
                           status=ExplanationStatus.quoted)
    r1 = Relation(uid=relation_uid(A, B), source_uid=A, target_uid=B, explanation=quoted_a)
    r2 = Relation(uid=relation_uid(B, A), source_uid=B, target_uid=A, explanation=quoted_b)

    collapsed = collapse_reciprocal([r1, r2])
    assert len(collapsed) == 1
    canonical = collapsed[0].uid

    path = tmp_path / "relation-explanations.yml"
    path.write_text(yaml.safe_dump({
        "version": 1,
        "explanations": {
            canonical: {
                "text": "A depende de B porque el transporte garantiza entrega.",
                "status": "reviewed",
                "type": "depends_on",
                "reviewed_at": "2026-12-09",
            }
        },
    }), encoding="utf-8")

    result = apply_curated_explanations(collapsed, path)
    rel = result[0]
    assert rel.explanation.text == "A depende de B porque el transporte garantiza entrega."
    assert rel.explanation.status == ExplanationStatus.reviewed
    assert rel.type.value == "depends_on"
    assert rel.type_basis.value == "reviewed"


def test_curated_with_nonexistent_uid_aborts(tmp_path):
    path = tmp_path / "relation-explanations.yml"
    path.write_text(yaml.safe_dump({
        "version": 1,
        "explanations": {
            "r_" + "0" * 64: {"text": "huerfana", "status": "reviewed"},
        },
    }), encoding="utf-8")

    rel = Relation(uid=relation_uid(A, B), source_uid=A, target_uid=B)
    with pytest.raises(AbortStage) as excinfo:
        apply_curated_explanations([rel], path)
    assert excinfo.value.cause == "curated_relation_missing"


def test_without_curated_file_it_is_a_noop(tmp_path):
    rel = Relation(uid=relation_uid(A, B), source_uid=A, target_uid=B)
    result = apply_curated_explanations([rel], tmp_path / "no-existe.yml")
    assert result == [rel]
    assert result[0].explanation is None
