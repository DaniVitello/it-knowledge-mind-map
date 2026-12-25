# -*- coding: utf-8 -*-
"""Takes the plan from `gaps` to the pipeline that researches and writes (it-concept-map).

The two projects talk only through the command line and the vault: the pipeline
keeps its own state, so repeating the run resumes it.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

PIPELINE = Path(__file__).resolve().parents[2] / "it-concept-map"

# Exit codes of it-concept-map/cli.py
OK, PAUSED, NEEDS_REVIEW = 0, 2, 3


def v1_runner(vault: Path) -> Callable[..., int]:
    def run_command(*args: str) -> int:
        return subprocess.run([sys.executable, "-X", "utf8", "cli.py", "--vault", str(Path(vault).resolve()), *args],
                              cwd=PIPELINE, check=False).returncode
    return run_command


def complete(jobs: List[Dict[str, Any]], run_command: Callable[..., int]) -> Dict[str, Any]:
    """Runs the jobs in order. A failure does not stop the rest; a pause does."""
    r: Dict[str, Any] = {"done": [], "failed": [], "review": [], "pending": [], "paused": False}
    if jobs and run_command("check") != OK:
        return {**r, "paused": True, "pending": [t["title"] for t in jobs]}
    for i, t in enumerate(jobs):
        if t["action"] == "create":
            ideas = [x for idea in t.get("ideas") or [] for x in ("--idea", idea)]
            # If the note already exists (an earlier run got to create it), completing it is enough.
            run_command("add", t["title"], "--area", t["area"], *ideas)
        exit_code = run_command("run", "--concept", t["title"], "--area", t["area"], "--redo")
        if exit_code == PAUSED:
            return {**r, "paused": True, "pending": [x["title"] for x in jobs[i:]]}
        r[{OK: "done", NEEDS_REVIEW: "review"}.get(exit_code, "failed")].append(t["title"])
    return r
