"""Smoke tests: every module of the new layout can be imported."""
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
    # Regression: cmd_validate used a relative import (from . import validation)
    # and crashed when running as a script.
    r = subprocess.run(
        [sys.executable, "cli.py", "validate", "--help"],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    assert "validate" in r.stdout.lower()


def test_documented_scripts_work():
    for script in ("run_pipeline.py", "retry_failed.py"):
        r = subprocess.run([sys.executable, f"exe/{script}", "--help"], cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        assert "--area" in r.stdout and "--concept" in r.stdout
