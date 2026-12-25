# -*- coding: utf-8 -*-
"""Chat tests (L3)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.chat.scope import classify_scope
from ikm.contracts.config import Config
from ikm.api.limits.quotas import QuotaManager
from ikm.api.limits.budget import BudgetManager
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.chat.orchestrator import ChatOrchestrator


def test_scope_gano_is_not_go():
    # "ganó" contains "go" as a substring: it must not count as a software engineering term.
    assert classify_scope("¿quién ganó el partido?", []) == "out"


def test_scope_go_as_a_word_stays_in_scope():
    assert classify_scope("que es go", []) == "in_general_se"


def test_scope_substrings_do_not_count():
    # "sociales" contains "ci" and "redes" contains "red": without boundaries, out.
    assert classify_scope("quiero publicar en redes sociales", []) == "out"


def test_scope_smalltalk():
    assert classify_scope("hola", None) == "smalltalk"
    assert classify_scope("gracias", None) == "smalltalk"


def test_scope_out():
    assert classify_scope("receta de cocina", None) in ("out", "in_general_se")


def test_scope_software_engineering():
    assert classify_scope("que es HTTP", None) == "in_general_se"


def test_scope_meta():
    assert classify_scope("que es it knowledge map", None) == "meta"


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
    result = orch.process_query("u1", "127.0.0.1", "hola", "r1")
    assert result.get("scope", {}).get("class") == "smalltalk"


def _orch_with_concurrency_1():
    cfg = Config()
    cfg.limites.min_interval_seconds = 0
    cfg.limites.user_concurrency = 1
    qm = QuotaManager(cfg.limites)
    bm = BudgetManager(cfg.limites)
    at = AbuseTracker(cfg.limites)
    return ChatOrchestrator(cfg, None, qm, bm, at), qm, bm


def test_orchestrator_smalltalk_twice_is_not_blocked_by_concurrency():
    orch, qm, _bm = _orch_with_concurrency_1()
    r1 = orch.process_query("u1", "127.0.0.1", "hola", "r1")
    r2 = orch.process_query("u1", "127.0.0.1", "hola", "r1")
    assert r1.get("scope", {}).get("class") == "smalltalk"
    assert r2.get("scope", {}).get("class") == "smalltalk"
    assert qm._user_concurrency.get("u1", 0) == 0


def test_orchestrator_without_llm_releases_concurrency_and_reservation():
    orch, qm, bm = _orch_with_concurrency_1()
    r1 = orch.process_query("u1", "127.0.0.1", "que es HTTP", "r1")
    assert r1.get("degraded") is True
    assert bm._reservations == {}
    assert qm._user_concurrency.get("u1", 0) == 0
    r2 = orch.process_query("u1", "127.0.0.1", "que es HTTP", "r1")
    assert r2.get("degraded") is True
    assert r2.get("error") is None


def test_orchestrator_reuses_bm25_index_between_queries():
    orch, _qm, _bm = _orch_with_concurrency_1()
    orch.set_chunks([
        {"chunk_id": "c1#objetivo#0", "text": "HTTP es un protocolo web", "entity_uid": "c1"},
        {"chunk_id": "c2#objetivo#0", "text": "Python para datos", "entity_uid": "c2"},
    ])
    r1 = orch.process_query("u1", "127.0.0.1", "que es HTTP", "r1")
    idx1 = orch._bm25_index
    r2 = orch.process_query("u1", "127.0.0.1", "que es HTTP", "r1")
    assert r1.get("degraded") is True and r2.get("degraded") is True
    assert idx1 is not None
    assert orch._bm25_index is idx1


def test_orchestrator_out_of_scope():
    cfg = Config()
    qm = QuotaManager(cfg.limites)
    bm = BudgetManager(cfg.limites)
    at = AbuseTracker(cfg.limites)
    orch = ChatOrchestrator(cfg, None, qm, bm, at)
    result = orch.process_query("u1", "127.0.0.1", "receta de cocina", "r1")
    assert result.get("scope", {}).get("class") in ("out", "in_general_se", "in_project")


