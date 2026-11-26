"""Fixtures compartidos para la suite de tests."""
from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from models import ConceptMeta

WORK_ROOT = Path(__file__).parent / ".tmp-work"


def _reset_work(name: str) -> Path:
    p = WORK_ROOT / name
    if p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True, exist_ok=True)
    return p


@pytest.fixture
def workdir(tmp_path):
    return tmp_path


@pytest.fixture
def concept():
    return ConceptMeta(
        id="frontend-01-internet-web",
        title="Internet & Web",
        area="Frontend",
        note_path="02 - Frontend/01 - Internet & Web.md",
        key_ideas=["HTTP", "DNS"],
        connections=["Backend"],
    )


@pytest.fixture
def fake_backend():
    from sources import backend as B
    return B.FakeBackend()


@pytest.fixture
def mock_llm():
    def _llm(prompt: str) -> str:
        return "# Titulo\n\n## Objetivo\nObjetivo de prueba.\n\n## Ideas clave\n1. Idea.\n"
    return _llm
