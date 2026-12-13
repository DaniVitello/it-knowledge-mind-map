# -*- coding: utf-8 -*-
"""Adapter LLM: rota de key ante 401/403 ademas de 429 (lote C4b: una key
muerta en la lista bloqueaba las 359 llamadas siguientes en cadena)."""
import io
import json
import urllib.error

import ikm.api.llm.adapter as adapter_mod
from ikm.api.llm.adapter import LLMAdapter
from ikm.contracts.config import PlanModelo


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(codigo: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://example.invalid", code=codigo, msg="err",
        hdrs=None, fp=io.BytesIO(b'{"error":{"code":"invalid_api_key"}}'))


def test_rota_ante_401_hasta_key_valida(monkeypatch):
    monkeypatch.setattr(adapter_mod, "_load_groq_keys",
                        lambda: ["muerta-1", "muerta-2", "buena"])
    adapter = LLMAdapter(PlanModelo(modelo="openai/gpt-oss-120b"))
    llamadas = {"n": 0}

    def urlopen_fake(req, timeout=None, **kwargs):
        llamadas["n"] += 1
        if llamadas["n"] <= 2:
            raise _http_error(401)
        cuerpo = json.dumps({
            "choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }).encode("utf-8")
        return _FakeResponse(cuerpo)

    monkeypatch.setattr(adapter_mod.urllib.request, "urlopen", urlopen_fake)
    res = adapter.chat([{"role": "user", "content": "hola"}], json_mode=False)
    assert res["content"] == "ok"
    assert llamadas["n"] == 3
    assert adapter._idx == 2
