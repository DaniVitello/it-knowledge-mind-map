# -*- coding: utf-8 -*-
"""Revision humana (C4b): el curado guarda los campos P-E completos."""
import yaml

from ikm.tools import review_relations
from ikm.tools.review_relations import entrada_curada, texto_desde_borrador

BORRADOR_PE = {
    "summary": "Resumen del vinculo.",
    "why": "Motivo compartido.",
    "how": "Mecanismo concreto.",
    "when": "Cuando se integra en un servicio.",
    "clarify": "Aclaracion puntual.",
    "from_source": "Desde el lado A.",
    "from_target": "Desde el lado B.",
    "evidence": {"source": ["conexiones: A cita a B"], "target": []},
    "terms": ["transporte"],
    "type_proposal": "depends_on",
    "confidence": 0.9,
    "estado": "validated",
}


def test_texto_desde_borrador_prefiere_summary():
    assert texto_desde_borrador(BORRADOR_PE) == "Resumen del vinculo."
    viejo = {"why": "Porque si.", "how": "Asi nomas."}
    assert texto_desde_borrador(viejo) == "Porque si. Asi nomas."


def test_entrada_curada_incluye_campos_pe_sin_type_proposal():
    entrada = entrada_curada("Resumen del vinculo.", borrador=BORRADOR_PE)
    assert entrada["status"] == "reviewed"
    assert entrada["summary"] == "Resumen del vinculo."
    assert entrada["core"] == "Motivo compartido."
    assert entrada["how"] == "Mecanismo concreto."
    assert entrada["when"].startswith("Cuando")
    assert entrada["clarify"] == "Aclaracion puntual."
    assert entrada["views"]["source"]["text"] == "Desde el lado A."
    assert entrada["views"]["source"]["evidence"] == ["conexiones: A cita a B"]
    # El tipo propuesto por el modelo nunca entra solo (§16.4)
    assert "type" not in entrada


def test_approve_escribe_el_yaml_curado(tmp_path, monkeypatch):
    path = tmp_path / "relation-explanations.yml"
    monkeypatch.setattr(review_relations, "CURATED_PATH", path)
    monkeypatch.setattr(review_relations, "cargar_borrador", lambda *a, **k: {"r_x": BORRADOR_PE})
    assert review_relations.cmd_approve("r_x", None) == 0
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    entrada = data["explanations"]["r_x"]
    assert entrada["text"] == "Resumen del vinculo."
    assert entrada["core"] == "Motivo compartido."
    assert entrada["views"]["target"]["text"] == "Desde el lado B."
