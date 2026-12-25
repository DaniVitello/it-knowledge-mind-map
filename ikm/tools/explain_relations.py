# -*- coding: utf-8 -*-
"""Borradores de explicaciones de relaciones con modelo (Batch 2, §4.2).

Herramienta de AUTORIA: el modelo corre aca, nunca dentro del release build.
Escribe `ikm/workdir/relation-explanations/draft.json` con estado implicito
'derived' al promover (ver review_relations.py); nada de aca se muestra como
documentado sin revision humana.

Cache: si el `input_hash` (entradas del prompt + version + modelo) no cambio,
no se vuelve a llamar al modelo.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ikm.content.relations import VALID_TYPES

PROMPT_VERSION = "relation-explain-v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"

IKM_ROOT = Path(__file__).resolve().parent.parent
WORKDIR = IKM_ROOT / "workdir"
DRAFT_PATH = WORKDIR / "relation-explanations" / "draft.json"
CURATED_PATH = IKM_ROOT / "content" / "curated" / "relation-explanations.yml"

# Orden fijo de secciones del contrato ConceptSections (determinista).
SECTION_ORDER = [
    "objetivo", "ideas_clave", "como_funciona", "detalles", "ejemplo_minimo",
    "errores_comunes", "estado_actual", "conexiones", "ruta_estudio",
    "preguntas_repaso",
]
MAX_NOTE_CHARS = 3000


def sections_text(concept: Dict[str, Any]) -> str:
    sections = (concept or {}).get("sections") or {}
    parts = []
    for name in SECTION_ORDER:
        value = sections.get(name)
        if value and str(value).strip():
            parts.append(f"## {name}\n{str(value).strip()}")
    # Secciones fuera del orden conocido: al final, ordenadas, por determinismo.
    for name in sorted(k for k in sections if k not in SECTION_ORDER):
        value = sections[name]
        if value and str(value).strip():
            parts.append(f"## {name}\n{str(value).strip()}")
    return "\n\n".join(parts)[:MAX_NOTE_CHARS]


def _quoted_text(rel: Dict[str, Any]) -> str:
    explanation = rel.get("explanation") or {}
    return str(explanation.get("text") or "")


def build_entries(rel: Dict[str, Any], concepts: Dict[str, Any],
                       areas: Dict[str, str], model: str) -> Dict[str, Any]:
    a = concepts.get(rel["source_uid"]) or {}
    b = concepts.get(rel["target_uid"]) or {}
    return {
        "prompt_version": PROMPT_VERSION,
        "modelo": model,
        "source_uid": rel["source_uid"],
        "target_uid": rel["target_uid"],
        "titulo_a": a.get("title") or rel["source_uid"],
        "titulo_b": b.get("title") or rel["target_uid"],
        "area_a": areas.get(a.get("area_uid") or "", "") or (a.get("area_uid") or ""),
        "area_b": areas.get(b.get("area_uid") or "", "") or (b.get("area_uid") or ""),
        "quoted": _quoted_text(rel),
        "secciones_a": sections_text(a),
        "secciones_b": sections_text(b),
    }


def input_hash(entries: Dict[str, Any]) -> str:
    raw = json.dumps(entries, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_messages(entries: Dict[str, Any]) -> List[Dict[str, str]]:
    system_prompt = (
        "Explicas por que dos conceptos de un mapa de conocimiento IT se relacionan. "
        "Respondes SOLO JSON valido, sin texto fuera del JSON."
    )
    user_prompt = (
        "Concepto A: {titulo_a} (area: {area_a})\n{secciones_a}\n\n"
        "Concepto B: {titulo_b} (area: {area_b})\n{secciones_b}\n\n"
        "Oracion citada del vault que vincula ambos: {quoted}\n\n"
        "Devolvé un JSON con esta forma exacta:\n"
        "{{\n"
        '  "why": "una oracion: fundamento o razon compartida por la que conectan",\n'
        '  "how": "una oracion: como interactuan o se relacionan en la practica",\n'
        '  "shared": ["termino comun 1", "termino comun 2"],\n'
        '  "type_proposal": "depends_on | uses | implements | communicates_with | '
        'complements | prerequisite | specializes | applied_in | untyped",\n'
        '  "confidence": 0.0\n'
        "}}"
    ).format(**entries)
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _normalize_output(raw_output: Dict[str, Any], model: str, current_hash: str) -> Dict[str, Any]:
    relation_type = str(raw_output.get("type_proposal") or "untyped")
    if relation_type not in VALID_TYPES:
        relation_type = "untyped"
    try:
        confidence = float(raw_output.get("confidence") or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = min(1.0, max(0.0, confidence))
    shared = raw_output.get("shared") or []
    return {
        "why": str(raw_output.get("why") or "").strip(),
        "how": str(raw_output.get("how") or "").strip(),
        "shared": [str(t).strip() for t in shared if str(t).strip()],
        "type_proposal": relation_type,
        "confidence": confidence,
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "input_hash": current_hash,
    }


def generate_drafts(
    relations: List[Dict[str, Any]],
    concepts: Dict[str, Any],
    areas: Dict[str, str],
    adapter: Any,
    previous_draft: Optional[Dict[str, Any]] = None,
    *,
    limit: Optional[int] = None,
    uids: Optional[List[str]] = None,
    only_missing: bool = False,
    dry_run: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """Genera/actualiza borradores. `adapter` necesita `chat_json(messages)`."""
    draft: Dict[str, Any] = dict(previous_draft or {})
    stats = {"total": 0, "calls": 0, "cache_hits": 0, "skipped": 0, "dry_run": 0}
    model = getattr(adapter, "model", None) or DEFAULT_MODEL

    amount = 0
    for rel in relations:
        if uids is not None and rel["uid"] not in uids:
            continue
        stats["total"] += 1
        if only_missing and rel["uid"] in draft:
            stats["skipped"] += 1
            continue
        if limit is not None and amount >= limit:
            stats["skipped"] += 1
            continue
        entries = build_entries(rel, concepts, areas, model)
        current_hash = input_hash(entries)
        previous = draft.get(rel["uid"]) or {}
        if previous.get("input_hash") == current_hash:
            stats["cache_hits"] += 1
            continue
        amount += 1
        if dry_run:
            stats["dry_run"] += 1
            continue
        output = adapter.chat_json(build_messages(entries))
        stats["calls"] += 1
        draft[rel["uid"]] = _normalize_output(output or {}, model, current_hash)
    return draft, stats


def load_draft(path: Path = DRAFT_PATH) -> Dict[str, Any]:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8")) or {}


def save_draft(draft: Dict[str, Any], path: Path = DRAFT_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(draft, ensure_ascii=False, indent=2, sort_keys=True),
                   encoding="utf-8")
    tmp.replace(path)
    return path


def latest_release(workdir: Path = WORKDIR) -> Path:
    dirs = [p for p in (Path(workdir) / "releases").glob("*") if p.is_dir()]
    if not dirs:
        raise FileNotFoundError(f"sin releases en {Path(workdir) / 'releases'}: "
                                "corré primero el release build")
    return max(dirs, key=lambda p: p.stat().st_mtime)


def load_release(workdir: Path = WORKDIR, release_dir: Optional[Path] = None
                   ) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, str]]:
    """Lee relaciones + fichas (con secciones) + nombres de area del ultimo release."""
    base = Path(release_dir) if release_dir else latest_release(workdir)
    relations = json.loads((base / "relations.json").read_text(encoding="utf-8"))
    areas_json = json.loads((base / "areas.json").read_text(encoding="utf-8"))
    areas = {a["uid"]: a["name"] for a in areas_json}
    needs_draft = set()
    for rel in relations:
        needs_draft.add(rel["source_uid"])
        needs_draft.add(rel["target_uid"])
    concepts: Dict[str, Any] = {}
    for uid in needs_draft:
        page_path = base / "concepts" / f"{uid}.json"
        if page_path.exists():
            concepts[uid] = json.loads(page_path.read_text(encoding="utf-8"))
    return relations, concepts, areas


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Borradores IA de explicaciones de relaciones (autoria, §4.2)")
    parser.add_argument("--limit", type=int, default=None, help="maximo de relaciones a procesar")
    parser.add_argument("--uid", action="append", default=None,
                        help="solo esta relacion (repetible)")
    parser.add_argument("--only-missing", action="store_true",
                        help="saltar relaciones que ya tienen borrador")
    parser.add_argument("--dry-run", action="store_true",
                        help="mostrar que haria, sin llamar al modelo ni escribir")
    parser.add_argument("--model", default=None, help="id de modelo (default: config)")
    parser.add_argument("--release-dir", default=None, help="release a leer (default: el ultimo)")
    args = parser.parse_args(argv)

    try:
        relations, concepts, areas = load_release(
            WORKDIR, Path(args.release_dir) if args.release_dir else None)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.uid:
        known = {r["uid"] for r in relations}
        missing = [u for u in args.uid if u not in known]
        if missing:
            print(f"error: uid(s) inexistentes en el release: {', '.join(missing)}",
                  file=sys.stderr)
            return 2

    previous = load_draft()
    adapter = None
    if not args.dry_run:
        from ikm.api.llm.adapter import LLMAdapter
        from ikm.contracts.config import PlanModelo

        adapter = LLMAdapter(PlanModelo(modelo=args.model) if args.model else PlanModelo())
        if not adapter.is_available:
            print("error: sin GROQ_API_KEY(S) configuradas; nada que generar", file=sys.stderr)
            return 2

    draft, stats = generate_drafts(
        relations, concepts, areas, adapter, previous,
        limit=args.limit, uids=args.uid,
        only_missing=args.only_missing, dry_run=args.dry_run,
    )

    if not args.dry_run:
        save_draft(draft)

    print(f"total={stats['total']} calls={stats['calls']} cache_hits={stats['cache_hits']} "
          f"skipped={stats['skipped']} dry_run={stats['dry_run']} -> {DRAFT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
