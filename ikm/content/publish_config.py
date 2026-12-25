# -*- coding: utf-8 -*-
"""Publication configuration (C0/C1).

`publish.config.yml` lives in the PRIVATE repository. It defines the include
list, the exclude list and which zones of the note are published. Every element
starts as `private`; publication is decided in C5/C7, not here.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field

from ikm.contracts.errors import AbortStage

# Zones that are NEVER published (design decision, not configurable).
ALWAYS_EXCLUDED_ZONES = ("navegacion", "pie", "mis_notas", "frontmatter", "titulo")

# Sections of the v1 contract and their real spelling variants.
CONTRACT_SECTIONS = {
    "objetivo": ("objetivo",),
    "ideas_clave": ("ideas clave", "esqueleto"),
    "como_funciona": ("como funciona", "como funciona (paso a paso)"),
    "detalles": ("detalles",),
    "ejemplo_minimo": ("ejemplo minimo", "ejemplo minimo practico"),
    "errores_comunes": ("errores comunes",),
    "estado_actual": ("estado actual",),
    "conexiones": ("conexiones",),
    "ruta_estudio": ("ruta de estudio",),
    "preguntas_repaso": ("preguntas de repaso",),
}

# Zones published by default (configurable).
DEFAULT_PUBLISHABLE_ZONES = ("bloque_ai", "relacionados", "que_abarca")


class PublishConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The vault lives next to the repo (gitignored); IKM_VAULT_ROOT changes it.
    vault_root: str = Field(default_factory=lambda: os.environ.get(
        "IKM_VAULT_ROOT", str(Path(__file__).resolve().parents[2] / "IT-Mind-Map")))
    journey_raw_roots: List[str] = Field(default_factory=list)
    include: List[str] = Field(default_factory=lambda: ["**/*.md"])
    exclude: List[str] = Field(default_factory=lambda: [
        "**/00 - *ndice*.md", "**/.obsidian/**", "**/.trash/**",
    ])
    publishable_zones: List[str] = Field(default_factory=lambda: list(DEFAULT_PUBLISHABLE_ZONES))
    secciones_contrato: List[str] = Field(default_factory=lambda: list(CONTRACT_SECTIONS.keys()))
    marcadores: List[str] = Field(default_factory=lambda: ["sin verificar", "verificar"])
    scan_patterns: List[str] = Field(default_factory=lambda: [
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"AKIA[0-9A-Z]{16}",
        r"sk-[A-Za-z0-9]{20,}",
        r"ghp_[A-Za-z0-9]{36}",
        r"AIza[0-9A-Za-z_\-]{35}",
    ])

    def is_zone_publishable(self, zone: str) -> bool:
        if zone in ALWAYS_EXCLUDED_ZONES:
            return False
        return zone in self.publishable_zones

    @classmethod
    def load(cls, path: Optional[str] = None) -> "PublishConfig":
        if not path:
            return cls()
        p = Path(path)
        if not p.exists():
            raise AbortStage("invalid_config", stage="C0", detail={"motivo": f"no existe: {path}"})
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise AbortStage("invalid_config", stage="C0", detail={"motivo": str(exc)}) from exc
        try:
            return cls.model_validate(data)
        except Exception as exc:
            from pydantic import ValidationError

            if isinstance(exc, ValidationError):
                raise AbortStage(
                    "invalid_config", stage="C0",
                    detail={"motivo": [e.get("loc") for e in exc.errors()]},
                ) from exc
            raise
