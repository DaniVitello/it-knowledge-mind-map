"""Tests de state."""
from __future__ import annotations

from state import ConceptState, ConceptStatus, save_state, load_state


def test_state_roundtrip(tmp_path):
    st = ConceptState(concept_id="c1")
    st.status = ConceptStatus.PENDING
    save_state(st, workdir=tmp_path)
    loaded = load_state("c1", workdir=tmp_path)
    assert loaded is not None
    assert loaded.concept_id == "c1"
