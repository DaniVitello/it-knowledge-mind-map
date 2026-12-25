# -*- coding: utf-8 -*-
"""Validacion contra esquema (L0.4): validar_contra_esquema aborta si no valida."""
from __future__ import annotations

from typing import Any, Type

from pydantic import BaseModel, ValidationError

from .errors import AbortStage


def validate_against_schema(obj: Any, schema: Type[BaseModel], stage: str = "") -> BaseModel:
    """Valida y devuelve el modelo tipado. Si no valida, ABORTA (schema_invalid)."""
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
