"""End-to-end orchestration with fake services: no network, no keys."""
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

NOTE_TEMPLATE = """---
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

SECTION_BODIES = {
    "Estado actual": "Fundamento estable: claves y expiración. Práctica moderna: réplicas administradas.",
    "Conexiones": "HTTP depende de cabeceras de caché. Redis complementa a PostgreSQL. Docker facilita el despliegue.",
    "Preguntas de repaso": "1. ¿Qué es?\n2. ¿Cuándo expira?\n3. ¿Cómo se invalida?",
}


def make_synthesis(omit=()):
    return "\n\n".join(
        f"## {s}\n{SECTION_BODIES.get(s, 'En Backend este apartado explica el tema con detalle suficiente.')}"
        for s in REQUIRED_SECTIONS if s not in omit)


class Environment:
    def __init__(self, tmp_path, titles=("Cache",)):
        self.vault, self.workdir = tmp_path / "vault", tmp_path / "work"
        for i, t in enumerate(titles, 1):
            p = self.vault / "03 - Backend" / f"{i:02d} - {t}.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(NOTE_TEMPLATE.format(t=t, n=i), encoding="utf-8")
        self.cfg = {"workdir": str(self.workdir), "vault_path": str(self.vault), "backend": {"provider": "fake"},
                    "retry_backoff_s": 0}
        self.backend = FakeBackend()
        self.prompts = []
        self.queued_responses = []

    def concepts(self):
        return registry.load_concepts(self.vault, self.cfg)

    async def llm(self, prompt):
        self.prompts.append(prompt)
        r = self.queued_responses.pop(0) if self.queued_responses else make_synthesis()
        if isinstance(r, Exception):
            raise r
        return r

    def runner(self):
        return Runner(cfg=self.cfg, llm=self.llm, backend=self.backend)

    def run_batch(self, **kw):
        return asyncio.run(self.runner().run_batch(self.concepts(), **kw))

    def saved_state(self, i=0):
        return state.load_state(self.concepts()[i].id, workdir=self.workdir)

    def note_text(self, i=0):
        return self.concepts()[i].note_path.read_text(encoding="utf-8")


@pytest.fixture
def env(tmp_path):
    return Environment(tmp_path)


def test_prompt_asks_for_exactly_the_sections_the_validator_requires(env):
    assert CONTRACT_SECTIONS == REQUIRED_SECTIONS
    env.run_batch()
    for s in REQUIRED_SECTIONS:
        assert f"## {s}\n" in env.prompts[0]
    assert "español (á, é, í, ó, ú, ñ, ü)" in env.prompts[0]


def test_full_run_writes_the_note_with_its_sources(env):
    rep = env.run_batch()
    assert (rep.completed, rep.failed) == (1, 0), [r.error for r in rep.results]
    assert rep.results[0].phases_completed == ["research", "synthesis", "validation", "writing"]
    text = env.note_text()
    assert "## Cómo funciona" in text and "- lo mío no se toca" in text
    assert "## Fuentes" in text and "https://docs.example.org/Cache" in text
    # The notebook is deleted when done.
    assert all(n.deleted_at for n in env.backend.notebooks.values())


def test_completed_work_is_not_repeated(env):
    env.run_batch()
    env.run_batch()
    assert len(env.prompts) == 1


def test_failed_validation_retries_telling_the_model_what_to_fix(env):
    env.queued_responses = [make_synthesis(omit=["Detalles"])]
    rep = env.run_batch()
    assert rep.completed == 1
    assert "Seccion faltante: Detalles" in env.prompts[1]
    assert rep.results[0].phases_completed.count("research") == 1


def test_unfixed_validation_ends_failed_and_later_resumes_at_synthesis(env):
    env.queued_responses = [make_synthesis(omit=["Detalles"])] * 2
    assert env.run_batch().failed == 1
    st = env.saved_state()
    assert st.status.value == "failed" and "Detalles" in st.error
    research_calls = len(env.backend.calls_of("research"))
    assert env.run_batch().completed == 1
    assert len(env.backend.calls_of("research")) == research_calls


@pytest.mark.parametrize("interrupted_at", ["researching", "researched", "synthesized", "validated", "written"])
def test_resumes_where_it_was_interrupted(env, interrupted_at):
    env.run_batch()
    st = env.saved_state()
    st.status = state.ConceptStatus(interrupted_at)
    state.save_state(st, workdir=env.workdir)
    before = len(env.prompts), len(env.backend.calls_of("research"))
    assert env.run_batch().completed == 1
    after = len(env.prompts), len(env.backend.calls_of("research"))
    expected = {"researching": (1, 1), "researched": (1, 0)}.get(interrupted_at, (0, 0))
    assert (after[0] - before[0], after[1] - before[1]) == expected


def test_interruption_during_synthesis_leaves_no_false_state(env):
    env.queued_responses = [RuntimeError("se cayo")]
    env.run_batch()
    assert env.saved_state().status.value == "failed"
    assert "se cayo" in env.saved_state().last_error
    assert env.run_batch().completed == 1


def test_exhausted_model_quota_pauses_the_batch_without_burning_concepts(tmp_path):
    env = Environment(tmp_path, ("Cache", "Colas", "Eventos"))
    env.queued_responses = [make_synthesis(), LLMUnavailableError("cuota agotada")]
    rep = env.run_batch()
    assert (rep.completed, rep.failed, rep.blocked) == (1, 0, 2)
    assert "cuota agotada" in rep.paused_reason
    # The one in progress keeps its research; the next one was not touched.
    assert env.saved_state(1).status.value == "researched"
    assert env.saved_state(2) is None
    research_calls = len(env.backend.calls_of("research"))
    rep = env.run_batch()
    assert (rep.completed, rep.blocked, rep.paused_reason) == (3, 0, None)
    assert len(env.backend.calls_of("research")) == research_calls + 1


@pytest.mark.parametrize("error", [B.BackendAuthError("cookies vencidas"), B.BackendRateLimitError("cuota"),
                                   B.BackendCircuitOpenError(3, 3)])
def test_research_service_down_pauses_and_marks_nothing_failed(tmp_path, error):
    env = Environment(tmp_path, ("Cache", "Colas"))

    async def service_down(*_a, **_k):
        env.attempts = getattr(env, "attempts", 0) + 1
        raise error
    env.backend.research = service_down
    rep = env.run_batch()
    assert (rep.failed, rep.blocked, env.attempts) == (0, 2, 1)
    assert env.saved_state(0).status.value == "pending"


def test_transient_error_is_retried(env):
    original, attempts = env.backend.research, []

    async def flaky_research(*a, **k):
        attempts.append(1)
        if len(attempts) == 1:
            raise B.BackendNetworkError("502")
        return await original(*a, **k)
    env.backend.research = flaky_research
    assert env.run_batch().completed == 1
    assert len(attempts) == 2


def test_without_sources_no_note_is_made_up(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text("\n".join(x for x in p.read_text(encoding="utf-8").splitlines() if "seed_urls" not in x), encoding="utf-8")
    rep = env.run_batch()
    assert rep.failed == 1 and "fuentes" in rep.results[0].error
    assert env.prompts == []


def test_manual_edit_is_not_overwritten_until_approved(env, capsys):
    env.run_batch()
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("## Detalles\n", "## Detalles\nAgregado a mano. "), encoding="utf-8")
    rep = env.run_batch()
    assert (rep.needs_review, rep.failed) == (1, 0)
    assert "a mano" in rep.results[0].error
    assert env.run_batch().needs_review == 1
    Runner(cfg=env.cfg).approve(env.concepts()[0])
    assert env.run_batch().completed == 1
    assert "Agregado a mano." in env.note_text() and len(env.prompts) == 1


def test_stale_research_is_reported_and_only_redone_on_request(env):
    env.run_batch()
    c = env.concepts()[0]
    raw = env.workdir / "concepts" / c.id / "raw_research.json"
    d = json.loads(raw.read_text(encoding="utf-8"))
    assert d["researched_at"] and d["freshness_window_days"] > 0
    d["researched_at"] = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
    raw.write_text(json.dumps(d), encoding="utf-8")
    assert env.runner().plan(c) == ("stale", "research")
    env.run_batch()
    assert len(env.prompts) == 1
    assert env.run_batch(refresh="stale").completed == 1
    assert len(env.prompts) == 2
    assert env.runner().plan(c) == ("completed", None)


def test_crashing_final_check_does_not_mark_it_completed(env, monkeypatch):
    from utility import dod
    monkeypatch.setattr(dod, "verify_dod", lambda *a, **k: 1 / 0)
    rep = env.run_batch()
    assert rep.failed == 1 and env.saved_state().status.value != "completed"


def test_dry_run_does_not_write_to_the_vault_and_leaves_a_preview(env):
    before = env.note_text()
    rep = env.run_batch(dry_run=True)
    assert rep.results[0].status == "validated" and env.note_text() == before
    diff = env.workdir / "concepts" / env.concepts()[0].id / "preview.diff"
    assert "+## Objetivo" in diff.read_text(encoding="utf-8")
    assert env.run_batch().completed == 1 and len(env.prompts) == 1


# --- CLI ---------------------------------------------------------------------

def run_cli(env, monkeypatch, *args):
    import yaml
    config_path = env.vault.parent / "config.yaml"
    config_path.write_text(yaml.safe_dump(env.cfg), encoding="utf-8")
    monkeypatch.setattr(cli, "_make_llm", lambda cfg: env.llm)
    monkeypatch.setattr(cli, "_llm_problem", lambda cfg: None)
    return cli.main(["--config", str(config_path), *args])


def test_cli_run_uses_the_model_and_resumes_only_pending_work(env, monkeypatch, capsys):
    assert run_cli(env, monkeypatch, "run") == 0
    assert "completed: 1" in capsys.readouterr().out
    assert run_cli(env, monkeypatch, "validate") == 0
    assert "valid=True" in capsys.readouterr().out


def test_cli_paused_run_exits_with_2_and_says_how_to_continue(env, monkeypatch, capsys):
    env.queued_responses = [LLMUnavailableError("cuota agotada")]
    assert run_cli(env, monkeypatch, "run") == 2
    out = capsys.readouterr().out
    assert "cuota agotada" in out and "volver a ejecutar" in out


def test_cli_check_lists_everything_missing_before_spending_quota(env, monkeypatch, capsys):
    env.cfg["vault_path"] = str(env.vault / "no-existe")
    env.cfg["backend"] = {"provider": "notebooklm", "notebooklm": {"auth_files": ["no-esta.json"]}}
    assert run_cli(env, monkeypatch, "check") == 1
    out = capsys.readouterr().out
    assert "no-existe" in out and "no-esta.json" in out
    assert run_cli(env, monkeypatch, "run") == 1
    assert env.prompts == []


def test_cli_add_creates_the_note_and_the_pipeline_completes_it(env, monkeypatch, capsys):
    assert run_cli(env, monkeypatch, "add", "VLAN / Segmentos", "--area", "Backend", "--idea", "Dominios de broadcast") == 0
    new_note = env.vault / "03 - Backend" / "02 - VLAN - Segmentos.md"
    text = new_note.read_text(encoding="utf-8")
    assert "Dominios de broadcast" in text and "<!-- ai:start -->" in text
    assert [c.title for c in env.concepts()] == ["Cache", "VLAN / Segmentos"]
    # Repeating it neither creates another one nor overwrites the existing one.
    assert run_cli(env, monkeypatch, "add", "vlan / segmentos", "--area", "Backend") == 1
    assert run_cli(env, monkeypatch, "add", "Otra", "--area", "No Existe") == 1
    assert len(list(env.vault.rglob("*.md"))) == 2


def test_cli_redo_redoes_completed_work_but_respects_manual_edits(env, monkeypatch, capsys):
    assert run_cli(env, monkeypatch, "run") == 0
    assert run_cli(env, monkeypatch, "run", "--concept", "cache", "--area", "Back-end", "--redo") == 0
    assert len(env.prompts) == 2
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("## Detalles\n", "## Detalles\nA mano. "), encoding="utf-8")
    assert run_cli(env, monkeypatch, "run", "--redo") == 3
    assert len(env.prompts) == 2 and "A mano." in env.note_text()


def test_cli_plan_shows_what_it_would_do_without_running_anything(env, monkeypatch, capsys):
    assert run_cli(env, monkeypatch, "plan") == 0
    assert "research: 1" in capsys.readouterr().out
    assert env.prompts == []


def test_cli_check_warns_about_notes_the_pipeline_cannot_see(env, monkeypatch, capsys):
    broken_note = env.vault / "03 - Backend" / "09 - Rota.md"
    broken_note.write_text("# Rota\n<!-- ai:start -->\n", encoding="utf-8")
    assert run_cli(env, monkeypatch, "check") == 0
    assert "09 - Rota.md" in capsys.readouterr().out


def test_note_with_crlf_is_verified_the_same(env):
    p = next(env.vault.rglob("*.md"))
    p.write_bytes(p.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
    assert env.run_batch().completed == 1
    assert env.run_batch().needs_review == 0


def test_cli_retry_resumes_only_failed_work(tmp_path, monkeypatch, capsys):
    env = Environment(tmp_path, ("Cache", "Colas"))
    env.queued_responses = [make_synthesis(omit=["Detalles"])] * 2
    assert run_cli(env, monkeypatch, "run", "--limit", "1") == 1
    assert run_cli(env, monkeypatch, "retry") == 0
    assert "Total: 1 | completed: 1" in capsys.readouterr().out
    assert env.saved_state(1) is None


# --- What is written by hand is never lost -----------------------------------

def edit_by_hand(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("## Detalles\n", "## Detalles\nA mano. "), encoding="utf-8")


def _pause_during_redo(env):
    env.queued_responses = [LLMUnavailableError("cuota")]
    env.run_batch(refresh="all")


@pytest.mark.parametrize("before, after", [
    (_pause_during_redo, {}),
    (lambda e: e.run_batch(refresh="all", dry_run=True), {}),
    (lambda e: None, {"force_phase": "writing"}),
    (lambda e: None, {"refresh": "all"}),
], ids=["paused redo", "dry run", "force a single phase", "redo"])
def test_manual_edit_after_any_step_is_never_lost(env, before, after):
    env.run_batch()
    before(env)
    edit_by_hand(env)
    assert env.run_batch(**after).needs_review == 1
    assert "A mano." in env.note_text()
    assert env.run_batch().needs_review == 1
    assert "A mano." in env.note_text()


def test_dry_run_with_force_does_not_allow_overwriting_later(env):
    env.run_batch()
    edit_by_hand(env)
    env.run_batch(force=True, dry_run=True)
    assert env.run_batch().needs_review == 1 and "A mano." in env.note_text()


def test_approved_text_is_only_overwritten_with_force(env):
    env.run_batch()
    edit_by_hand(env)
    env.run_batch()
    env.runner().approve(env.concepts()[0])
    assert env.run_batch().completed == 1
    rep = env.run_batch(refresh="all")
    assert rep.needs_review == 1 and "--force" in rep.results[0].error and "A mano." in env.note_text()
    assert env.run_batch().completed == 1
    assert env.run_batch(force=True).completed == 1 and "A mano." not in env.note_text()


def test_editing_while_the_model_writes(env):
    env.run_batch()
    original = env.llm

    async def slow_model(prompt):
        edit_by_hand(env)
        return await original(prompt)
    env.llm = slow_model
    assert env.run_batch(refresh="all").needs_review == 1 and "A mano." in env.note_text()


def test_paused_force_resumes_without_asking_permission_again(env):
    env.run_batch()
    edit_by_hand(env)
    env.queued_responses = [LLMUnavailableError("cuota")]
    assert env.run_batch(force=True).blocked == 1
    assert env.run_batch().completed == 1 and "A mano." not in env.note_text()


def test_block_with_content_of_unknown_origin_is_protected(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("<!-- ai:start -->", "<!-- ai:start -->\nTexto previo"), encoding="utf-8")
    assert env.run_batch().needs_review == 1 and "Texto previo" in env.note_text()
    env.runner().approve(env.concepts()[0])
    assert env.run_batch().completed == 1 and "Texto previo" in env.note_text()


def test_previous_block_is_redone_on_request(env):
    p = next(env.vault.rglob("*.md"))
    p.write_text(p.read_text(encoding="utf-8").replace("<!-- ai:start -->", "<!-- ai:start -->\nTexto previo"), encoding="utf-8")
    assert env.run_batch(refresh="all").completed == 1 and "Texto previo" not in env.note_text()


def test_state_older_than_this_record_still_recognizes_its_own_text(env):
    env.run_batch()
    (env.workdir / "concepts" / env.concepts()[0].id / "written.json").unlink()
    _pause_during_redo(env)
    assert env.run_batch().completed == 1


def test_interruption_right_after_writing_does_not_look_like_a_manual_edit(env, monkeypatch):
    env.run_batch()
    from pipeline import runner as RN
    original = RN.writer.writing_phase

    def write_then_interrupt(*a, **k):
        original(*a, **k)
        raise KeyboardInterrupt
    monkeypatch.setattr(RN.writer, "writing_phase", write_then_interrupt)
    with pytest.raises(KeyboardInterrupt):
        env.run_batch(refresh="all")
    monkeypatch.setattr(RN.writer, "writing_phase", original)
    assert env.run_batch().completed == 1


# --- Servicio caido ----------------------------------------------------------

def _http_error(status_code):
    from urllib.error import HTTPError
    return HTTPError("https://api", status_code, "x", {}, None)


@pytest.mark.parametrize("error", [__import__("urllib.error").error.URLError("sin red"), _http_error(503), TimeoutError()], ids=["network", "503", "timeout"])
def test_model_down_marks_nothing_failed_and_pauses(tmp_path, error):
    env = Environment(tmp_path, ("Cache", "Colas", "Eventos"))
    env.queued_responses = [error] * 20
    rep = env.run_batch()
    assert (rep.failed, rep.blocked) == (0, 3) and rep.paused_reason
    assert "Transicion" not in rep.paused_reason
    assert [env.saved_state(i).status.value for i in (0, 1)] == ["researched"] * 2 and env.saved_state(2) is None
    env.queued_responses = []
    assert env.run_batch().completed == 3


@pytest.mark.parametrize("error", [B.BackendNetworkError("502"), B.BackendTimeout("research", "x"), ConnectionError("x")])
def test_research_down_marks_nothing_failed_and_pauses(tmp_path, error):
    env = Environment(tmp_path, ("Cache", "Colas", "Eventos"))

    async def service_down(*_a, **_k):
        raise error
    env.backend.research = service_down
    rep = env.run_batch()
    assert (rep.failed, rep.blocked) == (0, 3) and rep.paused_reason


def test_concept_that_always_times_out_does_not_stop_the_others(tmp_path):
    env = Environment(tmp_path, ("Cache", "Colas", "Eventos"))
    original = env.backend.research

    async def research(concept, *a, **k):
        if concept.title == "Cache":
            raise B.BackendTimeout("research", "x")
        return await original(concept, *a, **k)
    env.backend.research = research
    rep = env.run_batch()
    assert (rep.completed, rep.failed, rep.blocked) == (2, 0, 1) and rep.paused_reason


def test_request_rejected_by_the_model_is_a_failure_of_the_concept(env):
    env.queued_responses = [_http_error(413)]
    rep = env.run_batch()
    assert (rep.failed, rep.blocked, len(env.prompts)) == (1, 0, 1)


def test_note_renamed_during_the_run_does_not_stop_the_others(tmp_path):
    env = Environment(tmp_path, ("Cache", "Colas", "Eventos"))
    original = env.llm

    async def llm(prompt):
        for p in env.vault.rglob("02 - Colas.md"):
            p.rename(p.with_name("02 - Otra.md"))
        return await original(prompt)
    env.llm = llm
    rep = env.run_batch()
    assert [r.status for r in rep.results] == ["completed", "failed", "completed"]
    assert "Colas" in rep.results[1].error and len(env.prompts) == 2
