# -*- coding: utf-8 -*-
"""Tests de chat (L3)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.chat.scope import clasificar_alcance
from ikm.contracts.config import Config
from ikm.api.limits.quotas import QuotaManager
from ikm.api.limits.budget import BudgetManager
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.chat.orchestrator import ChatOrchestrator


def test_scope_gano_no_es_go():
    # "ganó" contiene "go" como substring: no debe contar como termino SE.
    assert clasificar_alcance("¿quién ganó el partido?", []) == "out"


def test_scope_go_como_palabra_sigue_en_alcance():
    assert clasificar_alcance("que es go", []) == "in_general_se"


def test_scope_substrings_no_cuentan():
    # "sociales" contiene "ci" y "redes" contiene "red": sin boundaries, out.
    assert clasificar_alcance("quiero publicar en redes sociales", []) == "out"


def test_scope_smalltalk():
    assert clasificar_alcance("hola", None) == "smalltalk"
    assert clasificar_alcance("gracias", None) == "smalltalk"


def test_scope_out():
    assert clasificar_alcance("receta de cocina", None) in ("out", "in_general_se")


def test_scope_se():
    assert clasificar_alcance("que es HTTP", None) == "in_general_se"


def test_scope_meta():
    assert clasificar_alcance("que es it knowledge map", None) == "meta"


def test_orchestrator_init():
    cfg = Config()
    qm = QuotaManager(cfg.limites)
    bm = BudgetManager(cfg.limites)
    at = AbuseTracker(cfg.limites)
    orch = ChatOrchestrator(cfg, None, qm, bm, at)
    assert orch.config == cfg


def test_orchestrator_smalltalk():
    cfg = Config()
    qm = QuotaManager(cfg.limites)
    bm = BudgetManager(cfg.limites)
    at = AbuseTracker(cfg.limites)
    orch = ChatOrchestrator(cfg, None, qm, bm, at)
    result = orch.procesar_consulta("u1", "127.0.0.1", "hola", "r1")
    assert result.get("scope", {}).get("class") == "smalltalk"


def _orch_con_concurrencia_1():
    cfg = Config()
    cfg.limites.min_interval_seconds = 0
    cfg.limites.user_concurrency = 1
    qm = QuotaManager(cfg.limites)
    bm = BudgetManager(cfg.limites)
    at = AbuseTracker(cfg.limites)
    return ChatOrchestrator(cfg, None, qm, bm, at), qm, bm


def test_orchestrator_smalltalk_dos_veces_sin_bloqueo_por_concurrencia():
    orch, qm, _bm = _orch_con_concurrencia_1()
    r1 = orch.procesar_consulta("u1", "127.0.0.1", "hola", "r1")
    r2 = orch.procesar_consulta("u1", "127.0.0.1", "hola", "r1")
    assert r1.get("scope", {}).get("class") == "smalltalk"
    assert r2.get("scope", {}).get("class") == "smalltalk"
    assert qm._user_concurrency.get("u1", 0) == 0


def test_orchestrator_sin_llm_libera_concurrencia_y_reserva():
    orch, qm, bm = _orch_con_concurrencia_1()
    r1 = orch.procesar_consulta("u1", "127.0.0.1", "que es HTTP", "r1")
    assert r1.get("degraded") is True
    assert bm._reservations == {}
    assert qm._user_concurrency.get("u1", 0) == 0
    r2 = orch.procesar_consulta("u1", "127.0.0.1", "que es HTTP", "r1")
    assert r2.get("degraded") is True
    assert r2.get("error") is None


def test_orchestrator_reusa_indice_bm25_entre_consultas():
    orch, _qm, _bm = _orch_con_concurrencia_1()
    orch.set_chunks([
        {"chunk_id": "c1#objetivo#0", "text": "HTTP es un protocolo web", "entity_uid": "c1"},
        {"chunk_id": "c2#objetivo#0", "text": "Python para datos", "entity_uid": "c2"},
    ])
    r1 = orch.procesar_consulta("u1", "127.0.0.1", "que es HTTP", "r1")
    idx1 = orch._bm25_index
    r2 = orch.procesar_consulta("u1", "127.0.0.1", "que es HTTP", "r1")
    assert r1.get("degraded") is True and r2.get("degraded") is True
    assert idx1 is not None
    assert orch._bm25_index is idx1


def test_orchestrator_out_of_scope():
    cfg = Config()
    qm = QuotaManager(cfg.limites)
    bm = BudgetManager(cfg.limites)
    at = AbuseTracker(cfg.limites)
    orch = ChatOrchestrator(cfg, None, qm, bm, at)
    result = orch.procesar_consulta("u1", "127.0.0.1", "receta de cocina", "r1")
    assert result.get("scope", {}).get("class") in ("out", "in_general_se", "in_project")


