"""Orquestacion de punta a punta con servicios falsos: sin red ni claves."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

import cli
import registry
import state
from llm.llm_groq import LLMUnavailableError
from llm.prompts import CONTRACT_SECTIONS
from pipeline.runner import Runner
from sources import backend as B
from sources.notebook import FakeBackend
from validation.validation import REQUIRED_SECTIONS

NOTA = """---
title: {t}
area: Backend
numero: {n}
seed_urls: ["https://docs.example.org/{t}", "https://www.rfc-editor.org/{t}"]
---
# {t}

## Qué abarca
- Caché distribuida

## Mis notas
- lo mío no se toca

<!-- ai:start -->
<!-- ai:end -->

## Relacionados
- [[02 - HTTP]]
"""

CUERPOS = {
    "Estado actual": "Fundamento estable: claves y expiración. Práctica moderna: réplicas administradas.",
    "Conexiones": "HTTP depende de cabeceras de caché. Redis complementa a PostgreSQL. Docker facilita el despliegue.",
    "Preguntas de repaso": "1. ¿Qué es?\n2. ¿Cuándo expira?\n3. ¿Cómo se invalida?",
}


def sintesis(omitir=()):
    return "\n\n".join(
        f"## {s}\n{CUERPOS.get(s, 'En Backend este apartado explica el tema con detalle suficiente.')}"
        for s in REQUIRED_SECTIONS if s not in omitir)


class Entorno:
    def __init__(self, tmp_path, titulos=("Cache",)):
        self.vault, self.workdir = tmp_path / "vault", tmp_path / "work"
        for i, t in enumerate(titulos, 1):
            p = self.vault / "03 - Backend" / f"{i:02d} - {t}.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(NOTA.format(t=t, n=i), encoding="utf-8")
        self.cfg = {"workdir": str(self.workdir), "vault_path": str(self.vault), "backend": {"provider": "fake"},
                    "retry_backoff_s": 0}
        self.backend = FakeBackend()
        self.prompts = []
        self.respuestas = []

    def conceptos(self):
        return registry.load_concepts(self.vault, self.cfg)

    async def llm(self, prompt):
        self.prompts.append(prompt)
        r = self.respuestas.pop(0) if self.respuestas else sintesis()
        if isinstance(r, Exception):
            raise r
        return r

    def runner(self):
        return Runner(cfg=self.cfg, llm=self.llm, backend=self.backend)

    def correr(self, **kw):
        return asyncio.run(self.runner().run_batch(self.conceptos(), **kw))

    def estado(self, i=0):
        return state.load_state(self.conceptos()[i].id, workdir=self.workdir)

    def nota(self, i=0):
        return self.conceptos()[i].note_path.read_text(encoding="utf-8")


@pytest.fixture
def env(tmp_path):
    return Entorno(tmp_path)


def test_el_prompt_pide_exactamente_las_secciones_que_el_validador_exige(env):
    assert CONTRACT_SECTIONS == REQUIRED_SECTIONS
    env.correr()
    for s in REQUIRED_SECTIONS:
        assert f"## {s}\n" in env.prompts[0]
    assert "español (á, é, í, ó, ú, ñ, ü)" in env.prompts[0]


def test_recorrido_completo_escribe_la_nota_con_sus_fuentes(env):
    rep = env.correr()
    assert (rep.completed, rep.failed) == (1, 0), [r.error for r in rep.results]
    assert rep.results[0].phases_completed == ["research", "synthesis", "validation", "writing"]
    texto = env.nota()
    assert "## Cómo funciona" in texto and "- lo mío no se toca" in texto
    assert "## Fuentes" in texto and "https://docs.example.org/Cache" in texto
    # El notebook se borra al terminar.
    assert all(n.deleted_at for n in env.backend.notebooks.values())


def test_lo_completado_no_se_repite(env):
    env.correr()
    env.correr()
    assert len(env.prompts) == 1


def test_si_la_validacion_falla_reintenta_diciendole_al_modelo_que_corregir(env):
    env.respuestas = [sintesis(omitir=["Detalles"])]
    rep = env.correr()
    assert rep.completed == 1
    assert "Seccion faltante: Detalles" in env.prompts[1]
    assert rep.results[0].phases_completed.count("research") == 1


def test_validacion_que_no_se_arregla_queda_fallida_y_despues_retoma_en_sintesis(env):
    env.respuestas = [sintesis(omitir=["Detalles"])] * 2
    assert env.correr().failed == 1
    st = env.estado()
    assert st.status.value == "failed" and "Detalles" in st.error
    investigaciones = len(env.backend.calls_of("research"))
    assert env.correr().completed == 1
    assert len(env.backend.calls_of("research")) == investigaciones


@pytest.mark.parametrize("corte", ["researching", "researched", "synthesized", "validated", "written"])
def test_retoma_desde_donde_se_corto(env, corte):
    env.correr()
    st = env.estado()
    st.status = state.ConceptStatus(corte)
    state.save_state(st, workdir=env.workdir)
    antes = len(env.prompts), len(env.backend.calls_of("research"))
    assert env.correr().completed == 1
    ahora = len(env.prompts), len(env.backend.calls_of("research"))
    esperado = {"researching": (1, 1), "researched": (1, 0)}.get(corte, (0, 0))
    assert (ahora[0] - antes[0], ahora[1] - antes[1]) == esperado


def test_corte_en_plena_sintesis_no_deja_un_estado_mentiroso(env):
    env.respuestas = [RuntimeError("se cayo")]
    env.correr()
    assert env.estado().status.value == "failed"
    assert "se cayo" in env.estado().last_error
    assert env.correr().completed == 1


def test_sin_cuota_del_modelo_pausa_el_lote_sin_quemar_conceptos(tmp_path):
    env = Entorno(tmp_path, ("Cache", "Colas", "Eventos"))
    env.respuestas = [sintesis(), LLMUnavailableError("cuota agotada")]
    rep = env.correr()
    assert (rep.completed, rep.failed, rep.blocked) == (1, 0, 2)
    assert "cuota agotada" in rep.paused_reason
    # El que estaba en curso conserva su investigacion; el siguiente no se toco.
    assert env.estado(1).status.value == "researched"
    assert env.estado(2) is None
    investigaciones = len(env.backend.calls_of("research"))
    rep = env.correr()
    assert (rep.completed, rep.blocked, rep.paused_reason) == (3, 0, None)
    assert len(env.backend.calls_of("research")) == investigaciones + 1


@pytest.mark.parametrize("error", [B.BackendAuthError("cookies vencidas"), B.BackendRateLimitError("cuota"),
                                   B.BackendCircuitOpenError(3, 3)])
def test_servicio_de_investigacion_caido_pausa_y_no_marca_fallidos(tmp_path, error):
    env = Entorno(tmp_path, ("Cache", "Colas"))

    async def caido(*_a, **_k):
        env.intentos = getattr(env, "intentos", 0) + 1
        raise error
    env.backend.research = caido
    rep = env.correr()
    assert (rep.failed, rep.blocked, env.intentos) == (0, 2, 1)
    assert env.estado(0).status.value == "pending"


def test_error_transitorio_se_reintenta(env):
    original, intentos = env.backend.research, []

    async def inestable(*a, **k):
        intentos.append(1)
        if len(intentos) == 1:
            raise B.BackendNetworkError("502")
        return await original(*a, **k)
    env.backend.research = inestable
    assert env.correr().completed == 1
    assert len(intentos) == 2


def test_sin_fuentes_no_se_inventa_una_nota(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text("\n".join(x for x in p.read_text(encoding="utf-8").splitlines() if "seed_urls" not in x), encoding="utf-8")
    rep = env.correr()
    assert rep.failed == 1 and "fuentes" in rep.results[0].error
    assert env.prompts == []


def test_una_edicion_a_mano_no_se_pisa_hasta_aprobarla(env, capsys):
    env.correr()
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("## Detalles\n", "## Detalles\nAgregado a mano. "), encoding="utf-8")
    rep = env.correr()
    assert (rep.needs_review, rep.failed) == (1, 0)
    assert "a mano" in rep.results[0].error
    assert env.correr().needs_review == 1
    Runner(cfg=env.cfg).approve(env.conceptos()[0])
    assert env.correr().completed == 1
    assert "Agregado a mano." in env.nota() and len(env.prompts) == 1


def test_lo_vencido_se_informa_y_solo_se_rehace_si_se_pide(env):
    env.correr()
    c = env.conceptos()[0]
    raw = env.workdir / "concepts" / c.id / "raw_research.json"
    d = json.loads(raw.read_text(encoding="utf-8"))
    assert d["researched_at"] and d["freshness_window_days"] > 0
    d["researched_at"] = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
    raw.write_text(json.dumps(d), encoding="utf-8")
    assert env.runner().plan(c) == ("stale", "research")
    env.correr()
    assert len(env.prompts) == 1
    assert env.correr(refresh="stale").completed == 1
    assert len(env.prompts) == 2
    assert env.runner().plan(c) == ("completed", None)


def test_si_la_verificacion_final_revienta_no_se_da_por_completado(env, monkeypatch):
    from utility import dod
    monkeypatch.setattr(dod, "verify_dod", lambda *a, **k: 1 / 0)
    rep = env.correr()
    assert rep.failed == 1 and env.estado().status.value != "completed"


def test_simular_no_escribe_en_el_vault_y_deja_la_vista_previa(env):
    antes = env.nota()
    rep = env.correr(dry_run=True)
    assert rep.results[0].status == "validated" and env.nota() == antes
    diff = env.workdir / "concepts" / env.conceptos()[0].id / "preview.diff"
    assert "+## Objetivo" in diff.read_text(encoding="utf-8")
    assert env.correr().completed == 1 and len(env.prompts) == 1


# --- CLI ---------------------------------------------------------------------

def ejecutar(env, monkeypatch, *args):
    import yaml
    ruta = env.vault.parent / "config.yaml"
    ruta.write_text(yaml.safe_dump(env.cfg), encoding="utf-8")
    monkeypatch.setattr(cli, "_make_llm", lambda cfg: env.llm)
    monkeypatch.setattr(cli, "_llm_problem", lambda cfg: None)
    return cli.main(["--config", str(ruta), *args])


def test_cli_run_usa_el_modelo_y_retoma_solo_lo_pendiente(env, monkeypatch, capsys):
    assert ejecutar(env, monkeypatch, "run") == 0
    assert "completed: 1" in capsys.readouterr().out
    assert ejecutar(env, monkeypatch, "validate") == 0
    assert "valid=True" in capsys.readouterr().out


def test_cli_run_pausado_sale_con_2_y_dice_como_seguir(env, monkeypatch, capsys):
    env.respuestas = [LLMUnavailableError("cuota agotada")]
    assert ejecutar(env, monkeypatch, "run") == 2
    out = capsys.readouterr().out
    assert "cuota agotada" in out and "volver a ejecutar" in out


def test_cli_check_lista_todo_lo_que_falta_antes_de_gastar_cuota(env, monkeypatch, capsys):
    env.cfg["vault_path"] = str(env.vault / "no-existe")
    env.cfg["backend"] = {"provider": "notebooklm", "notebooklm": {"auth_files": ["no-esta.json"]}}
    assert ejecutar(env, monkeypatch, "check") == 1
    out = capsys.readouterr().out
    assert "no-existe" in out and "no-esta.json" in out
    assert ejecutar(env, monkeypatch, "run") == 1
    assert env.prompts == []


def test_cli_add_crea_la_nota_y_el_pipeline_la_completa(env, monkeypatch, capsys):
    assert ejecutar(env, monkeypatch, "add", "VLAN / Segmentos", "--area", "Backend", "--idea", "Dominios de broadcast") == 0
    nueva = env.vault / "03 - Backend" / "02 - VLAN - Segmentos.md"
    texto = nueva.read_text(encoding="utf-8")
    assert "Dominios de broadcast" in texto and "<!-- ai:start -->" in texto
    assert [c.title for c in env.conceptos()] == ["Cache", "VLAN / Segmentos"]
    # Repetirlo no crea otra ni pisa la existente.
    assert ejecutar(env, monkeypatch, "add", "vlan / segmentos", "--area", "Backend") == 1
    assert ejecutar(env, monkeypatch, "add", "Otra", "--area", "No Existe") == 1
    assert len(list(env.vault.rglob("*.md"))) == 2


def test_cli_redo_rehace_lo_completado_pero_respeta_lo_editado_a_mano(env, monkeypatch, capsys):
    assert ejecutar(env, monkeypatch, "run") == 0
    assert ejecutar(env, monkeypatch, "run", "--concept", "cache", "--area", "Back-end", "--redo") == 0
    assert len(env.prompts) == 2
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("## Detalles\n", "## Detalles\nA mano. "), encoding="utf-8")
    assert ejecutar(env, monkeypatch, "run", "--redo") == 3
    assert len(env.prompts) == 2 and "A mano." in env.nota()


def test_cli_plan_muestra_que_haria_sin_ejecutar_nada(env, monkeypatch, capsys):
    assert ejecutar(env, monkeypatch, "plan") == 0
    assert "research: 1" in capsys.readouterr().out
    assert env.prompts == []


def test_cli_check_avisa_de_las_notas_que_el_pipeline_no_ve(env, monkeypatch, capsys):
    rota = env.vault / "03 - Backend" / "09 - Rota.md"
    rota.write_text("# Rota\n<!-- ai:start -->\n", encoding="utf-8")
    assert ejecutar(env, monkeypatch, "check") == 0
    assert "09 - Rota.md" in capsys.readouterr().out


def test_nota_con_crlf_se_verifica_igual(env):
    p = next(env.vault.rglob("*.md"))
    p.write_bytes(p.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
    assert env.correr().completed == 1
    assert env.correr().needs_review == 0


def test_cli_retry_retoma_solo_lo_fallido(tmp_path, monkeypatch, capsys):
    env = Entorno(tmp_path, ("Cache", "Colas"))
    env.respuestas = [sintesis(omitir=["Detalles"])] * 2
    assert ejecutar(env, monkeypatch, "run", "--limit", "1") == 1
    assert ejecutar(env, monkeypatch, "retry") == 0
    assert "Total: 1 | completed: 1" in capsys.readouterr().out
    assert env.estado(1) is None


# --- Lo escrito a mano no se pierde ------------------------------------------

def editar(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("## Detalles\n", "## Detalles\nA mano. "), encoding="utf-8")


def _redo_en_pausa(env):
    env.respuestas = [LLMUnavailableError("cuota")]
    env.correr(refresh="all")


@pytest.mark.parametrize("antes, despues", [
    (_redo_en_pausa, {}),
    (lambda e: e.correr(refresh="all", dry_run=True), {}),
    (lambda e: None, {"force_phase": "writing"}),
    (lambda e: None, {"refresh": "all"}),
], ids=["redo en pausa", "simulacion", "forzar solo una fase", "redo"])
def test_editar_a_mano_despues_de_cualquier_paso_nunca_se_pierde(env, antes, despues):
    env.correr()
    antes(env)
    editar(env)
    assert env.correr(**despues).needs_review == 1
    assert "A mano." in env.nota()
    assert env.correr().needs_review == 1
    assert "A mano." in env.nota()


def test_simular_con_force_no_habilita_a_pisar_despues(env):
    env.correr()
    editar(env)
    env.correr(force=True, dry_run=True)
    assert env.correr().needs_review == 1 and "A mano." in env.nota()


def test_lo_aprobado_solo_se_pisa_con_force(env):
    env.correr()
    editar(env)
    env.correr()
    env.runner().approve(env.conceptos()[0])
    assert env.correr().completed == 1
    rep = env.correr(refresh="all")
    assert rep.needs_review == 1 and "--force" in rep.results[0].error and "A mano." in env.nota()
    assert env.correr().completed == 1
    assert env.correr(force=True).completed == 1 and "A mano." not in env.nota()


def test_editar_mientras_el_modelo_redacta(env):
    env.correr()
    original = env.llm

    async def lento(prompt):
        editar(env)
        return await original(prompt)
    env.llm = lento
    assert env.correr(refresh="all").needs_review == 1 and "A mano." in env.nota()


def test_un_force_en_pausa_retoma_sin_volver_a_pedir_permiso(env):
    env.correr()
    editar(env)
    env.respuestas = [LLMUnavailableError("cuota")]
    assert env.correr(force=True).blocked == 1
    assert env.correr().completed == 1 and "A mano." not in env.nota()


def test_un_bloque_con_contenido_de_origen_desconocido_se_protege(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("<!-- ai:start -->", "<!-- ai:start -->\nTexto previo"), encoding="utf-8")
    assert env.correr().needs_review == 1 and "Texto previo" in env.nota()
    env.runner().approve(env.conceptos()[0])
    assert env.correr().completed == 1 and "Texto previo" in env.nota()


def test_un_bloque_previo_se_rehace_si_se_pide(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("<!-- ai:start -->", "<!-- ai:start -->\nTexto previo"), encoding="utf-8")
    assert env.correr(refresh="all").completed == 1 and "Texto previo" not in env.nota()


def test_un_estado_anterior_a_este_registro_sigue_reconociendo_lo_propio(env):
    env.correr()
    (env.workdir / "concepts" / env.conceptos()[0].id / "written.json").unlink()
    _redo_en_pausa(env)
    assert env.correr().completed == 1


def test_corte_justo_despues_de_escribir_no_parece_una_edicion_a_mano(env, monkeypatch):
    env.correr()
    from pipeline import runner as RN
    original = RN.writer.writing_phase

    def corta(*a, **k):
        original(*a, **k)
        raise KeyboardInterrupt
    monkeypatch.setattr(RN.writer, "writing_phase", corta)
    with pytest.raises(KeyboardInterrupt):
        env.correr(refresh="all")
    monkeypatch.setattr(RN.writer, "writing_phase", original)
    assert env.correr().completed == 1


# --- Servicio caido ----------------------------------------------------------

def _http(codigo):
    from urllib.error import HTTPError
    return HTTPError("https://api", codigo, "x", {}, None)


@pytest.mark.parametrize("error", [__import__("urllib.error").error.URLError("sin red"), _http(503), TimeoutError()], ids=["red", "503", "timeout"])
def test_modelo_caido_no_marca_fallidos_y_pausa(tmp_path, error):
    env = Entorno(tmp_path, ("Cache", "Colas", "Eventos"))
    env.respuestas = [error] * 20
    rep = env.correr()
    assert (rep.failed, rep.blocked) == (0, 3) and rep.paused_reason
    assert "Transicion" not in rep.paused_reason
    assert [env.estado(i).status.value for i in (0, 1)] == ["researched"] * 2 and env.estado(2) is None
    env.respuestas = []
    assert env.correr().completed == 3


@pytest.mark.parametrize("error", [B.BackendNetworkError("502"), B.BackendTimeout("research", "x"), ConnectionError("x")])
def test_investigacion_caida_no_marca_fallidos_y_pausa(tmp_path, error):
    env = Entorno(tmp_path, ("Cache", "Colas", "Eventos"))

    async def caido(*_a, **_k):
        raise error
    env.backend.research = caido
    rep = env.correr()
    assert (rep.failed, rep.blocked) == (0, 3) and rep.paused_reason


def test_un_concepto_que_siempre_agota_el_tiempo_no_frena_a_los_demas(tmp_path):
    env = Entorno(tmp_path, ("Cache", "Colas", "Eventos"))
    original = env.backend.research

    async def research(concept, *a, **k):
        if concept.title == "Cache":
            raise B.BackendTimeout("research", "x")
        return await original(concept, *a, **k)
    env.backend.research = research
    rep = env.correr()
    assert (rep.completed, rep.failed, rep.blocked) == (2, 0, 1) and rep.paused_reason


def test_un_pedido_rechazado_por_el_modelo_es_un_fallo_del_concepto(env):
    env.respuestas = [_http(413)]
    rep = env.correr()
    assert (rep.failed, rep.blocked, len(env.prompts)) == (1, 0, 1)


def test_una_nota_renombrada_en_plena_corrida_no_frena_a_las_demas(tmp_path):
    env = Entorno(tmp_path, ("Cache", "Colas", "Eventos"))
    original = env.llm

    async def llm(prompt):
        for p in env.vault.rglob("02 - Colas.md"):
            p.rename(p.with_name("02 - Otra.md"))
        return await original(prompt)
    env.llm = llm
    rep = env.correr()
    assert [r.status for r in rep.results] == ["completed", "failed", "completed"]
    assert "Colas" in rep.results[1].error and len(env.prompts) == 2
