# -*- coding: utf-8 -*-
"""Taxonomia de errores (L0.4).

Cada clase es un resultado definido: aborta, reporta, limita, degrada o falla
cerrado. Ninguna capa improvisa un comportamiento ante el fallo.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional


class ErrorTaxonomy:
    AbortStage = "AbortStage"
    Warning = "Warning"
    RateLimited = "RateLimited"
    DegradeResponse = "DegradeResponse"
    FailClosed = "FailClosed"


class RateLimitReason(str, Enum):
    interval = "interval"
    concurrency = "concurrency"
    rate = "rate"
    user_budget = "user_budget"
    global_budget = "global_budget"
    offtopic = "offtopic"


class IkmError(Exception):
    """Base de todos los errores del sistema."""

    taxon = "IkmError"

    def __init__(self, message: str, detail: Optional[dict] = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail or {}


class AbortStage(IkmError):
    """Etapa de contenido fallida. Detiene la etapa; conserva salidas previas."""

    taxon = "AbortStage"

    def __init__(self, cause: str, stage: str = "", detail: Optional[dict] = None) -> None:
        super().__init__(f"abort[{cause}] en etapa {stage}", detail)
        self.cause = cause
        self.etapa = stage


class Warning(IkmError):
    """Senal registrada; NO detiene la etapa."""

    taxon = "Warning"

    def __init__(self, signal: str, detail: Optional[dict] = None) -> None:
        super().__init__(f"warn[{signal}]", detail)
        self.signal = signal


class RateLimited(IkmError):
    """Rechazo por limite. Mapea a 429 con reason + retry_after."""

    taxon = "RateLimited"

    def __init__(self, reason: RateLimitReason, retry_after: Optional[float] = None,
                 detail: Optional[dict] = None) -> None:
        super().__init__(f"rate_limited[{reason.value}]", detail)
        self.reason = reason
        self.retry_after = retry_after


class DegradeResponse(IkmError):
    """Recuperacion sin modelo: reduce funcionalidad, no confiabilidad."""

    taxon = "DegradeResponse"

    def __init__(self, reason: str, detail: Optional[dict] = None) -> None:
        super().__init__(f"degrade[{reason}]", detail)
        self.reason = reason


class FailClosed(IkmError):
    """Servicio indispensable caido -> 503; el sitio estatico sigue."""

    taxon = "FailClosed"

    def __init__(self, service: str, detail: Optional[dict] = None) -> None:
        super().__init__(f"fail_closed[{service}]", detail)
        self.service = service
