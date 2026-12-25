# -*- coding: utf-8 -*-
"""Schema validation (L0.4): validate_against_schema aborts if it does not validate."""
from __future__ import annotations

from typing import Any, Type

from pydantic import BaseModel, ValidationError

from .errors import AbortStage


def validate_against_schema(obj: Any, schema: Type[BaseModel], stage: str = "") -> BaseModel:
    """Validates and returns the typed model. If it does not validate, it ABORTS (schema_invalid)."""
    try:
        if isinstance(obj, schema):
            return obj
        return schema.model_validate(obj)
    except ValidationError as exc:
        errors = [
            {"loc": ".".join(str(x) for x in e.get("loc", ())), "msg": e.get("msg", "")}
            for e in exc.errors()
        ]
        raise AbortStage("schema_invalid", stage=stage, detail={"errores": errors}) from exc


def validate_or_none(obj: Any, schema: Type[BaseModel], stage: str = "") -> BaseModel:
    return validate_against_schema(obj, schema, stage=stage)
