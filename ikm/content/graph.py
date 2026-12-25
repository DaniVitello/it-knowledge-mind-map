# -*- coding: utf-8 -*-
"""C3 — Grafo: resolucion de links (L1, capa 5).

Resuelve WikiLinks con las reglas de Obsidian, crea relaciones dirigidas
y calcula cross_area. No tipifica ni explica.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import relation_uid
from ikm.contracts.release import Relation

# Mapeo de area (nombre de carpeta) a uid de area. Se asigna en tiempo de build.
AREA_NAME_TO_UID: Dict[str, str] = {}


def _normalize_name(s: str) -> str:
    """Normaliza para matching case-insensitive, sin numero ni extension."""
    s = s.strip()
    # quitar numero inicial "01 - "
    s = re.sub(r"^\d+\s*-\s*", "", s)
    # quitar extension
    s = re.sub(r"\.[a-zA-Z0-9]+$", "", s)
    return s.lower().strip()


def _folder_key(name: str) -> str:
    """'05 - Networking & Internet' -> 'networking internet'."""
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"^\d+\s*-\s*", "", name.strip()).lower()).strip()


class TargetIndex:
    """Resuelve el destino textual de un WikiLink a un uid.

    Hay titulos repetidos entre areas: manda la carpeta escrita en el link;
    sin carpeta, la nota de la misma carpeta que el origen.
    """

    def __init__(self, concepts: List[Any]):
        self._by_name: Dict[str, Dict[str, str]] = {}  # nombre -> {carpeta: uid}
        for ic in sorted(concepts, key=lambda c: getattr(c.parsed, "ruta", "") or ""):
            path = Path(getattr(ic.parsed, "ruta", "") or "")
            folder = _folder_key(path.parent.name)
            for name in (getattr(ic.parsed, "titulo", "") or "", path.stem):
                if name:
                    self._by_name.setdefault(_normalize_name(name), {}).setdefault(folder, ic.uid)

    def resolve(self, target_text: str, source_path: str = "") -> Optional[str]:
        parts = re.split(r"[/\\]", re.split(r"[#|]", target_text, maxsplit=1)[0].strip())
        candidates = self._by_name.get(_normalize_name(parts[-1])) or {}
        if not candidates:
            return None
        if len(parts) > 1 and _folder_key(parts[-2]) in candidates:
            return candidates[_folder_key(parts[-2])]
        own = _folder_key(Path(source_path).parent.name) if source_path else ""
        return candidates.get(own) or next(iter(candidates.values()))


def resolve_links(parsed_list: List[Any], concepts: List[Any],
                   registry: Dict[str, str]) -> Tuple[List[Relation], List[str]]:
    """Resuelve WikiLinks -> relaciones dirigidas.

    Args:
        parsed_list: lista de ParsedConcept (con wikilinks).
        conceptos: lista de IdentifiedConcept (con uid).
        registry: mapeo uid -> ruta (para area).

    Returns:
        (relaciones, links_rotos): lista de Relation y lista de destinos no resueltos.
    """
    index = TargetIndex(concepts)
    uid_to_area: Dict[str, str] = {}
    for ic in concepts:
        fm = getattr(ic.parsed, "frontmatter", {}) or {}
        uid_to_area[ic.uid] = fm.get("area", "") if isinstance(fm, dict) else ""

    relations: List[Relation] = []
    seen_pairs: set[Tuple[str, str]] = set()
    broken_links: List[str] = []

    for ic in concepts:
        source_uid = ic.uid
        pc = ic.parsed
        wikilinks = getattr(pc, "wikilinks", []) or []
        for wl in wikilinks:
            target = getattr(wl, "destino_textual", "") if hasattr(wl, "destino_textual") else (wl.get("destino_textual", "") if isinstance(wl, dict) else "")
            target_uid = index.resolve(target, getattr(pc, "ruta", "") or "")
            if target_uid is None:
                broken_links.append(target)
                continue
            if target_uid == source_uid:
                continue  # self-link, ignorar
            pair = (source_uid, target_uid)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            cross = uid_to_area.get(source_uid, "") != uid_to_area.get(target_uid, "")
            rel = Relation(
                uid=relation_uid(source_uid, target_uid),
                source_uid=source_uid,
                target_uid=target_uid,
                type="untyped",
                type_basis="none",
                cross_area=cross,
            )
            relations.append(rel)

    return relations, broken_links


def compute_cross_area(rel: Relation, uid_to_area: Dict[str, str]) -> bool:
    """True si source y target pertenecen a areas distintas."""
    return uid_to_area.get(rel.source_uid, "") != uid_to_area.get(rel.target_uid, "")


# Excepciones
class GraphError(AbortStage):
    pass


class AmbiguousLinkError(GraphError):
    pass
