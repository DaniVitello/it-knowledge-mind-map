# -*- coding: utf-8 -*-
"""Configuration of feature flags, limits and model plan (L0.4).

Values proposed by the design ([DR-xx] / [proposed]). Changing a value does NOT
change the structure of any layer: everything is parameterized here.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FeatureFlags(_Base):
    embeddings_habilitados: bool = False       # [DR-09] only if the eval justifies it
    grafo_3d_habilitado: bool = True           # [DR-14] subject to a measurable prototype
    streaming_por_bloques: bool = False        # [DR-10] full validated answer
    borradores_relaciones: bool = True         # C4 optional, always as derived
    persistencia_estados_servidor: bool = False  # [proposed 19.4] only if cross-device


class LimitsConfig(_Base):
    """Proposed initial values (design 17.2); tunable (L6)."""

    max_message_chars: int = 800
    max_output_tokens: int = 700            # INCLUDES reasoning tokens
    min_interval_seconds: int = 4
    user_concurrency: int = 1
    global_concurrency: int = 3
    user_requests_per_hour: int = 20
    user_tokens_per_day: int = 40000        # ~10 queries
    global_tokens_per_day_ratio: float = 0.8  # 80% of the provider's cap or of the spend
    # Base of the global ratio (provider tokens/day). ESTIMATE by default: adjust
    # to the actual plan; the effective global cap is ratio * this value.
    global_tokens_per_day: int = 100000
    # Provider tokens/minute. ESTIMATE by default: adjust to the actual plan
    # (the free tier varies by model). provider_tpm_margin is applied.
    provider_tokens_per_minute: int = 30000
    provider_tpm_margin: float = 0.20
    offtopic_per_day: int = 2
    new_account_factor: float = 0.5         # first 24 h
    ip_requests_per_hour: int = 120         # complementary, NEVER the only one
    retencion_mensajes_dias: int = 30       # [proposed 25]
    max_tokens_contexto_recuperacion: int = 2200


class PlanModelo(_Base):
    """[DR-08] free=demo | developer=public."""

    plan: Literal["free", "developer"] = "free"
    provider: str = "groq"
    modelo: str = "openai/gpt-oss-120b"
    tope_gasto_mensual_usd: float = 5.0     # [proposed 25]
    reasoning_effort: Literal["low", "medium", "high"] = "low"
    temperatura: float = 0.2
    timeout_segundos: int = 20
    reintentos: int = 1


class Config(_Base):
    feature_flags: FeatureFlags = Field(default_factory=FeatureFlags)
    limites: LimitsConfig = Field(default_factory=LimitsConfig)
    plan_modelo: PlanModelo = Field(default_factory=PlanModelo)
    schema_version: str = "2.0.0"

    def config_hash(self) -> str:
        """Canonical hash of the configuration (for the cache key)."""
        from .utils import sha256_text

        import json

        raw = json.dumps(
            json.loads(self.model_dump_json(exclude_none=True)),
            ensure_ascii=False, sort_keys=True,
        )
        return sha256_text(raw)
