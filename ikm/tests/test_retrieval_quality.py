# -*- coding: utf-8 -*-
"""Quality floor of the retrieval over the published release.

The thresholds are what is measured today: a change that makes it worse fails.
`parafrasis` is the baseline that RAG with embeddings has to beat.
"""
from ikm.eval.retrieval import measure_by_concept
from ikm.eval.run_golden_set import measure_retrieval


def test_recall_does_not_drop():
    r = measure_retrieval()
    for relation_type in ("titulo", "alias", "relacion"):
        assert r["por_tipo"][relation_type] == 1, r["fallos"]
    assert r["por_tipo"]["parafrasis"] >= 16 / 42


def test_an_expected_item_with_alternatives_is_covered_by_any_of_them():
    uid = {"a/X": "x", "a/Y": "y", "a/Z": "z"}
    cases = [{"tipo": "t", "pregunta": "q", "esperados": ["a/Z", ["a/X", "a/Y"]]}]
    measure = lambda found: measure_by_concept(cases, uid, lambda _q: found)["recall"]
    assert (measure(["y", "z"]), measure(["x"]), measure([])) == (1, 0.5, 0)
