# -*- coding: utf-8 -*-
"""Revision humana de borradores de relaciones (Batch 2, §4.3).

Promueve borradores `derived` a `reviewed` en
`ikm/content/curated/relation-explanations.yml` (escritura atomica).
Nada llega al release como documentado/revisado sin pasar por aca.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ikm.content.relations import VALID_TYPES
from ikm.tools.explain_relations import (
    CURATED_PATH,
    load_draft,
    load_release,
)


def text_from_draft(drafts: Dict[str, Any]) -> str:
    why = str(drafts.get("why") or "").strip()
    how = str(drafts.get("how") or "").strip()
    return f"{why} {how}".strip()


def load_curated(path: Path = CURATED_PATH) -> Dict[str, Any]:
    path = Path(path)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return dict(data.get("explanations") or {})


def save_curated(explanations: Dict[str, Any], path: Path = CURATED_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = {uid: explanations[uid] for uid in sorted(explanations)}
    raw = {"version": 1, "explanations": ordered}
    tmp = path.with_suffix(".tmp.yml")
    tmp.write_text(
        yaml.safe_dump(raw, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    tmp.replace(path)
    return path


def curated_entry(text: str, relation_type: Optional[str] = None) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "text": text,
        "status": "reviewed",
    }
    if relation_type:
        entry["type"] = relation_type
    entry["reviewed_at"] = date.today().isoformat()
    return entry


def _validate_type(relation_type: Optional[str]) -> Optional[str]:
    if relation_type and relation_type not in VALID_TYPES:
        raise ValueError(f"tipo invalido: {relation_type} (validos: {', '.join(sorted(VALID_TYPES))})")
    return relation_type


def cmd_list() -> int:
    draft = load_draft()
    curated = load_curated()
    pending = [uid for uid in draft if uid not in curated]
    print(f"borradores={len(draft)} pendientes={len(pending)} revisadas={len(curated)}")
    for uid in sorted(pending):
        print(f"  pendiente  {uid}")
    for uid in sorted(curated):
        print(f"  revisada   {uid}")
    return 0


def cmd_show(relation_uid: str) -> int:
    draft = load_draft()
    drafts = draft.get(relation_uid)
    if drafts is None:
        print(f"error: sin borrador para {relation_uid}; corré explain_relations primero",
              file=sys.stderr)
        return 2
    curated_item = load_curated().get(relation_uid)

    quoted = ""
    title_a = title_b = ""
    try:
        relations, concepts, _areas = load_release()
        for rel in relations:
            if rel["uid"] == relation_uid:
                quoted = str((rel.get("explanation") or {}).get("text") or "")
                title_a = (concepts.get(rel["source_uid"]) or {}).get("title", rel["source_uid"])
                title_b = (concepts.get(rel["target_uid"]) or {}).get("title", rel["target_uid"])
                break
    except FileNotFoundError:
        pass

    print(f"relacion: {title_a} -> {title_b} ({relation_uid})")
    print(f"quoted:   {quoted or '(sin explicacion citada)'}")
    print(f"why:      {drafts.get('why', '')}")
    print(f"how:      {drafts.get('how', '')}")
    print(f"shared:   {', '.join(drafts.get('shared') or [])}")
    print(f"tipo propuesto: {drafts.get('type_proposal')} (confianza {drafts.get('confidence')})")
    print(f"modelo: {drafts.get('model')} · prompt: {drafts.get('prompt_version')}")
    if curated_item:
        print(f"curada:   [{curated_item.get('status')}] {curated_item.get('text', '')}")
    else:
        print("curada:   (pendiente de revision)")
    return 0


def cmd_approve(relation_uid: str, relation_type: Optional[str]) -> int:
    draft = load_draft()
    drafts = draft.get(relation_uid)
    if drafts is None:
        print(f"error: sin borrador para {relation_uid}; corré explain_relations primero",
              file=sys.stderr)
        return 2
    text = text_from_draft(drafts)
    if not text:
        print(f"error: el borrador {relation_uid} no tiene why/how cargados", file=sys.stderr)
        return 2
    curated = load_curated()
    curated[relation_uid] = curated_entry(text, relation_type)
    save_curated(curated)
    print(f"aprobada {relation_uid} -> {CURATED_PATH}")
    return 0


def cmd_edit(relation_uid: str, text: str, relation_type: Optional[str]) -> int:
    curated = load_curated()
    curated[relation_uid] = curated_entry(text, relation_type)
    save_curated(curated)
    print(f"editada {relation_uid} -> {CURATED_PATH}")
    return 0


def cmd_reject(relation_uid: str) -> int:
    curated = load_curated()
    if relation_uid in curated:
        del curated[relation_uid]
        save_curated(curated)
        print(f"rechazada {relation_uid} (quitada del archivo curado)")
    else:
        print(f"sin cambios: {relation_uid} no estaba en el archivo curado")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Revision humana de explicaciones de relaciones (§4.3)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="conteo de pendientes / revisadas")

    p_show = sub.add_parser("show", help="borrador + quoted + notas de una relacion")
    p_show.add_argument("uid", help="uid de la relacion (r_...)")

    p_approve = sub.add_parser("approve", help="promueve el borrador a reviewed")
    p_approve.add_argument("uid")
    p_approve.add_argument("--type", dest="relation_type", default=None,
                           help="tipo solo si se aprueba explicitamente")

    p_edit = sub.add_parser("edit", help="guarda texto curado propio")
    p_edit.add_argument("uid")
    p_edit.add_argument("--text", required=True, help="texto curado de la explicacion")
    p_edit.add_argument("--type", dest="relation_type", default=None)

    p_reject = sub.add_parser("reject", help="quita la entrada del archivo curado")
    p_reject.add_argument("uid")

    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return cmd_list()
        if args.command == "show":
            return cmd_show(args.uid)
        if args.command == "approve":
            return cmd_approve(args.uid, _validate_type(args.relation_type))
        if args.command == "edit":
            return cmd_edit(args.uid, args.text, _validate_type(args.relation_type))
        if args.command == "reject":
            return cmd_reject(args.uid)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
