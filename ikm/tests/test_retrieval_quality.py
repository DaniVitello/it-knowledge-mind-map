# -*- coding: utf-8 -*-
"""Piso de calidad de la recuperacion sobre el release publicado.

Los umbrales son lo medido hoy: un cambio que empeore falla. `parafrasis` es la
linea de base que el RAG con embeddings tiene que superar.
"""
from ikm.eval.retrieval import medir_por_concepto
from ikm.eval.run_golden_set import medir_recuperacion


def test_recall_no_baja():
    r = medir_recuperacion()
    for tipo in ("titulo", "alias", "relacion"):
        assert r["por_tipo"][tipo] == 1, r["fallos"]
    assert r["por_tipo"]["parafrasis"] >= 16 / 42


def test_un_esperado_con_alternativas_se_cubre_con_cualquiera():
    uid = {"a/X": "x", "a/Y": "y", "a/Z": "z"}
    casos = [{"tipo": "t", "pregunta": "q", "esperados": ["a/Z", ["a/X", "a/Y"]]}]
    medir = lambda hallados: medir_por_concepto(casos, uid, lambda _q: hallados)["recall"]
    assert (medir(["y", "z"]), medir(["x"]), medir([])) == (1, 0.5, 0)
