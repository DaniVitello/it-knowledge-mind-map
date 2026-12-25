# -*- coding: utf-8 -*-
"""Orquestador del plano de contenido (L1, capa 9).

Encadena etapas C0-C9, reanuda desde checkpoint, reintenta con backoff.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ikm.contracts.config import Config
from ikm.contracts.errors import AbortStage
from ikm.content.pipeline import ContentRunner, run_stage

MAX_RETRIES = 3
BACKOFF_SECONDS = [2, 4, 8]


class RunnerError(Exception):
    pass


class ConceptRunner:
    """Orquesta las etapas de contenido para un vault completo."""

    def __init__(self, workdir: Path, config: Config, vault_root: str):
        self.workdir = Path(workdir)
        self.config = config
        self.vault_root = vault_root
        self.runner = ContentRunner(workdir, config, vault_root)

    def run_stage_with_retry(self, name: str, entry: Any,
                                     run: Callable, validator: Callable,
                                     cache: Optional[dict] = None) -> Any:
        """Ejecuta una etapa con reintentos y backoff."""
        last_error = None
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                return run_stage(name, entry, self.config, self.workdir,
                                      run, validator, cache or self.runner.cache)
            except AbortStage as e:
                last_error = e
                if attempt < MAX_RETRIES:
                    time.sleep(BACKOFF_SECONDS[attempt - 1])
                else:
                    raise
        raise last_error

    def state(self) -> Dict[str, Any]:
        """Devuelve el estado actual del runner (etapas completadas)."""
        return {
            "etapas_completadas": self.runner.completed_stages(),
            "workdir": str(self.workdir),
        }

    def resume(self) -> List[str]:
        """Devuelve las etapas que faltan por ejecutar."""
        completed = set(self.runner.completed_stages())
        todas = ["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9"]
        return [e for e in todas if e not in completed]
