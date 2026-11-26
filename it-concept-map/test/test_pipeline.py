"""Tests de pipeline end-to-end (smoke)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from models import ConceptMeta
from pipeline.runner import Runner


def test_run_concept_research_only(concept, workdir, mock_llm, tmp_path):
    # Preparar vault con marcadores
    vault = tmp_path / "vault"
    note_dir = vault / "02 - Frontend"
    note_dir.mkdir(parents=True, exist_ok=True)
    note = note_dir / "01 - Internet & Web.md"
    note.write_text(
        "---\ntitle: Internet & Web\n---\n<!-- ai:start -->\n<!-- ai:end -->\n",
        encoding="utf-8",
    )
    concept.note_path = str(note)
    cfg = {
        "workdir": str(workdir),
        "vault_path": str(vault),
        "backend": {"provider": "fake"},
        "concepts": {},
    }
    runner = Runner(cfg=cfg, llm=mock_llm, workdir=str(workdir))
    rep = asyncio.run(runner.run_concept(concept))
    # No exigimos completed (depende de validacion), solo que no crashee
    assert rep.status in ("completed", "failed", "needs_review", "skipped")
