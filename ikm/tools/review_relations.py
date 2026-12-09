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

from ikm.content.relations import TIPOS_VALIDOS
from ikm.tools.explain_relations import (
    CURATED_PATH,
    cargar_borrador,
    cargar_release,
)


def texto_desde_borrador(borrador: Dict[str, Any]) -> str:
    why = str(borrador.get("why") or "").strip()
    how = str(borrador.get("how") or "").strip()
    return f"{why} {how}".strip()


def cargar_curado(path: Path = CURATED_PATH) -> Dict[str, Any]:
    path = Path(path)
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return dict(data.get("explanations") or {})


def guardar_curado(explicaciones: Dict[str, Any], path: Path = CURATED_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ordenadas = {uid: explicaciones[uid] for uid in sorted(explicaciones)}
    crudo = {"version": 1, "explanations": ordenadas}
    tmp = path.with_suffix(".tmp.yml")
    tmp.write_text(
        yaml.safe_dump(crudo, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    tmp.replace(path)
    return path


def entrada_curada(texto: str, tipo: Optional[str] = None) -> Dict[str, Any]:
    entrada: Dict[str, Any] = {
        "text": texto,
        "status": "reviewed",
    }
    if tipo:
        entrada["type"] = tipo
    entrada["reviewed_at"] = date.today().isoformat()
    return entrada


def _validar_tipo(tipo: Optional[str]) -> Optional[str]:
    if tipo and tipo not in TIPOS_VALIDOS:
        raise ValueError(f"tipo invalido: {tipo} (validos: {', '.join(sorted(TIPOS_VALIDOS))})")
    return tipo


def cmd_list() -> int:
    draft = cargar_borrador()
    curadas = cargar_curado()
    pendientes = [uid for uid in draft if uid not in curadas]
    print(f"borradores={len(draft)} pendientes={len(pendientes)} revisadas={len(curadas)}")
    for uid in sorted(pendientes):
        print(f"  pendiente  {uid}")
    for uid in sorted(curadas):
        print(f"  revisada   {uid}")
    return 0


def cmd_show(uid_rel: str) -> int:
    draft = cargar_borrador()
    borrador = draft.get(uid_rel)
    if borrador is None:
        print(f"error: sin borrador para {uid_rel}; corré explain_relations primero",
              file=sys.stderr)
        return 2
    curada = cargar_curado().get(uid_rel)

    quoted = ""
    titulo_a = titulo_b = ""
    try:
        relaciones, conceptos, _areas = cargar_release()
        for rel in relaciones:
            if rel["uid"] == uid_rel:
                quoted = str((rel.get("explanation") or {}).get("text") or "")
                titulo_a = (conceptos.get(rel["source_uid"]) or {}).get("title", rel["source_uid"])
                titulo_b = (conceptos.get(rel["target_uid"]) or {}).get("title", rel["target_uid"])
                break
    except FileNotFoundError:
        pass

    print(f"relacion: {titulo_a} -> {titulo_b} ({uid_rel})")
    print(f"quoted:   {quoted or '(sin explicacion citada)'}")
    print(f"why:      {borrador.get('why', '')}")
    print(f"how:      {borrador.get('how', '')}")
    print(f"shared:   {', '.join(borrador.get('shared') or [])}")
    print(f"tipo propuesto: {borrador.get('type_proposal')} (confianza {borrador.get('confidence')})")
    print(f"modelo: {borrador.get('model')} · prompt: {borrador.get('prompt_version')}")
    if curada:
        print(f"curada:   [{curada.get('status')}] {curada.get('text', '')}")
    else:
        print("curada:   (pendiente de revision)")
    return 0


def cmd_approve(uid_rel: str, tipo: Optional[str]) -> int:
    draft = cargar_borrador()
    borrador = draft.get(uid_rel)
    if borrador is None:
        print(f"error: sin borrador para {uid_rel}; corré explain_relations primero",
              file=sys.stderr)
        return 2
    texto = texto_desde_borrador(borrador)
    if not texto:
        print(f"error: el borrador {uid_rel} no tiene why/how cargados", file=sys.stderr)
        return 2
    curadas = cargar_curado()
    curadas[uid_rel] = entrada_curada(texto, tipo)
    guardar_curado(curadas)
    print(f"aprobada {uid_rel} -> {CURATED_PATH}")
    return 0


def cmd_edit(uid_rel: str, texto: str, tipo: Optional[str]) -> int:
    curadas = cargar_curado()
    curadas[uid_rel] = entrada_curada(texto, tipo)
    guardar_curado(curadas)
    print(f"editada {uid_rel} -> {CURATED_PATH}")
    return 0


def cmd_reject(uid_rel: str) -> int:
    curadas = cargar_curado()
    if uid_rel in curadas:
        del curadas[uid_rel]
        guardar_curado(curadas)
        print(f"rechazada {uid_rel} (quitada del archivo curado)")
    else:
        print(f"sin cambios: {uid_rel} no estaba en el archivo curado")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Revision humana de explicaciones de relaciones (§4.3)")
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("list", help="conteo de pendientes / revisadas")

    p_show = sub.add_parser("show", help="borrador + quoted + notas de una relacion")
    p_show.add_argument("uid", help="uid de la relacion (r_...)")

    p_approve = sub.add_parser("approve", help="promueve el borrador a reviewed")
    p_approve.add_argument("uid")
    p_approve.add_argument("--type", dest="tipo", default=None,
                           help="tipo solo si se aprueba explicitamente")

    p_edit = sub.add_parser("edit", help="guarda texto curado propio")
    p_edit.add_argument("uid")
    p_edit.add_argument("--text", required=True, help="texto curado de la explicacion")
    p_edit.add_argument("--type", dest="tipo", default=None)

    p_reject = sub.add_parser("reject", help="quita la entrada del archivo curado")
    p_reject.add_argument("uid")

    args = parser.parse_args(argv)
    try:
        if args.comando == "list":
            return cmd_list()
        if args.comando == "show":
            return cmd_show(args.uid)
        if args.comando == "approve":
            return cmd_approve(args.uid, _validar_tipo(args.tipo))
        if args.comando == "edit":
            return cmd_edit(args.uid, args.text, _validar_tipo(args.tipo))
        if args.comando == "reject":
            return cmd_reject(args.uid)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
