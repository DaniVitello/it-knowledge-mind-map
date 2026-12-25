# -*- coding: utf-8 -*-
"""Piso de calidad de la recuperacion sobre el release publicado.

Los umbrales son lo medido hoy: un cambio que empeore falla. `parafrasis` es la
linea de base que el RAG con embeddings tiene que superar.
"""
from ikm.eval.retrieval import measure_by_concept
from ikm.eval.run_golden_set import measure_retrieval


def test_recall_no_baja():
    r = measure_retrieval()
    for relation_type in ("titulo", "alias", "relacion"):
        assert r["por_tipo"][relation_type] == 1, r["fallos"]
    assert r["por_tipo"]["parafrasis"] >= 16 / 42


def test_un_esperado_con_alternativas_se_cubre_con_cualquiera():
    uid = {"a/X": "x", "a/Y": "y", "a/Z": "z"}
    cases = [{"tipo": "t", "pregunta": "q", "esperados": ["a/Z", ["a/X", "a/Y"]]}]
    measure = lambda found: measure_by_concept(cases, uid, lambda _q: found)["recall"]
    assert (measure(["y", "z"]), measure(["x"]), measure([])) == (1, 0.5, 0)
