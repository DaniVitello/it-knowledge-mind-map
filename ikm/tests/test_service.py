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
from ikm.api.retrieval.bm25 import BM25Index, buscar_bm25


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
    estado_viejo = "estado_expirado_test"
    _pending_oidc[estado_viejo] = {
        "nonce": "n", "verifier": "v",
        "created_at": time.monotonic() - 601,
    }
    try:
        _pending_oidc_put("estado_nuevo_test", "n2", "v2")
        assert estado_viejo not in _pending_oidc
        # El entry recien creado sobrevive a la poda y se consume al usarlo.
        pending = _pending_oidc_pop("estado_nuevo_test")
        assert pending is not None and pending["nonce"] == "n2"
        assert "estado_nuevo_test" not in _pending_oidc
    finally:
        _pending_oidc.pop(estado_viejo, None)
        _pending_oidc.pop("estado_nuevo_test", None)


def test_pending_oidc_pop_expirado_devuelve_none():
    from ikm.api.main import _pending_oidc, _pending_oidc_pop
    estado_viejo = "estado_expirado_pop_test"
    _pending_oidc[estado_viejo] = {
        "nonce": "n", "verifier": "v",
        "created_at": time.monotonic() - 601,
    }
    try:
        assert _pending_oidc_pop(estado_viejo) is None
        assert estado_viejo not in _pending_oidc
    finally:
        _pending_oidc.pop(estado_viejo, None)


def test_oidc_sin_verificador_inseguro_expuesto():
    from ikm.api.auth import oidc
    # El stub sin firma ya no se expone con el nombre de produccion.
    assert not hasattr(oidc, "verificar_id_token")
    assert hasattr(oidc, "verificar_id_token_SOLO_TESTS")
    assert hasattr(oidc, "verificar_id_token_real")


def test_oidc_stub_solo_tests_parsea_jwt_de_prueba():
    import base64
    import json as _json

    from ikm.api.auth.oidc import verificar_id_token_SOLO_TESTS

    def _b64(obj):
        return base64.urlsafe_b64encode(
            _json.dumps(obj).encode("utf-8")).rstrip(b"=").decode("ascii")

    token = ".".join([
        _b64({"alg": "none", "typ": "JWT"}),
        _b64({"aud": "cid", "nonce": "n1", "email_verified": True,
              "iss": "https://accounts.google.com"}),
        "firma",
    ])
    data = verificar_id_token_SOLO_TESTS(token, "cid", "n1")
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
    est = bm.estimar_tokens("hello world", contexto_tokens=100)
    assert est > 0
    assert est > 100


def test_budget_reservar_y_contabilizar():
    cfg = LimitsConfig(user_tokens_per_day=1000)
    bm = BudgetManager(cfg)
    res = bm.reservar_presupuesto("u1", 100)
    assert res is not None
    bm.contabilizar_uso_real(res, 50)
    restante = bm.obtener_presupuesto_restante("u1")
    assert restante["used_tokens"] == 50


def test_budget_provider_tpm_cuenta_tokens_reales():
    cfg = LimitsConfig(provider_tokens_per_minute=1000, provider_tpm_margin=0.0)
    bm = BudgetManager(cfg)
    res = bm.reservar_presupuesto("u1", 600)
    bm.contabilizar_uso_real(res, 600)
    # 600 usados + 500 pedidos > 1000/minuto: debe rechazar.
    rechazado = False
    try:
        bm.reservar_presupuesto("u1", 500)
    except Exception:
        rechazado = True
    assert rechazado
    # 600 + 400 = 1000 no supera el tope.
    res2 = bm.reservar_presupuesto("u1", 400)
    assert res2 is not None


def test_budget_global_cap_desde_config_explicita():
    cfg = LimitsConfig(global_tokens_per_day=1000, global_tokens_per_day_ratio=0.5,
                       user_tokens_per_day=100000)
    bm = BudgetManager(cfg)
    res = bm.reservar_presupuesto("u1", 400)
    bm.contabilizar_uso_real(res, 400)
    # Tope global = 0.5 * 1000 = 500; 400 + 200 > 500: debe rechazar.
    rechazado = False
    try:
        bm.reservar_presupuesto("u1", 200)
    except Exception:
        rechazado = True
    assert rechazado


def test_abuse_offtopic():
    cfg = LimitsConfig(offtopic_per_day=2)
    at = AbuseTracker(cfg)
    at.registrar_cuenta_nueva("u1")
    assert at.es_cuenta_nueva("u1") is True
    assert at.factor_cuenta_nueva("u1") == 0.5
    c1 = at.registrar_offtopic("u1")
    c2 = at.registrar_offtopic("u1")
    assert c1 == 1
    assert c2 == 2
    assert at.offtopic_excedido("u1") is True


def test_session_crear_validar():
    sm = SessionManager(secret_key="test-secret")
    result = sm.crear_sesion("u1")
    assert "session_id" in result
    sid = result["session_id"]
    session = sm.validar_sesion(sid)
    assert session["user_id"] == "u1"


def test_session_revocar():
    sm = SessionManager(secret_key="test-secret")
    result = sm.crear_sesion("u1")
    sid = result["session_id"]
    sm.revocar_sesion(sid)
    assert sm.obtener_usuario(sid) is None


def test_csrf_validar():
    csrf = CSRFValidator(allowed_origins={"http://localhost:3000"})
    token = csrf.generar_token("session_hash_1")
    assert csrf.validar_token("session_hash_1", token) is True
    assert csrf.validar_token("session_hash_1", "wrong") is False


def test_csrf_origin():
    csrf = CSRFValidator(allowed_origins={"http://localhost:3000"})
    assert csrf.validar_origin("http://localhost:3000") is True
    assert csrf.validar_origin("http://evil.com") is False


def test_bm25_buscar():
    chunks = [
        {"chunk_id": "c1#obj#0", "text": "HTTP es un protocolo de transferencia de hipertexto", "entity_uid": "c1"},
        {"chunk_id": "c2#obj#0", "text": "TCP es un protocolo de transporte confiable", "entity_uid": "c2"},
        {"chunk_id": "c3#obj#0", "text": "DNS resuelve nombres de dominio a direcciones IP", "entity_uid": "c3"},
    ]
    results = buscar_bm25("protocolo HTTP", chunks, top_k=2)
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
    from ikm.content.derivados import generar_indice_bm25
    chunks = _chunks_bm25()
    precomputado = generar_indice_bm25(chunks)
    idx_mem = BM25Index(chunks)
    idx_pre = BM25Index(chunks, precomputed=precomputado)
    r_mem = idx_mem.buscar("protocolo HTTP", top_k=10)
    r_pre = idx_pre.buscar("protocolo HTTP", top_k=10)
    assert [r["chunk"]["chunk_id"] for r in r_pre] == [r["chunk"]["chunk_id"] for r in r_mem]
    assert len(r_pre) == len(r_mem)
    for a, b in zip(r_pre, r_mem):
        assert abs(a["score"] - b["score"]) < 1e-9


def test_bm25_precomputado_incompatible_cae_a_memoria():
    chunks = _chunks_bm25()
    idx_pre = BM25Index(chunks, precomputed={"chunk_ids": ["no-existe"]})
    r_pre = idx_pre.buscar("protocolo HTTP", top_k=10)
    r_mem = BM25Index(chunks).buscar("protocolo HTTP", top_k=10)
    assert [r["chunk"]["chunk_id"] for r in r_pre] == [r["chunk"]["chunk_id"] for r in r_mem]

