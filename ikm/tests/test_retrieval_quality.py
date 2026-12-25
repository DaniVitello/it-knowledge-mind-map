# -*- coding: utf-8 -*-
"""Piso de calidad de la recuperacion sobre el release publicado.

Los umbrales son lo medido hoy: un cambio que empeore falla. `parafrasis` es la
linea de base que el RAG con embeddings tiene que superar.
"""
from ikm.eval.run_golden_set import medir_recuperacion


def test_recall_no_baja():
    r = medir_recuperacion()
    for tipo in ("titulo", "alias", "relacion"):
        assert r["por_tipo"][tipo] == 1, r["fallos"]
    assert r["por_tipo"]["parafrasis"] >= 0.4
