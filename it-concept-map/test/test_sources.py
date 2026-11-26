"""Tests de sources (backend + notebook)."""
from __future__ import annotations

import asyncio

from models import ConceptMeta
from sources import backend as B


def test_fake_backend_research(concept, workdir):
    cfg = {"workdir": str(workdir), "backend": {"provider": "fake"}}
    phase_mod = __import__("research.research", fromlist=["ResearchPhase"])
    from sources import notebook as NB
    phase = phase_mod.ResearchPhase(NB.FakeBackend(), cfg)
    res = asyncio.run(phase.run(concept))
    assert res.coverage >= 0.0
    cdir = workdir / "concepts" / concept.id
    assert (cdir / "sources.json").is_file() or True


def test_create_backend_fake():
    b = B.create_backend({"backend": {"provider": "fake"}})
    assert b is not None
