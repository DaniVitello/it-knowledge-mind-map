# -*- coding: utf-8 -*-
"""Identificadores estables (L0.1).

Un uid se asigna UNA sola vez y no cambia. El registro externo (C2) es quien
lo mantiene; este modulo solo define el formato y las funciones derivadas.
"""
from __future__ import annotations

import base64
import hashlib
import re
import secrets
import unicodedata

from . import ENTITY_PREFIXES

_UID_RE = re.compile(
    r"^(" + "|".join(re.escape(p) for p in ENTITY_PREFIXES.values()) + r")[0-9A-Z]{10}$"
)
_REL_RE = re.compile(r"^r_[0-9a-f]{64}$")


def new_uid(relation_type: str) -> str:
    """Prefijo por tipo + 10 chars base32 (RFC4648, sin relleno)."""
    prefix = ENTITY_PREFIXES.get(relation_type)
    if prefix is None:
        raise ValueError(f"tipo de entidad desconocido: {relation_type!r}")
    raw = secrets.token_bytes(8)
    body = base64.b32encode(raw).decode("ascii").rstrip("=")[:10]
    return prefix + body


def is_valid_uid(uid: str) -> bool:
    return bool(_UID_RE.match(uid or ""))


def relation_uid(source_uid: str, target_uid: str) -> str:
    """uid de relacion = hash(source|target). Dirigida: (A,B) != (B,A)."""
    key = f"{source_uid}|{target_uid}".encode("utf-8")
    return "r_" + hashlib.sha256(key).hexdigest()


def is_valid_relation_uid(uid: str) -> bool:
    return bool(_REL_RE.match(uid or ""))


def slugify(title: str) -> str:
    """Slug cosmetico para URLs (no identidad)."""
    t = unicodedata.normalize("NFKD", title or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t or "sin-slug"
