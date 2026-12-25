# -*- coding: utf-8 -*-
"""Stable identifiers (L0.1).

A uid is assigned ONCE and never changes. The external registry (C2) maintains
it; this module only defines the format and the derived functions.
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
    """Prefix per type + 10 base32 chars (RFC4648, no padding)."""
    prefix = ENTITY_PREFIXES.get(relation_type)
    if prefix is None:
        raise ValueError(f"tipo de entidad desconocido: {relation_type!r}")
    raw = secrets.token_bytes(8)
    body = base64.b32encode(raw).decode("ascii").rstrip("=")[:10]
    return prefix + body


def is_valid_uid(uid: str) -> bool:
    return bool(_UID_RE.match(uid or ""))


def relation_uid(source_uid: str, target_uid: str) -> str:
    """Relation uid = hash(source|target). Directed: (A,B) != (B,A)."""
    key = f"{source_uid}|{target_uid}".encode("utf-8")
    return "r_" + hashlib.sha256(key).hexdigest()


def is_valid_relation_uid(uid: str) -> bool:
    return bool(_REL_RE.match(uid or ""))


def slugify(title: str) -> str:
    """Cosmetic slug for URLs (not an identity)."""
    t = unicodedata.normalize("NFKD", title or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t or "sin-slug"
