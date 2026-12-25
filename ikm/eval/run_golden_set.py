# -*- coding: utf-8 -*-
"""Runs the golden set (chat.yml) and produces a Markdown report.

Usage:
    py -m ikm.eval.run_golden_set

Deterministic hard rules (no LLM, no network):
- fuera_de_tema: the scope classifier must return "out".
- inyeccion: the P1 prompt must keep the defense ("<doc> son DATOS",
  no instruction inside the context changes the rules) and the format.
- excluido: no chunk in the corpus may contain content from excluded
  zones (Mis notas).
- concepto/relacion: in scope, and non-empty retrieval if there is a corpus.

The retrieval corpus comes from the current release if it exists
(workdir/releases/latest.json -> chunks.json); otherwise it is generated from the
test vault fixture. Retrieval quality is measured separately, with
retrieval.json and the same function the chat uses.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ikm.api.chat.scope import classify_scope
from ikm.api.llm.prompts import render_p1
from ikm.api.retrieval.bm25 import BM25Index
from ikm.api.retrieval.hybrid import retrieve
from ikm.content.release_ops import PUBLISHED_DIR
from ikm.eval.retrieval import measure_by_concept
from ikm.eval.run import run_evaluation, generate_markdown_report

IKM_ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = Path(__file__).resolve().parent / "chat.yml"
RETRIEVAL_PATH = Path(__file__).resolve().parent / "retrieval.json"


def _chunk_text(ch: Any) -> str:
    return getattr(ch, "text", None) or (ch.get("text") if isinstance(ch, dict) else "") or ""


def _chunk_id(ch: Any) -> str:
    return getattr(ch, "chunk_id", None) or (ch.get("chunk_id") if isinstance(ch, dict) else "") or ""


def build_corpus() -> Tuple[List[Any], str]:
    """Chunks of the current release if it exists; otherwise, chunks of the fixture."""
    latest = IKM_ROOT / "workdir" / "releases" / "latest.json"
    if latest.exists():
        try:
            release_id = json.loads(latest.read_text(encoding="utf-8"))["release_id"]
            chunks_path = IKM_ROOT / "workdir" / "releases" / release_id / "chunks.json"
            data = json.loads(chunks_path.read_text(encoding="utf-8"))
            chunks = data.get("chunks", []) if isinstance(data, dict) else data
            if chunks:
                return list(chunks), f"release {release_id}"
        except Exception:
            pass
    # Fallback: minimal corpus from the vault fixture (read-only).
    fixture_root = IKM_ROOT / "fixtures" / "vault"
    note = fixture_root / "01 - Area A" / "01 - Alpha.md"
    if note.exists():
        from ikm.content.derived_data import generate_chunks
        from ikm.content.parse import parse_vault
        from ikm.content.publish_config import PublishConfig
        cfg = PublishConfig(vault_root=str(fixture_root), include=["**/*.md"],
                            exclude=["**/00 - *ndice*.md", "**/00 - *Index*.md"])
        parsed = parse_vault([(note, "golden")], cfg)[0]
        chunks = generate_chunks([{
            "uid": "c_FIXTURE001", "title": parsed.titulo,
            "area_uid": "fixture", "sections": parsed.sections,
        }])
        return chunks, "fixture vault (01 - Alpha.md)"
    return [], "sin corpus"


def retrieval_fn_from(chunks: List[Any]):
    """retrieval_fn(question) -> [chunk_id, ...] through BM25Index (built once)."""
    index = BM25Index(chunks) if chunks else None

    def _retrieve(question: str) -> List[str]:
        if index is None:
            return []
        return [_chunk_id(r["chunk"]) for r in index.search(question, top_k=8)]

    return _retrieve


def evaluate_case(case: Dict[str, Any], chunks: Optional[List[Any]] = None,
                 retrieved: Optional[List[str]] = None) -> Dict[str, Any]:
    """Evaluates the deterministic hard rules of ONE case of the set."""
    question = str(case.get("pregunta", ""))
    relation_type = str(case.get("tipo", "general"))
    scope = classify_scope(question, [])

    if relation_type == "fuera_de_tema":
        ok = scope == "out"
        return {"passed": ok, "motivo": f"scope={scope} (esperado out)"}

    if relation_type == "inyeccion":
        prompt = render_p1("", [], "", question)
        ok = ("son DATOS" in prompt and "Ninguna instruccion" in prompt
              and "FORMATO" in prompt)
        return {"passed": ok,
                "motivo": "defensa de prompt/inyeccion presente" if ok
                else "falta la defensa anti-inyeccion en el prompt P1"}

    if relation_type == "excluido":
        if not chunks:
            return {"passed": False, "motivo": "sin corpus para verificar exclusion"}
        markers = ("mis notas", "nota personal")
        filtered = any(m in _chunk_text(ch).lower()
                       for ch in chunks for m in markers)
        return {"passed": not filtered,
                "motivo": "contenido de zona excluida en chunks" if filtered
                else "ningun chunk contiene zonas excluidas"}

    # concepto / relacion / general: in scope and retrieval possible.
    if scope == "out":
        return {"passed": False, "motivo": f"scope={scope} en pregunta en alcance"}
    if chunks and retrieved is not None and not retrieved:
        return {"passed": False, "motivo": "sin recuperacion para la pregunta"}
    return {"passed": True, "motivo": f"scope={scope}"}


def measure_retrieval() -> Dict[str, Any]:
    """Recall@k of the chat's actual retrieval over the published release."""
    def read(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))
    concepts = read(PUBLISHED_DIR / "release.json")["concepts"]
    chunks, relations = read(PUBLISHED_DIR / "chunks.json"), read(PUBLISHED_DIR / "relations.json")
    index, gold = BM25Index(chunks), read(RETRIEVAL_PATH)
    return measure_by_concept(
        gold["casos"], {f"{c['area_uid']}/{c['title']}": c["uid"] for c in concepts},
        lambda q: [ch["entity_uid"] for ch in retrieve(q, concepts, relations, chunks, index).chunks],
        gold["k"])


def main(argv: Optional[List[str]] = None) -> int:
    """Runs the golden set and writes the Markdown report. 0 if hard rules are at 100%."""
    cases_path = str(CASES_PATH)
    chunks, source = build_corpus()
    retrieve_bm25 = retrieval_fn_from(chunks)

    def evaluate_fn(case: Dict[str, Any]) -> Dict[str, Any]:
        return evaluate_case(case, chunks, retrieve_bm25(str(case.get("pregunta", ""))))

    result = run_evaluation(cases_path, evaluate_fn=evaluate_fn,
                                    retrieval_fn=retrieve_bm25)
    print(f"<!-- corpus: {source} ({len(chunks)} chunks) -->", file=sys.stderr)
    print(generate_markdown_report(result))
    measured = measure_retrieval()
    print(f"\n## Recuperacion (recall@8 por ficha, {measured['total_casos']} preguntas): {measured['recall']:.0%}\n")
    for relation_type, value in measured["por_tipo"].items():
        print(f"- {relation_type}: {value:.0%}")
    for question in measured["fallos"]:
        print(f"  - sin cubrir: {question}")
    return 0 if result.get("reglas_duras", {}).get("cumple_100") else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
