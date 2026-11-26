"""Smoke tests: todos los modulos del nuevo layout importan."""
from __future__ import annotations

import importlib

MODULES = [
    "models",
    "state",
    "areas",
    "sources",
    "sources.backend",
    "sources.notebook",
    "llm",
    "llm.llm_groq",
    "llm.prompts",
    "synthesis",
    "synthesis.synthesis",
    "validation",
    "validation.validation",
    "writer",
    "writer.writer",
    "research",
    "research.research",
    "pipeline",
    "pipeline.runner",
    "cli",
]


def test_all_modules_import():
    for m in MODULES:
        importlib.import_module(m)
