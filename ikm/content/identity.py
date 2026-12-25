# -*- coding: utf-8 -*-
"""C2 â€” Identidad estable (L1, capa 4).

Asigna uid desde un registro externo al vault; detecta renombres.
No modifica el vault ni escribe uid en las notas.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import new_uid

from .schemas import IdentifiedConcept, ParsedConcept


REGISTRY_VERSION = 1


class IdentityConflictError(AbortStage):
    """Conflicto de identidad (rename ambiguo o uid duplicado)."""
    pass


def _load_registry(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"version": REGISTRY_VERSION, "entries": []}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise AbortStage("invalid_registry", stage="C2",
                         detail={"motivo": str(exc)}) from exc
    if not isinstance(data, dict):
        raise AbortStage("invalid_registry", stage="C2",
                         detail={"motivo": "registry no es un mapa"})
    data.setdefault("version", REGISTRY_VERSION)
    data.setdefault("entries", [])
    return data


def _save_registry(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    import os as _os
    tmp = path.with_suffix(".tmp")
    tmp.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=True),
                   encoding="utf-8")
    _os.replace(tmp, path)


def detect_rename(old: Dict[str, Any], new: ParsedConcept) -> bool:
    """Misma ruta con igual hash o titulo -> mismo concepto (rename detectado)."""
    if old.get("ruta") and new.ruta and old["ruta"] == new.ruta:
        return True
    same_hash = old.get("content_hash") and old["content_hash"] == new.content_hash
    same_title = old.get("titulo") and old["titulo"] == new.titulo
    return bool(same_hash or same_title)


def assign_uids(parsed: List[ParsedConcept], registry_path: Path) -> List[IdentifiedConcept]:
    """Lee identity-registry; asigna uid a cada concepto; detecta renombres.

    Aborta si: conflicto de renombre sin resolver; uid duplicado.
    """
    registry = _load_registry(registry_path)
    original_entries = list(registry.get("entries", []))

    by_path: Dict[str, Dict[str, Any]] = {}
    for e in original_entries:
        if e.get("ruta"):
            by_path[e["ruta"]] = e

    used_uids: set[str] = {e.get("uid") for e in original_entries if e.get("uid")}

    result: List[IdentifiedConcept] = []
    entries = list(original_entries)
    # Una entrada cuya nota sigue en su lugar no es candidata a renombre: la
    # nota nueva es otra con el mismo titulo, no la misma movida.
    current_paths = {getattr(pc, "ruta", None) for pc in parsed}
    consumed: set[str] = {e["uid"] for e in original_entries if e.get("ruta") in current_paths}
    new_entries: List[Dict[str, Any]] = []

    for pc in parsed:
        path = getattr(pc, "ruta", None) or ""
        title = getattr(pc, "titulo", "") or ""
        content_hash = getattr(pc, "content_hash", "") or ""

        # 1. Misma ruta -> reusar uid
        if path and path in by_path:
            entry = by_path[path]
            uid = entry["uid"]
            # actualizar hash/titulo si cambiaron
            entry["content_hash"] = content_hash
            entry["titulo"] = title
            identified = IdentifiedConcept(uid=uid, parsed=pc, ruta=path)
            result.append(identified)
            continue

        # 2. Ruta nueva: buscar en entradas ORIGINALES por hash o titulo
        candidates = []
        seen_uids = set()
        for e in original_entries:
            if e.get("uid") in consumed:
                continue
            match_hash = bool(content_hash and e.get("content_hash") == content_hash)
            match_title = bool(title and e.get("titulo") == title)
            if match_hash or match_title:
                if e["uid"] not in seen_uids:
                    candidates.append(e)
                    seen_uids.add(e["uid"])

        if len(candidates) == 1:
            entry = candidates[0]
            uid = entry["uid"]
            # rename: actualizar ruta
            entry["ruta"] = path
            entry["content_hash"] = content_hash
            entry["titulo"] = title
            consumed.add(uid)
            by_path[path] = entry
            identified = IdentifiedConcept(uid=uid, parsed=pc, ruta=path)
            result.append(identified)
            continue
        elif len(candidates) > 1:
            raise IdentityConflictError(
                "rename_ambiguous", stage="C2",
                detail={
                    "ruta": path,
                    "titulo": title,
                    "candidatos": [c.get("uid") for c in candidates],
                },
            )

        # 3. Sin match -> nuevo uid
        uid = new_uid("concept")
        if uid in used_uids:
            raise IdentityConflictError(
                "uid_duplicado", stage="C2",
                detail={"uid": uid, "ruta": path},
            )
        used_uids.add(uid)
        new_entry = {
            "uid": uid,
            "ruta": path,
            "content_hash": content_hash,
            "titulo": title,
        }
        entries.append(new_entry)
        by_path[path] = new_entry
        # by_hash removed (no longer used)
        new_entries.append(new_entry)
        identified = IdentifiedConcept(uid=uid, parsed=pc, ruta=path)
        result.append(identified)

    # Verificar uids duplicados en el resultado
    result_uids = [ic.uid for ic in result]
    if len(result_uids) != len(set(result_uids)):
        raise IdentityConflictError(
            "uid_duplicado", stage="C2",
            detail={"uids": [u for u in result_uids if result_uids.count(u) > 1]},
        )

    # Guardar registry actualizado
    registry["entries"] = entries
    _save_registry(registry_path, registry)

    return result


def assign_uids_simple(parsed: List[ParsedConcept], registry_path: Path) -> List[IdentifiedConcept]:
    """Alias para compatibilidad con el stub original."""
    return assign_uids(parsed, registry_path)

