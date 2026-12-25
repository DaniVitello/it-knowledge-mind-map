"""Cliente de Groq para la sintesis, con rotacion entre varias claves.

Las claves salen de config.yaml (groq.api_keys o llm_groq.api_keys) y, si no,
de GROQ_API_KEYS / GROQ_API_KEY. Se leen recien al primer uso.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import urllib.error
import urllib.request

GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
ESPERA_CUOTA_S = 65

_keys: list[str] | None = None
_current = 0


class LLMUnavailableError(RuntimeError):
    """El modelo no va a responder por ahora (sin claves, claves invalidas o
    cuota agotada). No es un problema del concepto: conviene pausar el lote."""


def _split(raw: object) -> list[str]:
    items = raw if isinstance(raw, list) else str(raw or "").split(",")
    return [str(k).strip() for k in items if str(k).strip()]


def _from_config(path: str) -> list[str]:
    try:
        import yaml
        with open(path, encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh) or {}
    except (OSError, ValueError, yaml.YAMLError):
        return []
    for section in (cfg.get("groq"), cfg.get("llm_groq"), (cfg.get("backend") or {}).get("groq")):
        if isinstance(section, dict) and _split(section.get("api_keys")):
            return _split(section["api_keys"])
    return []


def _from_env(name: str) -> list[str]:
    raw = os.environ.get(name, "")
    if not raw.strip() and os.name == "nt":
        # La variable puede estar definida para el usuario y no en esta consola.
        try:
            raw = subprocess.run(
                ["powershell", "-NoProfile", "-Command", f'[Environment]::GetEnvironmentVariable("{name}", "User")'],
                capture_output=True, text=True, timeout=10,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            raw = ""
    return _split(raw)


def load_keys(config_path: str = "config.yaml", reload: bool = False) -> list[str]:
    global _keys
    if _keys is None or reload:
        _keys = _from_config(config_path) or _from_env("GROQ_API_KEYS") or _from_env("GROQ_API_KEY")
    return _keys


def _request(prompt: str, key: str) -> str:
    payload = json.dumps({
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": "You are an expert technical writer. Generate well-structured markdown "
                                          "documentation following the requested format exactly."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 4096,
    }).encode("utf-8")
    req = urllib.request.Request(GROQ_URL, data=payload, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Authorization": f"Bearer {key}",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/120.0.0.0 Safari/537.36",
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"]


async def groq_llm(prompt: str) -> str:
    """Prueba cada clave; si todas estan sin cuota espera una vez y repite."""
    global _current
    keys = load_keys()
    if not keys:
        raise LLMUnavailableError("no hay claves de Groq (config.yaml groq.api_keys o GROQ_API_KEYS)")
    motivo = ""
    for vuelta in range(2):
        sin_cuota = False
        for _ in keys:
            try:
                return await asyncio.to_thread(_request, prompt, keys[_current % len(keys)])
            except urllib.error.HTTPError as exc:
                if exc.code not in (401, 403, 429):
                    raise
                motivo = "cuota de Groq agotada" if exc.code == 429 else f"Groq rechazo la clave (HTTP {exc.code})"
                sin_cuota = sin_cuota or exc.code == 429
                _current = (_current + 1) % len(keys)
        if not sin_cuota or vuelta:
            break
        await asyncio.sleep(ESPERA_CUOTA_S)
    raise LLMUnavailableError(motivo)
