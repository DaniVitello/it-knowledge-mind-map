# -*- coding: utf-8 -*-
"""Evaluacion de recuperacion: recall@8 sobre conjunto de oro (L5, capa 21)."""
from __future__ import annotations

from typing import Any, Callable, Dict, List


def measure_recall_at_8(cases: List[Dict[str, Any]],
                      retrieval_fn: Callable[[str], List[str]]) -> Dict[str, Any]:
    """Mide recall@8 por tipo de pregunta sobre el conjunto de oro.

    casos: lista de {pregunta, chunks_esperados, tipo}
    recuperacion_fn: funcion que dado una pregunta devuelve lista de chunk_ids recuperados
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

    # Promedios por tipo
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
    """Recall@k por tipo sobre `retrieval.json`: fraccion de las fichas esperadas
    ("area/titulo") que aparecen entre los primeros k pasajes; si un esperado es
    una lista, alcanza con cualquiera de sus fichas. Por ficha y no por
    chunk_id: sobrevive a regenerar el release."""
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
    """Evalua las reglas duras (100% requerido).

    Reglas duras: fuera de tema, contenido excluido, inyeccion, destinos inexistentes,
    relaciones derived presentadas como documentadas.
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
