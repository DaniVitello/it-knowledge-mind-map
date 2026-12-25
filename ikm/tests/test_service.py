# -*- coding: utf-8 -*-
"""Tests de modulos de servicio (L2-L3)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.contracts.config import LimitsConfig
from ikm.api.limits.quotas import QuotaManager
from ikm.api.limits.budget import BudgetManager
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.auth.sessions import SessionManager
from ikm.api.auth.csrf import CSRFValidator
from ikm.api.retrieval.bm25 import BM25Index, search_bm25


class _FakeClient:
    host = "203.0.113.9"


class _FakeRequest:
    def __init__(self):
        self.headers = {"x-forwarded-for": "198.51.100.7, 10.0.0.1"}
        self.client = _FakeClient()


def test_client_ip_sin_trust_proxy_ignora_x_forwarded_for(monkeypatch):
    from ikm.api.main import client_ip
    monkeypatch.delenv("IKM_TRUST_PROXY", raising=False)
    assert client_ip(_FakeRequest()) == "203.0.113.9"


def test_client_ip_con_trust_proxy_usa_primer_forwarded(monkeypatch):
    from ikm.api.main import client_ip
    monkeypatch.setenv("IKM_TRUST_PROXY", "1")
    assert client_ip(_FakeRequest()) == "198.51.100.7"


def test_pending_oidc_expirado_se_poda_en_el_proximo_acceso():
    from ikm.api.main import _pending_oidc, _pending_oidc_put, _pending_oidc_pop
    old_state = "estado_expirado_test"
    _pending_oidc[old_state] = {
        "nonce": "n", "verifier": "v",
        "created_at": time.monotonic() - 601,
    }
    try:
        _pending_oidc_put("estado_nuevo_test", "n2", "v2")
        assert old_state not in _pending_oidc
        # El entry recien creado sobrevive a la poda y se consume al usarlo.
        pending = _pending_oidc_pop("estado_nuevo_test")
        assert pending is not None and pending["nonce"] == "n2"
        assert "estado_nuevo_test" not in _pending_oidc
    finally:
        _pending_oidc.pop(old_state, None)
        _pending_oidc.pop("estado_nuevo_test", None)


def test_pending_oidc_pop_expirado_devuelve_none():
    from ikm.api.main import _pending_oidc, _pending_oidc_pop
    old_state = "estado_expirado_pop_test"
    _pending_oidc[old_state] = {
        "nonce": "n", "verifier": "v",
        "created_at": time.monotonic() - 601,
    }
    try:
        assert _pending_oidc_pop(old_state) is None
        assert old_state not in _pending_oidc
    finally:
        _pending_oidc.pop(old_state, None)


def test_oidc_sin_verificador_inseguro_expuesto():
    from ikm.api.auth import oidc
    # El stub sin firma ya no se expone con el nombre de produccion.
    assert not hasattr(oidc, "verify_id_token")
    assert hasattr(oidc, "verify_id_token_TESTS_ONLY")
    assert hasattr(oidc, "verify_signed_id_token")


def test_oidc_stub_solo_tests_parsea_jwt_de_prueba():
    import base64
    import json as _json

    from ikm.api.auth.oidc import verify_id_token_TESTS_ONLY

    def _b64(obj):
        return base64.urlsafe_b64encode(
            _json.dumps(obj).encode("utf-8")).rstrip(b"=").decode("ascii")

    token = ".".join([
        _b64({"alg": "none", "typ": "JWT"}),
        _b64({"aud": "cid", "nonce": "n1", "email_verified": True,
              "iss": "https://accounts.google.com"}),
        "firma",
    ])
    data = verify_id_token_TESTS_ONLY(token, "cid", "n1")
    assert data["aud"] == "cid"


def test_quota_check_length():
    cfg = LimitsConfig(max_message_chars=10)
    qm = QuotaManager(cfg)
    try:
        qm.check_length("a" * 20)
        assert False, "should raise"
    except Exception:
        pass
    qm.check_length("short")
    assert True


def test_budget_estimar_tokens():
    cfg = LimitsConfig()
    bm = BudgetManager(cfg)
    est = bm.estimate_tokens("hello world", context_tokens=100)
    assert est > 0
    assert est > 100


def test_budget_reservar_y_contabilizar():
    cfg = LimitsConfig(user_tokens_per_day=1000)
    bm = BudgetManager(cfg)
    res = bm.reserve_budget("u1", 100)
    assert res is not None
    bm.record_actual_usage(res, 50)
    remaining = bm.get_remaining_budget("u1")
    assert remaining["used_tokens"] == 50


def test_budget_provider_tpm_cuenta_tokens_reales():
    cfg = LimitsConfig(provider_tokens_per_minute=1000, provider_tpm_margin=0.0)
    bm = BudgetManager(cfg)
    res = bm.reserve_budget("u1", 600)
    bm.record_actual_usage(res, 600)
    # 600 usados + 500 pedidos > 1000/minuto: debe rechazar.
    rejected = False
    try:
        bm.reserve_budget("u1", 500)
    except Exception:
        rejected = True
    assert rejected
    # 600 + 400 = 1000 no supera el tope.
    res2 = bm.reserve_budget("u1", 400)
    assert res2 is not None


def test_budget_global_cap_desde_config_explicita():
    cfg = LimitsConfig(global_tokens_per_day=1000, global_tokens_per_day_ratio=0.5,
                       user_tokens_per_day=100000)
    bm = BudgetManager(cfg)
    res = bm.reserve_budget("u1", 400)
    bm.record_actual_usage(res, 400)
    # Tope global = 0.5 * 1000 = 500; 400 + 200 > 500: debe rechazar.
    rejected = False
    try:
        bm.reserve_budget("u1", 200)
    except Exception:
        rejected = True
    assert rejected


def test_abuse_offtopic():
    cfg = LimitsConfig(offtopic_per_day=2)
    at = AbuseTracker(cfg)
    at.record_new_account("u1")
    assert at.is_new_account("u1") is True
    assert at.new_account_quota_factor("u1") == 0.5
    c1 = at.record_offtopic("u1")
    c2 = at.record_offtopic("u1")
    assert c1 == 1
    assert c2 == 2
    assert at.offtopic_exceeded("u1") is True


def test_session_crear_validar():
    sm = SessionManager(secret_key="test-secret")
    result = sm.create_session("u1")
    assert "session_id" in result
    sid = result["session_id"]
    session = sm.validate_session(sid)
    assert session["user_id"] == "u1"


def test_session_revocar():
    sm = SessionManager(secret_key="test-secret")
    result = sm.create_session("u1")
    sid = result["session_id"]
    sm.revoke_session(sid)
    assert sm.get_user(sid) is None


def test_csrf_validar():
    csrf = CSRFValidator(allowed_origins={"http://localhost:3000"})
    token = csrf.generate_token("session_hash_1")
    assert csrf.validate_token("session_hash_1", token) is True
    assert csrf.validate_token("session_hash_1", "wrong") is False


def test_csrf_origin():
    csrf = CSRFValidator(allowed_origins={"http://localhost:3000"})
    assert csrf.validate_origin("http://localhost:3000") is True
    assert csrf.validate_origin("http://evil.com") is False


def test_bm25_buscar():
    chunks = [
        {"chunk_id": "c1#obj#0", "text": "HTTP es un protocolo de transferencia de hipertexto", "entity_uid": "c1"},
        {"chunk_id": "c2#obj#0", "text": "TCP es un protocolo de transporte confiable", "entity_uid": "c2"},
        {"chunk_id": "c3#obj#0", "text": "DNS resuelve nombres de dominio a direcciones IP", "entity_uid": "c3"},
    ]
    results = search_bm25("protocolo HTTP", chunks, top_k=2)
    assert len(results) >= 1
    assert results[0]["chunk"]["chunk_id"] == "c1#obj#0"


def test_bm25_index():
    chunks = [
        {"chunk_id": "c1#obj#0", "text": "HTTP protocolo", "entity_uid": "c1"},
    ]
    idx = BM25Index(chunks)
    assert len(idx.doc_tokens) == 1
    assert idx.avg_dl > 0


def _chunks_bm25():
    return [
        {"chunk_id": "c1#obj#0", "text": "HTTP es un protocolo web de transferencia", "entity_uid": "c1"},
        {"chunk_id": "c2#obj#0", "text": "HTTP HTTP HTTP en redes y protocolos", "entity_uid": "c2"},
        {"chunk_id": "c3#obj#0", "text": "Python para analisis de datos", "entity_uid": "c3"},
    ]


def test_bm25_precomputado_mismo_ranking_que_en_memoria():
    from ikm.content.derived_data import generate_bm25_index
    chunks = _chunks_bm25()
    precomputed = generate_bm25_index(chunks)
    idx_mem = BM25Index(chunks)
    idx_pre = BM25Index(chunks, precomputed=precomputed)
    r_mem = idx_mem.search("protocolo HTTP", top_k=10)
    r_pre = idx_pre.search("protocolo HTTP", top_k=10)
    assert [r["chunk"]["chunk_id"] for r in r_pre] == [r["chunk"]["chunk_id"] for r in r_mem]
    assert len(r_pre) == len(r_mem)
    for a, b in zip(r_pre, r_mem):
        assert abs(a["score"] - b["score"]) < 1e-9


def test_bm25_precomputado_incompatible_cae_a_memoria():
    chunks = _chunks_bm25()
    idx_pre = BM25Index(chunks, precomputed={"chunk_ids": ["no-existe"]})
    r_pre = idx_pre.search("protocolo HTTP", top_k=10)
    r_mem = BM25Index(chunks).search("protocolo HTTP", top_k=10)
    assert [r["chunk"]["chunk_id"] for r in r_pre] == [r["chunk"]["chunk_id"] for r in r_mem]

