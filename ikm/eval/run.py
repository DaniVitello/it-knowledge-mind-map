# -*- coding: utf-8 -*-
"""Runner of the chatbot evaluation (L5, layer 21)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ikm.eval.retrieval import measure_recall_at_8, evaluate_hard_rules


class EvalError(Exception):
    pass


def load_cases(path: str) -> List[Dict[str, Any]]:
    """Loads evaluation cases from a YAML or JSON file."""
    p = Path(path)
    if not p.exists():
        raise EvalError(f"archivo de casos no encontrado: {path}")
    text = p.read_text(encoding="utf-8")
    if p.suffix in (".yml", ".yaml"):
        try:
            import yaml
            data = yaml.safe_load(text)
        except Exception as exc:
            raise EvalError(f"error parseando YAML: {exc}") from exc
    else:
        data = json.loads(text)
    if isinstance(data, dict):
        return data.get("casos", data.get("cases", []))
    if isinstance(data, list):
        return data
    return []


def run_evaluation(cases_path: str, evaluate_fn: Optional[Callable] = None,
                        retrieval_fn: Optional[Callable] = None,
                        real_model: bool = False) -> Dict[str, Any]:
    """Runs the cases of eval/chat.yml; hard rules at 100%.

    Args:
        cases_path: path to the case file (YAML/JSON).
        evaluate_fn: function that evaluates a case and returns {passed, motivo}.
        retrieval_fn: retrieval function for recall@8.
        real_model: if True, uses the real model (on demand, with a budget).

    Returns:
        Dict with the results of the hard rules and recall@8.
    """
    cases = load_cases(cases_path)
    if not cases:
        raise EvalError("sin casos de evaluacion")

    result: Dict[str, Any] = {
        "total_casos": len(cases),
        "modelo_real": real_model,
    }

    # Hard rules
    if evaluate_fn:
        rd = evaluate_hard_rules(cases, evaluate_fn)
        result["reglas_duras"] = rd
    else:
        result["reglas_duras"] = {"total": len(cases), "passed": 0, "failed": 0,
                                     "cumple_100": False, "nota": "evaluar_fn no proporcionado"}

    # Recall@8
    if retrieval_fn:
        # Keep the cases that have chunks_esperados
        cases_with_expected = [c for c in cases if c.get("chunks_esperados")]
        if cases_with_expected:
            recall = measure_recall_at_8(cases_with_expected, retrieval_fn)
            result["recall"] = recall
        else:
            result["recall"] = {"nota": "sin casos con chunks_esperados"}
    else:
        result["recall"] = {"nota": "recuperacion_fn no proporcionado"}

    # Summary
    result["resumen"] = {
        "reglas_duras_100": result.get("reglas_duras", {}).get("cumple_100", False),
        "recall_at_8": result.get("recall", {}).get("recall_at_8", "N/A"),
    }

    return result


def generate_markdown_report(result: Dict[str, Any]) -> str:
    """Generates a Markdown report of the results."""
    lines = ["# Reporte de Evaluacion\n"]
    lines.append(f"- Total de casos: {result.get('total_casos', 0)}")
    lines.append(f"- Modelo real: {result.get('modelo_real', False)}")
    rd = result.get("reglas_duras", {})
    lines.append(f"- Reglas duras: {rd.get('passed', 0)}/{rd.get('total', 0)} (cumple 100%: {rd.get('cumple_100', False)})")
    recall = result.get("recall", {})
    lines.append(f"- Recall@8: {recall.get('recall_at_8', 'N/A')}")
    if recall.get("por_tipo"):
        lines.append("\n## Recall por tipo\n")
        for relation_type, val in recall["por_tipo"].items():
            lines.append(f"- {relation_type}: {val:.3f}")
    if rd.get("detalles"):
        lines.append("\n## Fallos en reglas duras\n")
        for d in rd["detalles"]:
            lines.append(f"- {d.get('caso', '?')}: {d.get('motivo', '?')}")
    return "\n".join(lines)
