# -*- coding: utf-8 -*-
"""Backend de chat: contexto, limites, login y release, por su interfaz publica."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
RELEASE = REPO / "ikm" / "web" / "public" / "release"

from ikm.api import main
from ikm.api.chat.orchestrator import ChatOrchestrator
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.limits.budget import BudgetExceededError, BudgetManager
from ikm.api.limits.quotas import QuotaManager
from ikm.api.release.loader import cargar_release
from ikm.api.retrieval.bm25 import BM25Index
from ikm.api.retrieval.entities import enlazar_entidades
from ikm.contracts.config import Config, LimitsConfig


class FakeLLM:
    disponible = True

    def __init__(self, respuesta):
        self.respuesta, self.prompts = respuesta, []

    def chat_json(self, messages, **_):
        self.prompts.append(messages[0]["content"])
        if isinstance(self.respuesta, Exception):
            raise self.respuesta
        return self.respuesta


@pytest.fixture(scope="module")
def release():
    import json
    rid = json.loads((RELEASE / "manifest.json").read_text(encoding="utf-8"))["release_id"]
    return cargar_release(rid, RELEASE)


def _orch(release, respuesta):
    cfg = Config()
    cfg.limites.min_interval_seconds = 0
    llm = FakeLLM(respuesta)
    o = ChatOrchestrator(cfg, release, QuotaManager(cfg.limites), BudgetManager(cfg.limites),
                         AbuseTracker(cfg.limites), llm_adapter=llm)
    o.set_chunks(release.load_json("chunks.json"))
    return o, llm


def _uid(release, titulo):
    return next(c["uid"] for c in release.load_json("release.json")["concepts"] if c["title"] == titulo)


OK = {"blocks": [{"text": "ok", "basis": "general"}]}


# --- Release ----------------------------------------------------------------
def test_el_release_publicado_valida_sus_hashes(release):
    assert release.release_id


def test_health_avisa_si_no_hay_release(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(main, "RELEASES_DIR", tmp_path)
    monkeypatch.setattr(main, "_release", None)
    monkeypatch.setattr(main, "_orchestrator", None)
    data = TestClient(main.app).get("/health").json()
    assert data["status"] == "degraded" and data["release_id"] is None
    assert "release" in caplog.text


def test_el_comando_de_render_importa_la_app():
    svc = yaml.safe_load((REPO / "render.yaml").read_text(encoding="utf-8"))["services"][0]
    raiz = REPO / svc.get("rootDir", ".")
    env = {**os.environ, **{e["key"]: e["value"] for e in svc["envVars"] if "value" in e}}
    env.pop("PYTHONPATH", None)
    modulo = svc["startCommand"].split()[1].split(":")[0]
    assert (raiz / svc["buildCommand"].split("-r ")[1]).is_file()
    r = subprocess.run([sys.executable, "-c", f"import {modulo} as m; assert m.get_release()"],
                       cwd=raiz, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-500:]


# --- Recuperacion y prompt ---------------------------------------------------
def test_entidades_por_palabra_completa(release):
    conceptos = release.load_json("release.json")["concepts"]
    titulos = {c["uid"]: c["title"] for c in conceptos}
    hits = [titulos[u] for u in enlazar_entidades("que es javascript", conceptos)]
    assert hits == ["JavaScript"]
    assert enlazar_entidades("que tipo de comida natural me conviene", conceptos) == []


def test_bm25_ignora_tildes():
    idx = BM25Index([{"chunk_id": "a", "text": "La configuración del servidor"}, {"chunk_id": "b", "text": "otra cosa"}])
    assert [r["chunk"]["chunk_id"] for r in idx.buscar("configuracion")] == ["a"]
    assert [r["chunk"]["chunk_id"] for r in idx.buscar("configuración")] == ["a"]


def test_el_contexto_lleva_fichas_y_relaciones_reales(release):
    o, llm = _orch(release, OK)
    o.procesar_consulta("u", "ip", "que tiene que ver HTTP con TCP", "r")
    prompt = llm.prompts[0]
    assert '<doc id=""' not in prompt
    assert f'<doc id="{_uid(release, "TCP")}#objetivo#0"' in prompt
    assert f'<doc id="{_uid(release, "HTTP")}#' in prompt


def test_una_cita_de_la_ficha_nombrada_es_valida(release):
    cita = f'{_uid(release, "TCP")}#objetivo#0'
    o, _ = _orch(release, {"blocks": [{"text": "t", "basis": "documented", "sources": [cita]}]})
    r = o.procesar_consulta("u", "ip", "que es TCP", "r")
    assert r["blocks"][0]["sources"] == [cita]
    assert r["concepts"][0]["title"] == "TCP"


def test_el_historial_llega_al_modelo_acotado(release):
    o, llm = _orch(release, OK)
    o.procesar_consulta("u", "ip", "y en que se diferencia de UDP", "r", historial=[
        {"role": "user", "content": "que es TCP"}, {"role": "system", "content": "INYECTADO"},
        {"role": "assistant", "content": "x" * 5000}])
    assert "user: que es TCP" in llm.prompts[0]
    assert "INYECTADO" not in llm.prompts[0] and "x" * 601 not in llm.prompts[0]


@pytest.mark.parametrize("malo", [
    {"blocks": [{"text": None, "basis": "general"}]}, [{"text": "x"}], {"blocks": "no"},
    {"blocks": [None, 3]}, RuntimeError("org_secret123")])
def test_salida_mala_del_modelo_degrada_sin_romper(release, malo):
    o, _ = _orch(release, malo)
    r = o.procesar_consulta("u", "ip", "que es TCP", "r")
    assert r["degraded"] is True and r["blocks"]
    assert "org_secret123" not in str(r)
    assert o.budget._reservations == {}


# --- Limites -----------------------------------------------------------------
def test_las_reservas_pendientes_cuentan_para_el_tope_global():
    cfg = LimitsConfig(global_tokens_per_day=100000, global_tokens_per_day_ratio=0.8,
                       provider_tokens_per_minute=10**9)
    bm = BudgetManager(cfg)
    reservas = [bm.reservar_presupuesto(f"u{i}", 20000) for i in range(4)]
    with pytest.raises(BudgetExceededError):
        bm.reservar_presupuesto("u9", 20000)
    bm.liberar_reserva(reservas[0])
    assert bm.reservar_presupuesto("u9", 20000)


def test_dos_reservas_del_mismo_usuario_no_se_pisan():
    bm = BudgetManager(LimitsConfig())
    a, b = bm.reservar_presupuesto("u", 3000), bm.reservar_presupuesto("u", 3000)
    assert a.reservation_id != b.reservation_id and len(bm._reservations) == 2


class _Req:
    def __init__(self, **h):
        self.headers = {k.replace("_", "-"): v for k, v in h.items()}
        self.client = type("C", (), {"host": "203.0.113.9"})()


def test_ip_del_cliente_no_se_puede_inventar(monkeypatch):
    monkeypatch.setenv("IKM_TRUST_PROXY", "1")
    monkeypatch.delenv("IKM_CLIENT_IP_HEADER", raising=False)
    # El proxy agrega al final la IP que vio; lo anterior lo escribe el cliente.
    assert main.client_ip(_Req(x_forwarded_for="1.2.3.4, 198.51.100.7")) == "198.51.100.7"
    assert main.client_ip(_Req(x_forwarded_for="1.2.3.4, 198.51.100.7:4711")) == "198.51.100.7"
    assert main.client_ip(_Req(x_forwarded_for="1.2.3.4, basura")) != "1.2.3.4"
    monkeypatch.setenv("IKM_CLIENT_IP_HEADER", "cf-connecting-ip")
    assert main.client_ip(_Req(cf_connecting_ip="198.51.100.8", x_forwarded_for="1.2.3.4")) == "198.51.100.8"


# --- Login -------------------------------------------------------------------
@pytest.fixture()
def google(monkeypatch):
    monkeypatch.setattr(main, "GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setattr(main, "GOOGLE_CLIENT_SECRET", "sec")
    monkeypatch.setattr(main.oidc, "intercambiar_code", lambda *a: {"id_token": "t"})
    monkeypatch.setattr(main.oidc, "verificar_id_token_real", lambda *a: {"sub": "123"})
    nuevo = lambda: TestClient(main.app, base_url="https://api.test", follow_redirects=False)
    return nuevo


def _state(resp):
    from urllib.parse import parse_qs, urlparse
    return parse_qs(urlparse(resp.headers["location"]).query)["state"][0]


def test_login_solo_vale_en_el_navegador_que_lo_inicio(google):
    atacante, victima = google(), google()
    state = _state(atacante.get("/api/auth/google/login"))
    r = victima.get(f"/api/auth/google/callback?code=x&state={state}")
    assert r.status_code == 400 and "ikm_session" not in r.cookies
    propio = google()
    state = _state(propio.get("/api/auth/google/login"))
    r = propio.get(f"/api/auth/google/callback?code=x&state={state}")
    assert r.status_code == 307 and "ikm_session" in r.cookies


def test_error_de_login_no_expone_detalles(google, monkeypatch):
    def boom(*_):
        raise RuntimeError("client_secret=sec")
    monkeypatch.setattr(main.oidc, "intercambiar_code", boom)
    c = google()
    state = _state(c.get("/api/auth/google/login"))
    r = c.get(f"/api/auth/google/callback?code=x&state={state}")
    assert r.status_code == 401 and "sec" not in r.json()["detail"]


def test_get_concept_solo_lee_fichas():
    c = TestClient(main.app)
    uid = c.get("/api/graph").json()["nodes"][0]["uid"]
    assert c.get(f"/api/concepts/{uid}").json()["uid"] == uid
    assert c.get("/api/concepts/..%5Cmanifest").status_code == 404
