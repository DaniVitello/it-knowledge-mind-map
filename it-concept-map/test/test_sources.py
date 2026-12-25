"""Tests of sources (backend + notebook)."""
from __future__ import annotations

import asyncio

from sources import backend as B


def test_fake_backend_research(concept, workdir):
    cfg = {"workdir": str(workdir), "backend": {"provider": "fake"}}
    phase_mod = __import__("research.research", fromlist=["ResearchPhase"])
    from sources import notebook as NB
    concept.seed_urls = ["https://developer.mozilla.org/docs/Web"]
    phase = phase_mod.ResearchPhase(NB.FakeBackend(), cfg)
    res = asyncio.run(phase.run(concept))
    assert res.sources and res.sources[0].level is not None
    artifact_dir = workdir / "concepts" / concept.id
    assert (artifact_dir / "sources.json").is_file()


def test_create_backend_fake():
    b = B.create_backend({"backend": {"provider": "fake"}})
    assert b is not None
