"""Tests de synthesis."""
from __future__ import annotations

import asyncio

from llm.prompts import build_prompt, CONTRACT_SECTIONS
from models import ConceptMeta
from sources import backend as B
from synthesis.synthesis import SynthesisPhase


def test_build_prompt_returns_string(concept, workdir):
    raw = {"answers": []}
    sources = {"sources": []}
    prompt = build_prompt(concept, raw, sources)
    assert isinstance(prompt, str)
    assert concept.title in prompt
    assert len(CONTRACT_SECTIONS) == 10


def test_synthesis_phase_with_mock_llm(concept, workdir, mock_llm):
    # Preparar research minimo
    import json
    cdir = workdir / "concepts" / concept.id
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "raw_research.json").write_text(
        json.dumps({"concept_id": concept.id, "answers": [{"qid": "a1", "group": "a", "answer_md": "respuesta de prueba"}], "researched_at": "2026-01-01T00:00:00Z", "freshness_window_days": 365}),
        encoding="utf-8",
    )
    (cdir / "sources.json").write_text(json.dumps({"sources": [{"source_id": "s1", "title": "t", "url": "u"}]}), encoding="utf-8")
    from state import ConceptState, ConceptStatus, save_state
    st = ConceptState(concept_id=concept.id)
    st.status = ConceptStatus.RESEARCHED
    save_state(st, workdir=workdir)
    cfg = {"workdir": str(workdir), "concepts": {}}
    phase = SynthesisPhase(llm=mock_llm, cfg=cfg)
    res = asyncio.run(phase.run(concept))
    assert res.markdown or res.sections is not None
