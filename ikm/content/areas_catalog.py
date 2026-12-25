# -*- coding: utf-8 -*-
"""Area catalog: maps a vault directory -> release area.

The area uid is the catalog slug (stable and readable). The order comes from
the numeric prefix of the vault directory. `color_token` is the key the
frontend uses for its palette (DR-L10-01).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# (normalized directory name, slug/uid, canonical name) in order 01-10.
_AREAS: List[tuple] = [
    ("software engineering", "software-engineering", "Software Engineering"),
    ("frontend", "frontend", "Frontend"),
    ("backend", "backend", "Backend"),
    ("database & data analytics", "database", "Database & Data Analytics"),
    ("networking & internet", "networking", "Networking & Internet"),
    ("operating systems & linux", "os-linux", "Operating Systems & Linux"),
    ("ai engineering", "ai-engineering", "AI Engineering"),
    ("ux & ui", "ux-ui", "UX & UI"),
    ("product management", "product-management", "Product Management"),
    ("project management", "project-management", "Project Management"),
]


def _normalize_directory(name: str) -> str:
    """Removes the numeric prefix ('05 - ') and lowercases."""
    return re.sub(r"^\d+\s*-\s*", "", name or "").strip().lower()


def area_catalog(vault_root: Any = None) -> List[Dict[str, Any]]:
    """Deterministic catalog of the 10 areas, in vault order.

    `vault_root` is accepted to keep the signature compatible; the catalog is
    fixed because the vault has one directory per area (L1 survey).
    """
    catalog: List[Dict[str, Any]] = []
    for order, (directory, slug, name) in enumerate(_AREAS, start=1):
        catalog.append({
            "uid": slug,
            "name": name,
            "order": order,
            "color_token": slug,
            "directorio": directory,
        })
    return catalog


def area_uid_from_path(path: str, catalog: List[Dict[str, Any]]) -> Optional[str]:
    """Returns the area uid of a note from its directory in the vault."""
    for part in (path or "").replace("\\", "/").split("/"):
        normalized = _normalize_directory(part)
        for area in catalog:
            if normalized == area["directorio"]:
                return area["uid"]
    return None