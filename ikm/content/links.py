# -*- coding: utf-8 -*-
"""C6 â€” Vinculos KB <-> Journey (L1, capa 8).

Genera journey/links.json desde el campo concepts de cada registro.
No infiere vinculos.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ikm.contracts.errors import AbortStage



class LinksError(AbortStage):
    pass


def generate_links(records: List[Any], concept_uids: set) -> Dict[str, List[str]]:
    """Mapea concept_uid -> list[record_uid]. Valida que cada uid exista.

    Aborta si: vinculo a un uid inexistente.
    """
    links: Dict[str, List[str]] = {}
    for record in records:
        uid = getattr(record, "uid", None) or (record.get("uid") if isinstance(record, dict) else None)
        concepts = getattr(record, "concept_uids", None) or (record.get("concept_uids", []) if isinstance(record, dict) else [])
        if not uid:
            continue
        for cuid in concepts:
            if cuid not in concept_uids:
                raise LinksError("invalid_concept_uid", stage="C6",
                                 detail={"record": uid, "uid_inexistente": cuid})
            links.setdefault(cuid, [])
            if uid not in links[cuid]:
                links[cuid].append(uid)
    return links


def save_links(links: Dict[str, List[str]], workdir: Path) -> Path:
    """Guarda journey/links.json de forma atomica."""
    journey_dir = workdir / "journey"
    journey_dir.mkdir(parents=True, exist_ok=True)
    dest = journey_dir / "links.json"
    import os, tempfile
    text = json.dumps(links, ensure_ascii=False, sort_keys=True, indent=2)
    fd, tmp = tempfile.mkstemp(dir=str(journey_dir), prefix="links.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, dest)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return dest
