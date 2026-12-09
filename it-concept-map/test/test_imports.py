"""Smoke tests: todos los modulos del nuevo layout importan."""
from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path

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


ROOT = Path(__file__).resolve().parent.parent


def test_cli_validate_help_no_crash():
    # Regresion: cmd_validate usaba import relativo (from . import validation)
    # y reventaba al correr como script.
    r = subprocess.run(
        [sys.executable, "cli.py", "validate", "--help"],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    assert "validate" in r.stdout.lower()


def test_exe_stale_fails_with_deprecated_message():
    # Los scripts exe/ importan el paquete `main/` eliminado: deben fallar
    # con un mensaje DEPRECATED explicito, no con ModuleNotFoundError.
    r = subprocess.run(
        [sys.executable, "exe/run_pipeline.py", "--help"],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 2
    assert "DEPRECATED" in r.stderr
