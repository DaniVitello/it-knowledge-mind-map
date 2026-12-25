# -*- coding: utf-8 -*-
"""Reglas comunes a TODO el pipeline de contenido (L1.0).

1. Solo lectura sobre el vault: hash del arbol antes y despues; si cambia, aborta.
2. Idempotencia: clave_cache(entrada, version_etapa, hash_config); si no cambio, se omite.
3. Ejecucion: salida validada contra el esquema de la etapa.
4. Solo lectura verificada: compara el hash del vault.
5. Determinismo: ordenamiento estable, semillas fijas, sin marcas de tiempo.
6. Guardado atomico + registro en run.json.
Una etapa que falla conserva las salidas de las anteriores.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ikm.contracts.config import Config
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import cache_key, write_json_atomic, vault_tree_hash, sha256_text

from .schemas import RunLog, RunRecord

STAGE_VERSION = {"C0": 1, "C1": 1, "C2": 1, "C3": 1, "C4": 1, "C5": 1, "C9": 1}


class Stage:
    """Resultado de una etapa de contenido: salida validada + registro."""

    def __init__(self, name: str, output: Any, input_hash: str, duration_s: float,
                 cache_hit: bool = False, warnings: Optional[List[str]] = None,
                 errors: Optional[List[str]] = None) -> None:
        self.name = name
        self.output = output
        self.hash_entrada = input_hash
        self.duracion_s = duration_s
        self.cache_hit = cache_hit
        self.warnings = warnings or []
        self.errores = errors or []

    def to_record(self) -> RunRecord:
        return RunRecord(
            etapa=self.name,
            version=STAGE_VERSION.get(self.name, 1),
            hash_entrada=self.hash_entrada,
            hash_salida=sha256_text(str(self.output)),
            duracion_s=round(self.duracion_s, 3),
            cache_hit=self.cache_hit,
            warnings=self.warnings,
            errores=self.errores,
        )


def run_stage(name: str, entry: Any, config: Config, workdir: Path,
                   run: Callable[[], Any], validator: Callable[[Any], Any],
                   cache: Optional[Dict[str, Any]] = None) -> Stage:
    """Ejecuta una etapa con las reglas comunes. Conserva salidas previas si falla."""
    vault_root = getattr(config, "_vault_root", None)
    vault_hash_before = vault_tree_hash(vault_root) if vault_root else None

    cfg_hash = config.config_hash()
    key = cache_key(entry, STAGE_VERSION.get(name, 1), cfg_hash)
    if cache is not None and key in cache:
        return Stage(name, cache[key], key, 0.0, cache_hit=True)

    t0 = time.perf_counter()
    output = run()
    output = validator(output)
    duration = time.perf_counter() - t0

    if vault_root is not None:
        if vault_tree_hash(vault_root) != vault_hash_before:
            raise AbortStage("vault_modified", stage=name,
                             detail={"hash_antes": vault_hash_before})

    if cache is not None:
        cache[key] = output
    return Stage(name, output, key, duration)


class ContentRunner:
    """Orquesta etapas de contenido con workdir, run.json y reanudacion."""

    def __init__(self, workdir: Path, config: Config, vault_root: str) -> None:
        self.workdir = Path(workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        self.config = config
        self.config._vault_root = vault_root
        self.cache: Dict[str, Any] = {}
        self.runlog = RunLog()
        self._load_runlog()

    def _runlog_path(self) -> Path:
        return self.workdir / "run.json"

    def _load_runlog(self) -> None:
        p = self._runlog_path()
        if p.exists():
            try:
                self.runlog = RunLog.model_validate_json(p.read_text(encoding="utf-8"))
            except Exception:
                self.runlog = RunLog()

    def save_runlog(self) -> None:
        write_json_atomic(self._runlog_path(), self.runlog.model_dump())

    def save_output(self, name: str, output: Any) -> Path:
        """Guarda la salida de una etapa de forma atomica (determinista)."""
        if hasattr(output, "model_dump"):
            data = output.model_dump()
        elif isinstance(output, list):
            data = [x.model_dump() if hasattr(x, "model_dump") else x for x in output]
        else:
            data = output
        path = self.workdir / f"{name}.json"
        write_json_atomic(path, data)
        return path

    def record(self, stage: Stage) -> None:
        self.runlog.etapas.append(stage.to_record())
        self.save_runlog()

    def completed_stages(self) -> List[str]:
        return [e.etapa for e in self.runlog.etapas if not e.errores]





