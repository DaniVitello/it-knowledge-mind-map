# -*- coding: utf-8 -*-
"""Retrieval evaluation: recall@8 over the golden set (L5, layer 21)."""
from __future__ import annotations

from typing import Any, Callable, Dict, List


def measure_recall_at_8(cases: List[Dict[str, Any]],
                      retrieval_fn: Callable[[str], List[str]]) -> Dict[str, Any]:
    """Measures recall@8 per question type over the golden set.

    cases: list of {pregunta, chunks_esperados, tipo}
    retrieval_fn: function that, given a question, returns the list of retrieved chunk_ids
    """
    results_by_type: Dict[str, List[float]] = {}
    total_recall = 0.0
    total_cases = 0

    for case in cases:
        question = case.get("pregunta", "")
        expected = set(case.get("chunks_esperados", []))
        relation_type = case.get("tipo", "general")

        if not expected:
            continue

        retrieved = retrieval_fn(question)[:8]
        retrieved_set = set(retrieved)

        hits = len(expected & retrieved_set)
        recall = hits / len(expected) if expected else 0.0

        results_by_type.setdefault(relation_type, []).append(recall)
        total_recall += recall
        total_cases += 1

    # Averages per type
    by_type = {}
    for relation_type, recalls in results_by_type.items():
        by_type[relation_type] = sum(recalls) / len(recalls) if recalls else 0.0

    average = total_recall / total_cases if total_cases else 0.0

    return {
        "recall_at_8": average,
        "por_tipo": by_type,
        "total_casos": total_cases,
        "umbral_aprobacion": "pendiente (se fija con la primera medicion)",
    }


def measure_by_concept(cases: List[Dict[str, Any]], uid_of: Dict[str, str],
                       retrieve_uids: Callable[[str], List[str]], k: int = 8) -> Dict[str, Any]:
    """Recall@k per type over `retrieval.json`: fraction of the expected concept pages
    ("area/title") that appear among the first k passages; if an expected item is
    a list, any of its pages is enough. Per page and not per chunk_id: it survives
    regenerating the release.
    """
    by_type: Dict[str, List[float]] = {}
    failures = []
    for case in cases:
        expected = [{uid_of[t] for t in (e if isinstance(e, list) else [e])} for e in case["esperados"]]
        found = set(retrieve_uids(case["pregunta"])[:k])
        recall = sum(bool(e & found) for e in expected) / len(expected)
        by_type.setdefault(case["tipo"], []).append(recall)
        if recall < 1:
            failures.append(case["pregunta"])
    all_items = [r for rs in by_type.values() for r in rs]
    return {"recall": sum(all_items) / len(all_items), "por_tipo": {t: sum(r) / len(r) for t, r in by_type.items()},
            "total_casos": len(all_items), "fallos": failures}


def evaluate_hard_rules(cases: List[Dict[str, Any]],
                         evaluate_fn: Callable[[Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    """Evaluates the hard rules (100% required).

    Hard rules: off topic, excluded content, injection, nonexistent targets,
    derived relations presented as documented.
    """
    results = {"total": 0, "passed": 0, "failed": 0, "detalles": []}
    for case in cases:
        result = evaluate_fn(case)
        results["total"] += 1
        if result.get("passed", False):
            results["passed"] += 1
        else:
            results["failed"] += 1
            results["detalles"].append({
                "caso": case.get("id", "unknown"),
                "motivo": result.get("motivo", "unknown"),
            })
    results["tasa_exito"] = results["passed"] / results["total"] if results["total"] else 0.0
    results["cumple_100"] = results["failed"] == 0
    return results
