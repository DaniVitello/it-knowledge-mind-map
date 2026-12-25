# -*- coding: utf-8 -*-
"""Error taxonomy (L0.4).

Each class is a defined outcome: aborts, reports, limits, degrades or fails
closed. No layer improvises a behavior when something fails.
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
    """Base of every error in the system."""

    taxon = "IkmError"

    def __init__(self, message: str, detail: Optional[dict] = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail or {}


class AbortStage(IkmError):
    """Failed content stage. Stops the stage; keeps previous outputs."""

    taxon = "AbortStage"

    def __init__(self, cause: str, stage: str = "", detail: Optional[dict] = None) -> None:
        super().__init__(f"abort[{cause}] en etapa {stage}", detail)
        self.cause = cause
        self.etapa = stage


class Warning(IkmError):
    """Recorded signal; does NOT stop the stage."""

    taxon = "Warning"

    def __init__(self, signal: str, detail: Optional[dict] = None) -> None:
        super().__init__(f"warn[{signal}]", detail)
        self.signal = signal


class RateLimited(IkmError):
    """Rejected by a limit. Maps to 429 with reason + retry_after."""

    taxon = "RateLimited"

    def __init__(self, reason: RateLimitReason, retry_after: Optional[float] = None,
                 detail: Optional[dict] = None) -> None:
        super().__init__(f"rate_limited[{reason.value}]", detail)
        self.reason = reason
        self.retry_after = retry_after


class DegradeResponse(IkmError):
    """Retrieval without a model: reduces functionality, not reliability."""

    taxon = "DegradeResponse"

    def __init__(self, reason: str, detail: Optional[dict] = None) -> None:
        super().__init__(f"degrade[{reason}]", detail)
        self.reason = reason


class FailClosed(IkmError):
    """An essential service is down -> 503; the static site keeps working."""

    taxon = "FailClosed"

    def __init__(self, service: str, detail: Optional[dict] = None) -> None:
        super().__init__(f"fail_closed[{service}]", detail)
        self.service = service
