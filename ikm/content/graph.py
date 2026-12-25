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
from ikm.contracts.ids import uid_relacion
from ikm.contracts.release import Relation

# Mapeo de area (nombre de carpeta) a uid de area. Se asigna en tiempo de build.
AREA_NAME_TO_UID: Dict[str, str] = {}


def _normalizar_nombre(s: str) -> str:
    """Normaliza para matching case-insensitive, sin numero ni extension."""
    s = s.strip()
    # quitar numero inicial "01 - "
    s = re.sub(r"^\d+\s*-\s*", "", s)
    # quitar extension
    s = re.sub(r"\.[a-zA-Z0-9]+$", "", s)
    return s.lower().strip()


def _clave_carpeta(nombre: str) -> str:
    """'05 - Networking & Internet' -> 'networking internet'."""
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"^\d+\s*-\s*", "", nombre.strip()).lower()).strip()


class IndiceDestinos:
    """Resuelve el destino textual de un WikiLink a un uid.

    Hay titulos repetidos entre areas: manda la carpeta escrita en el link;
    sin carpeta, la nota de la misma carpeta que el origen.
    """

    def __init__(self, conceptos: List[Any]):
        self._por_nombre: Dict[str, Dict[str, str]] = {}  # nombre -> {carpeta: uid}
        for ic in sorted(conceptos, key=lambda c: getattr(c.parsed, "ruta", "") or ""):
            ruta = Path(getattr(ic.parsed, "ruta", "") or "")
            carpeta = _clave_carpeta(ruta.parent.name)
            for nombre in (getattr(ic.parsed, "titulo", "") or "", ruta.stem):
                if nombre:
                    self._por_nombre.setdefault(_normalizar_nombre(nombre), {}).setdefault(carpeta, ic.uid)

    def resolver(self, destino_textual: str, ruta_origen: str = "") -> Optional[str]:
        partes = re.split(r"[/\\]", re.split(r"[#|]", destino_textual, maxsplit=1)[0].strip())
        candidatos = self._por_nombre.get(_normalizar_nombre(partes[-1])) or {}
        if not candidatos:
            return None
        if len(partes) > 1 and _clave_carpeta(partes[-2]) in candidatos:
            return candidatos[_clave_carpeta(partes[-2])]
        propia = _clave_carpeta(Path(ruta_origen).parent.name) if ruta_origen else ""
        return candidatos.get(propia) or next(iter(candidatos.values()))


def resolver_links(parsed_list: List[Any], conceptos: List[Any],
                   registry: Dict[str, str]) -> Tuple[List[Relation], List[str]]:
    """Resuelve WikiLinks -> relaciones dirigidas.

    Args:
        parsed_list: lista de ParsedConcept (con wikilinks).
        conceptos: lista de IdentifiedConcept (con uid).
        registry: mapeo uid -> ruta (para area).

    Returns:
        (relaciones, links_rotos): lista de Relation y lista de destinos no resueltos.
    """
    indice = IndiceDestinos(conceptos)
    uid_to_area: Dict[str, str] = {}
    for ic in conceptos:
        fm = getattr(ic.parsed, "frontmatter", {}) or {}
        uid_to_area[ic.uid] = fm.get("area", "") if isinstance(fm, dict) else ""

    relaciones: List[Relation] = []
    pares_vistos: set[Tuple[str, str]] = set()
    links_rotos: List[str] = []

    for ic in conceptos:
        source_uid = ic.uid
        pc = ic.parsed
        wikilinks = getattr(pc, "wikilinks", []) or []
        for wl in wikilinks:
            destino = getattr(wl, "destino_textual", "") if hasattr(wl, "destino_textual") else (wl.get("destino_textual", "") if isinstance(wl, dict) else "")
            target_uid = indice.resolver(destino, getattr(pc, "ruta", "") or "")
            if target_uid is None:
                links_rotos.append(destino)
                continue
            if target_uid == source_uid:
                continue  # self-link, ignorar
            par = (source_uid, target_uid)
            if par in pares_vistos:
                continue
            pares_vistos.add(par)
            cross = uid_to_area.get(source_uid, "") != uid_to_area.get(target_uid, "")
            rel = Relation(
                uid=uid_relacion(source_uid, target_uid),
                source_uid=source_uid,
                target_uid=target_uid,
                type="untyped",
                type_basis="none",
                cross_area=cross,
            )
            relaciones.append(rel)

    return relaciones, links_rotos


def calcular_cross_area(rel: Relation, uid_to_area: Dict[str, str]) -> bool:
    """True si source y target pertenecen a areas distintas."""
    return uid_to_area.get(rel.source_uid, "") != uid_to_area.get(rel.target_uid, "")


# Excepciones
class GraphError(AbortStage):
    pass


class AmbiguousLinkError(GraphError):
    pass
