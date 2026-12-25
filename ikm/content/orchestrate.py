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
OK, PAUSA, REVISION = 0, 2, 3


def correr_v1(vault: Path) -> Callable[..., int]:
    def correr(*args: str) -> int:
        return subprocess.run([sys.executable, "-X", "utf8", "cli.py", "--vault", str(Path(vault).resolve()), *args],
                              cwd=PIPELINE, check=False).returncode
    return correr


def completar(trabajos: List[Dict[str, Any]], correr: Callable[..., int]) -> Dict[str, Any]:
    """Ejecuta los trabajos en orden. Un fallo no frena al resto; una pausa si."""
    r: Dict[str, Any] = {"done": [], "failed": [], "review": [], "pending": [], "paused": False}
    if trabajos and correr("check") != OK:
        return {**r, "paused": True, "pending": [t["title"] for t in trabajos]}
    for i, t in enumerate(trabajos):
        if t["action"] == "create":
            ideas = [x for idea in t.get("ideas") or [] for x in ("--idea", idea)]
            # Si la nota ya existe (una corrida anterior llego a crearla), alcanza con completarla.
            correr("add", t["title"], "--area", t["area"], *ideas)
        codigo = correr("run", "--concept", t["title"], "--area", t["area"], "--redo")
        if codigo == PAUSA:
            return {**r, "paused": True, "pending": [x["title"] for x in trabajos[i:]]}
        r[{OK: "done", REVISION: "review"}.get(codigo, "failed")].append(t["title"])
    return r
