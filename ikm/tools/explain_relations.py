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

from ikm.content.relations import TIPOS_VALIDOS

PROMPT_VERSION = "relation-explain-v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"

IKM_ROOT = Path(__file__).resolve().parent.parent
WORKDIR = IKM_ROOT / "workdir"
DRAFT_PATH = WORKDIR / "relation-explanations" / "draft.json"
CURATED_PATH = IKM_ROOT / "content" / "curated" / "relation-explanations.yml"

# Orden fijo de secciones del contrato ConceptSections (determinista).
ORDEN_SECCIONES = [
    "objetivo", "ideas_clave", "como_funciona", "detalles", "ejemplo_minimo",
    "errores_comunes", "estado_actual", "conexiones", "ruta_estudio",
    "preguntas_repaso",
]
MAX_CHARS_NOTA = 3000


def secciones_texto(concepto: Dict[str, Any]) -> str:
    secciones = (concepto or {}).get("sections") or {}
    partes = []
    for nombre in ORDEN_SECCIONES:
        valor = secciones.get(nombre)
        if valor and str(valor).strip():
            partes.append(f"## {nombre}\n{str(valor).strip()}")
    # Secciones fuera del orden conocido: al final, ordenadas, por determinismo.
    for nombre in sorted(k for k in secciones if k not in ORDEN_SECCIONES):
        valor = secciones[nombre]
        if valor and str(valor).strip():
            partes.append(f"## {nombre}\n{str(valor).strip()}")
    return "\n\n".join(partes)[:MAX_CHARS_NOTA]


def _texto_quoted(rel: Dict[str, Any]) -> str:
    expl = rel.get("explanation") or {}
    return str(expl.get("text") or "")


def construir_entradas(rel: Dict[str, Any], conceptos: Dict[str, Any],
                       areas: Dict[str, str], modelo: str) -> Dict[str, Any]:
    a = conceptos.get(rel["source_uid"]) or {}
    b = conceptos.get(rel["target_uid"]) or {}
    return {
        "prompt_version": PROMPT_VERSION,
        "modelo": modelo,
        "source_uid": rel["source_uid"],
        "target_uid": rel["target_uid"],
        "titulo_a": a.get("title") or rel["source_uid"],
        "titulo_b": b.get("title") or rel["target_uid"],
        "area_a": areas.get(a.get("area_uid") or "", "") or (a.get("area_uid") or ""),
        "area_b": areas.get(b.get("area_uid") or "", "") or (b.get("area_uid") or ""),
        "quoted": _texto_quoted(rel),
        "secciones_a": secciones_texto(a),
        "secciones_b": secciones_texto(b),
    }


