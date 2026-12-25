# -*- coding: utf-8 -*-
"""Tests de colapsar_reciprocas (C4): conexiones unicas sin duplicados."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.contracts.release import Explanation, ExplanationStatus, Relation, RelationType, TypeBasis
from ikm.contracts.ids import relation_uid
from ikm.content.relations import collapse_reciprocal

A = "c_AAAAAAAAAA"
B = "c_BBBBBBBBBB"
C = "c_CCCCCCCCCC"


def _rel(s, t, relation_type=RelationType.untyped, text=None):
    return Relation(
        uid=relation_uid(s, t), source_uid=s, target_uid=t, type=relation_type,
        type_basis=TypeBasis.none if relation_type == RelationType.untyped else TypeBasis.explicit,
        explanation=Explanation(text=text, status=ExplanationStatus.quoted) if text else None,
        cross_area=False,
    )


def test_par_reciproco_colapsa_a_uno():
    out = collapse_reciprocal([_rel(A, B, text="A lista B"), _rel(B, A, text="B lista A")])
    assert len(out) == 1


def test_direccion_canonica_min_a_max():
    out = collapse_reciprocal([_rel(B, A), _rel(A, B)])
    assert out[0].source_uid == A and out[0].target_uid == B
    assert out[0].uid == relation_uid(A, B)


def test_no_reciproca_se_conserva():
    out = collapse_reciprocal([_rel(A, B), _rel(A, C)])
    assert len(out) == 2


def test_tipo_tipado_prefiere_sobre_untyped():
    out = collapse_reciprocal([_rel(A, B, RelationType.untyped), _rel(B, A, RelationType.uses)])
    assert out[0].type == RelationType.uses


def test_explicacion_con_texto_se_conserva():
    out = collapse_reciprocal([_rel(A, B, text=None), _rel(B, A, text="explicacion")])
    assert out[0].explanation is not None
    assert out[0].explanation.text == "explicacion"


def test_determinismo():
    rels = [_rel(B, A), _rel(A, B), _rel(A, C), _rel(C, A)]
    r1 = collapse_reciprocal(list(rels))
    r2 = collapse_reciprocal(list(reversed(rels)))
    assert [(r.source_uid, r.target_uid, r.uid) for r in r1] == [(r.source_uid, r.target_uid, r.uid) for r in r2]


def test_self_loop_se_descarta():
    out = collapse_reciprocal([_rel(A, A), _rel(A, B)])
    assert len(out) == 1
    assert out[0].target_uid == B