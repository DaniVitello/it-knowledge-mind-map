# -*- coding: utf-8 -*-
"""Groq adapter for the chat (L8). OpenAI-compatible through urllib (no SDK).

Reuses the keys of the synthesis stage: GROQ_API_KEYS (comma-separated) or
GROQ_API_KEY, with automatic rotation on 429. Model openai/gpt-oss-120b.
Portable to Hugging Face Spaces (the keys are set as Space secrets).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from ikm.contracts.config import PlanModelo
from ikm.contracts.errors import AbortStage


class LLMError(AbortStage):
    pass


class LLMTimeoutError(LLMError):
    pass


class LLMRateLimitError(LLMError):
    pass


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def _read_env_var(var: str) -> List[str]:
    """Fresh User env (Windows) + process env. The running process may hold old
    values; the User env is the source the user updates.
    """
    vals: List[str] = []
    if sys.platform == "win32":
        try:
            res = subprocess.run(
                ["powershell", "-Command",
                 f'[Environment]::GetEnvironmentVariable("{var}", "User")'],
                capture_output=True, text=True, timeout=10,
            )
            v = res.stdout.strip()
            if v:
                vals.append(v)
        except Exception:
            pass
    v = os.environ.get(var, "").strip()
    if v:
        vals.append(v)
    return vals


def _load_groq_keys() -> List[str]:
    """Keys from GROQ_API_KEY, GROQ_API_KEY_2 and GROQ_API_KEYS, deduplicated.
    Reads the fresh User env to pick up new keys even if the process has old ones.
    """
    keys: List[str] = []
    for var in ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEYS"):
        for raw in _read_env_var(var):
            for k in raw.split(","):
                k = k.strip()
                if k and k not in keys:
                    keys.append(k)
    return keys


class LLMAdapter:
    """Groq adapter with key rotation and JSON mode."""

    def __init__(self, config: PlanModelo):
        self.config = config
        self.keys = _load_groq_keys()
        self._idx = 0
        self.model = config.modelo or "openai/gpt-oss-120b"
        self.base_url = os.environ.get("OPENAI_BASE_URL", GROQ_URL)
        if "groq" in (config.provider or "").lower() and "openai.com" in self.base_url:
            self.base_url = GROQ_URL

    @property
    def is_available(self) -> bool:
        return bool(self.keys)

    def _key(self) -> str:
        if not self.keys:
            return ""
        return self.keys[self._idx % len(self.keys)]

    def _rotate(self) -> bool:
        if len(self.keys) <= 1:
            return False
        self._idx = (self._idx + 1) % len(self.keys)
        return True

    def chat(self, messages: List[Dict[str, str]], json_mode: bool = False,
             **kwargs: Any) -> Dict[str, Any]:
        if not self.keys:
            raise LLMError("no_keys", stage="llm", detail={"motivo": "GROQ_API_KEY(S) no configuradas"})

        # gpt-oss is a reasoning model: it needs output headroom.
        max_tokens = 1500  # gpt-oss: headroom for reasoning + answer
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.config.temperatura,
            "max_tokens": max_tokens,
        }
        if "gpt-oss" in self.model:
            payload["reasoning_effort"] = self.config.reasoning_effort or "low"
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = json.dumps(payload).encode("utf-8")

        last_exc: Optional[Exception] = None
        for _ in range(len(self.keys) + 1):
            req = urllib.request.Request(
                self.base_url, data=data,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Authorization": f"Bearer {self._key()}",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.config.timeout_segundos + 40) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                content = body["choices"][0]["message"]["content"] if body.get("choices") else ""
                usage = body.get("usage", {}) or {}
                return {
                    "content": content,
                    "usage": {
                        "prompt_tokens": usage.get("prompt_tokens", 0),
                        "completion_tokens": usage.get("completion_tokens", 0),
                        "total_tokens": usage.get("total_tokens", 0),
                    },
                }
            except urllib.error.HTTPError as exc:
                last_exc = exc
                if exc.code == 429:
                    if self._rotate():
                        continue
                    time.sleep(2)
                    continue
                detail = exc.read().decode("utf-8", "replace")[:300] if hasattr(exc, "read") else str(exc)
                raise LLMError("provider_error", stage="llm", detail={"status": exc.code, "motivo": detail}) from exc
            except urllib.error.URLError as exc:
                last_exc = exc
                if "timeout" in str(exc).lower():
                    raise LLMTimeoutError("timeout", stage="llm", detail={"motivo": str(exc)}) from exc
                raise LLMError("network_error", stage="llm", detail={"motivo": str(exc)}) from exc
            except Exception as exc:
                last_exc = exc
                raise LLMError("provider_error", stage="llm", detail={"motivo": str(exc)}) from exc

        raise LLMRateLimitError("rate_limit", stage="llm", detail={"motivo": str(last_exc)})

    def chat_json(self, messages: List[Dict[str, str]], **kwargs: Any) -> Dict[str, Any]:
        result = self.chat(messages, json_mode=True, **kwargs)
        content = result.get("content", "") or ""
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                except json.JSONDecodeError:
                    raise LLMError("invalid_json", stage="llm", detail={"content": content[:200]})
            else:
                raise LLMError("invalid_json", stage="llm", detail={"content": content[:200]})
        if isinstance(parsed, dict):
            parsed.setdefault("usage", result.get("usage", {}))
        return parsed