def input_hash(entradas: Dict[str, Any]) -> str:
    crudo = json.dumps(entradas, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(crudo.encode("utf-8")).hexdigest()


def construir_mensajes(entradas: Dict[str, Any]) -> List[Dict[str, str]]:
    sistema = (
        "Explicas por que dos conceptos de un mapa de conocimiento IT se relacionan. "
        "Respondes SOLO JSON valido, sin texto fuera del JSON."
    )
    usuario = (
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
    ).format(**entradas)
    return [
        {"role": "system", "content": sistema},
        {"role": "user", "content": usuario},
    ]


def _normalizar_salida(cruda: Dict[str, Any], modelo: str, hash_entrada: str) -> Dict[str, Any]:
    tipo = str(cruda.get("type_proposal") or "untyped")
    if tipo not in TIPOS_VALIDOS:
        tipo = "untyped"
    try:
        confianza = float(cruda.get("confidence") or 0.0)
    except (TypeError, ValueError):
        confianza = 0.0
    confianza = min(1.0, max(0.0, confianza))
    compartidos = cruda.get("shared") or []
    return {
        "why": str(cruda.get("why") or "").strip(),
        "how": str(cruda.get("how") or "").strip(),
        "shared": [str(t).strip() for t in compartidos if str(t).strip()],
        "type_proposal": tipo,
        "confidence": confianza,
        "model": modelo,
        "prompt_version": PROMPT_VERSION,
        "input_hash": hash_entrada,
    }


def generar_borradores(
    relaciones: List[Dict[str, Any]],
    conceptos: Dict[str, Any],
    areas: Dict[str, str],
    adapter: Any,
    draft_previo: Optional[Dict[str, Any]] = None,
    *,
    limit: Optional[int] = None,
    uids: Optional[List[str]] = None,
    only_missing: bool = False,
    dry_run: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """Genera/actualiza borradores. `adapter` necesita `chat_json(messages)`."""
    draft: Dict[str, Any] = dict(draft_previo or {})
    stats = {"total": 0, "calls": 0, "cache_hits": 0, "skipped": 0, "dry_run": 0}
    modelo = getattr(adapter, "model", None) or DEFAULT_MODEL

    cantidad = 0
    for rel in relaciones:
        if uids is not None and rel["uid"] not in uids:
            continue
        stats["total"] += 1
        if only_missing and rel["uid"] in draft:
            stats["skipped"] += 1
            continue
        if limit is not None and cantidad >= limit:
            stats["skipped"] += 1
            continue
        entradas = construir_entradas(rel, conceptos, areas, modelo)
        hash_entrada = input_hash(entradas)
        previo = draft.get(rel["uid"]) or {}
        if previo.get("input_hash") == hash_entrada:
            stats["cache_hits"] += 1
            continue
        cantidad += 1
        if dry_run:
            stats["dry_run"] += 1
            continue
        salida = adapter.chat_json(construir_mensajes(entradas))
        stats["calls"] += 1
        draft[rel["uid"]] = _normalizar_salida(salida or {}, modelo, hash_entrada)
    return draft, stats


def cargar_borrador(path: Path = DRAFT_PATH) -> Dict[str, Any]:
    if not Path(path).exists():
        return {}
    return json.loads(Path(path).read_text(encoding="utf-8")) or {}


def guardar_borrador(draft: Dict[str, Any], path: Path = DRAFT_PATH) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(draft, ensure_ascii=False, indent=2, sort_keys=True),
                   encoding="utf-8")
    tmp.replace(path)
    return path


def ultimo_release(workdir: Path = WORKDIR) -> Path:
    dirs = [p for p in (Path(workdir) / "releases").glob("*") if p.is_dir()]
    if not dirs:
        raise FileNotFoundError(f"sin releases en {Path(workdir) / 'releases'}: "
                                "corré primero el release build")
    return max(dirs, key=lambda p: p.stat().st_mtime)


def cargar_release(workdir: Path = WORKDIR, release_dir: Optional[Path] = None
                   ) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, str]]:
    """Lee relaciones + fichas (con secciones) + nombres de area del ultimo release."""
    base = Path(release_dir) if release_dir else ultimo_release(workdir)
    relaciones = json.loads((base / "relations.json").read_text(encoding="utf-8"))
    areas_json = json.loads((base / "areas.json").read_text(encoding="utf-8"))
    areas = {a["uid"]: a["name"] for a in areas_json}
    necesita = set()
    for rel in relaciones:
        necesita.add(rel["source_uid"])
        necesita.add(rel["target_uid"])
    conceptos: Dict[str, Any] = {}
    for uid in necesita:
        ficha_path = base / "concepts" / f"{uid}.json"
        if ficha_path.exists():
            conceptos[uid] = json.loads(ficha_path.read_text(encoding="utf-8"))
    return relaciones, conceptos, areas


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
        relaciones, conceptos, areas = cargar_release(
            WORKDIR, Path(args.release_dir) if args.release_dir else None)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.uid:
        conocidos = {r["uid"] for r in relaciones}
        faltantes = [u for u in args.uid if u not in conocidos]
        if faltantes:
            print(f"error: uid(s) inexistentes en el release: {', '.join(faltantes)}",
                  file=sys.stderr)
            return 2

    previo = cargar_borrador()
    adapter = None
    if not args.dry_run:
        from ikm.api.llm.adapter import LLMAdapter
        from ikm.contracts.config import PlanModelo

        adapter = LLMAdapter(PlanModelo(modelo=args.model) if args.model else PlanModelo())
        if not adapter.disponible:
            print("error: sin GROQ_API_KEY(S) configuradas; nada que generar", file=sys.stderr)
            return 2

    draft, stats = generar_borradores(
        relaciones, conceptos, areas, adapter, previo,
        limit=args.limit, uids=args.uid,
        only_missing=args.only_missing, dry_run=args.dry_run,
    )

    if not args.dry_run:
        guardar_borrador(draft)

    print(f"total={stats['total']} calls={stats['calls']} cache_hits={stats['cache_hits']} "
          f"skipped={stats['skipped']} dry_run={stats['dry_run']} -> {DRAFT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
