"""Tests de validation."""
from __future__ import annotations

import asyncio
import json

from models import ConceptMeta
from validation.validation import ValidationPhase


def test_validation_phase_runs(concept, workdir):
    cdir = workdir / "concepts" / concept.id
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "synthesis.json").write_text(
        json.dumps({"concept_id": concept.id, "markdown": "## Objetivo\nx", "sections": {"Objetivo": "x"}}),
        encoding="utf-8",
    )
    from state import ConceptState, ConceptStatus, save_state
    st = ConceptState(concept_id=concept.id)
    st.status = ConceptStatus.SYNTHESIZED
    save_state(st, workdir=workdir)
    cfg = {"workdir": str(workdir)}
    phase = ValidationPhase(cfg=cfg)
    res = asyncio.run(phase.run(concept))
    assert hasattr(res, "is_valid")
