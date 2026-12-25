# -*- coding: utf-8 -*-
"""Expansion to the Journey (L3, layer 16)."""
from __future__ import annotations

from typing import Any, Dict, List


def expand_to_journey(entities: List[str], links: dict,
                        records: List[Any]) -> List[Dict[str, Any]]:
    """Up to 2 chunks of records linked through journey/links.json.

    Returns a list of dicts with claim and record_uid.
    """
    result: List[Dict[str, Any]] = []
    records_by_uid: dict[str, Any] = {}
    for r in records:
        uid = getattr(r, "uid", None) or (r.get("uid") if isinstance(r, dict) else None)
        if uid:
            records_by_uid[uid] = r

    for uid in entities:
        record_uids = links.get(uid, [])
        for ruid in record_uids[:2]:
            record = records_by_uid.get(ruid)
            if not record:
                continue
            # Extract the relevant fields
            title = getattr(record, "title", None) or (record.get("title") if isinstance(record, dict) else "")
            description = getattr(record, "description", None) or (record.get("description") if isinstance(record, dict) else "")
            decisions = getattr(record, "decisions", None) or (record.get("decisions", []) if isinstance(record, dict) else [])
            kind = getattr(record, "kind", None) or (record.get("kind") if isinstance(record, dict) else [])
            chunk_text = f"Registro: {title}\n"
            if description:
                chunk_text += f"Descripcion: {description}\n"
            if decisions:
                chunk_text += f"Decisiones: {', '.join(decisions)}\n"
            if kind:
                chunk_text += f"Tipo: {kind}\n"
            result.append({
                "type": "journey",
                "record_uid": ruid,
                "text": chunk_text.strip(),
                "kind": kind,
            })
            if len(result) >= 2:
                break
        if len(result) >= 2:
            break

    return result
