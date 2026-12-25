# -*- coding: utf-8 -*-
"""Lleva el plan de `gaps` al pipeline que investiga y redacta (it-concept-map).

Los dos proyectos se hablan solo por la linea de comandos y el vault: el
pipeline guarda su propio estado, asi que repetir la corrida retoma.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

PIPELINE = Path(__file__).resolve().parents[2] / "it-concept-map"

# Codigos de salida de it-concept-map/cli.py
OK, PAUSED, NEEDS_REVIEW = 0, 2, 3


def v1_runner(vault: Path) -> Callable[..., int]:
    def run_command(*args: str) -> int:
        return subprocess.run([sys.executable, "-X", "utf8", "cli.py", "--vault", str(Path(vault).resolve()), *args],
                              cwd=PIPELINE, check=False).returncode
    return run_command


def complete(jobs: List[Dict[str, Any]], run_command: Callable[..., int]) -> Dict[str, Any]:
    """Ejecuta los trabajos en orden. Un fallo no frena al resto; una pausa si."""
    r: Dict[str, Any] = {"done": [], "failed": [], "review": [], "pending": [], "paused": False}
    if jobs and run_command("check") != OK:
        return {**r, "paused": True, "pending": [t["title"] for t in jobs]}
    for i, t in enumerate(jobs):
        if t["action"] == "create":
            ideas = [x for idea in t.get("ideas") or [] for x in ("--idea", idea)]
            # Si la nota ya existe (una corrida anterior llego a crearla), alcanza con completarla.
            run_command("add", t["title"], "--area", t["area"], *ideas)
        exit_code = run_command("run", "--concept", t["title"], "--area", t["area"], "--redo")
        if exit_code == PAUSED:
            return {**r, "paused": True, "pending": [x["title"] for x in jobs[i:]]}
        r[{OK: "done", NEEDS_REVIEW: "review"}.get(exit_code, "failed")].append(t["title"])
    return r
