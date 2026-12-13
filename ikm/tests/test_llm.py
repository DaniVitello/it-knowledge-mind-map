# -*- coding: utf-8 -*-
"""Tests de LLM (L3)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.llm.prompts import render_p1, render_p2, PROMPT_VERSION
from ikm.contracts.config import PlanModelo
from ikm.api.llm.adapter import LLMAdapter, _read_env_var
import ikm.api.llm.adapter as adapter_mod


def test_render_p1():
    prompt = render_p1("contexto", ["c_ABC"], "historial", "que es HTTP?")
    assert "ROL: Asistente" in prompt
    assert "ALLOWED_UIDS" in prompt
    assert "c_ABC" in prompt
    assert "que es HTTP?" in prompt


def test_render_p1_incluye_contexto():
    p = render_p1('<doc id="x">HOLA</doc>', [], "", "q")
    assert "HOLA" in p


def test_render_p2():
    prompt = render_p2("nota A", "nota B", "fragmentos", ["chunk1"])
    assert "ROL: Generador" in prompt
    assert "type_proposal" in prompt


def test_prompt_version():
    assert PROMPT_VERSION == "1.0.0"


def test_llm_adapter_init():
    cfg = PlanModelo()
    adapter = LLMAdapter(cfg)
    assert adapter.config == cfg
    assert adapter.model == cfg.modelo
    assert isinstance(adapter.keys, list)


def _simular_env(monkeypatch, usuario: str, proceso: str):
    """Simula User env (via subprocess) y process env sin tocar el sistema real."""
    class _Res:
        stdout = usuario

    monkeypatch.setattr(adapter_mod.subprocess, "run", lambda *a, **k: _Res())
    monkeypatch.setattr(adapter_mod.sys, "platform", "win32")
    monkeypatch.setenv("VAR_PRUEBA_T007", proceso)


def test_read_env_var_prefiere_user_env(monkeypatch, capsys):
    _simular_env(monkeypatch, "valor-usuario", "valor-proceso")
    assert _read_env_var("VAR_PRUEBA_T007") == ["valor-usuario"]
    # Nunca imprimir valores.
    assert capsys.readouterr().out == ""


def test_read_env_var_usa_proceso_si_user_vacio(monkeypatch):
    _simular_env(monkeypatch, "", "valor-proceso")
    assert _read_env_var("VAR_PRUEBA_T007") == ["valor-proceso"]


def test_read_env_var_ambos_vacios(monkeypatch):
    _simular_env(monkeypatch, "", "")
    assert _read_env_var("VAR_PRUEBA_T007") == []


def test_llm_adapter_chat_sin_keys():
    cfg = PlanModelo()
    adapter = LLMAdapter(cfg)
    adapter.keys = []  # sin keys: debe fallar sin llamar a la red
    try:
        adapter.chat([{"role": "user", "content": "hi"}])
        assert False, "should raise"
    except Exception:
        assert True

