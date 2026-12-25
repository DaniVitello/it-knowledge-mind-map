# -*- coding: utf-8 -*-
"""C9 — Empaquetado (L1, capa 11).

Escribe los archivos del release de forma atomica, genera manifest.json
con hashes REALES de los bytes en disco y el release_id. No publica.

Fail-closed: si un archivo falta o su hash no coincide, aborta.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import sha256_file, write_json_atomic, atomic_write
from ikm.content.release_files import serialize_json


class PackageError(AbortStage):
    pass


class HashMismatchError(PackageError):
    pass


def compute_release_id(files: List[Dict[str, Any]]) -> str:
    """release_id = fecha UTC + prefijo del hash de contenido (sin fecha)."""
    content_hash = _release_content_hash(files)
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"{date}-{content_hash[:8]}"


def compute_content_hash(files: List[Dict[str, Any]]) -> str:
    """Hash estable y completo del contenido del release (sin fecha).

    Es el identificador para comparar releases: mismo contenido => mismo
    content_hash, aunque el release_id (que incluye la fecha) difiera.
    Se calcula solo sobre los archivos de payload, nunca sobre el manifest.
    """
    return _release_content_hash(files)


def _release_content_hash(files: List[Dict[str, Any]]) -> str:
    """Hash del contenido del release (orden estable por path, sin fecha)."""
    h = hashlib.sha256()
    for a in sorted(files, key=lambda x: x["path"]):
        h.update(a["path"].encode("utf-8"))
        h.update(b"\0")
        h.update(a["sha256"].encode("ascii"))
    return h.hexdigest()


def list_release_files(release_dir: Path) -> List[Dict[str, str]]:
    """Lista todos los archivos del release con su sha256 real en disco."""
    files: List[Dict[str, str]] = []
    if not release_dir.exists():
        return files
    for p in sorted(release_dir.rglob("*")):
        if p.is_file():
            rel = p.relative_to(release_dir).as_posix()
            files.append({"path": rel, "sha256": sha256_file(p)})
    return files


def write_release_files(release_dir: Path,
                              payloads: Dict[str, Any]) -> List[Dict[str, str]]:
    """Escribe cada payload JSON de forma atomica y devuelve path+sha256 real.

    Los paths pueden ser anidados (concepts/<uid>.json). El directorio se
    crea si no existe; cada archivo se escribe tmp+rename (nunca a medias).
    """
    release_dir = Path(release_dir)
    release_dir.mkdir(parents=True, exist_ok=True)
    files: List[Dict[str, str]] = []
    for rel in sorted(payloads):
        target = release_dir / rel
        atomic_write(target, serialize_json(payloads[rel]))
        files.append({"path": rel, "sha256": sha256_file(target)})
    return files


def package_release(workdir: Path, concepts: int, areas: int, relations: int,
               journey_records: int, evidence_items: int, chunks: int,
               files: List[Dict[str, str]],
               release_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Genera el manifest con counts, files (path + sha256) y release_id.

    Si `release_dir` se provee, verifica contra disco que cada archivo
    exista y su hash coincida (fail-closed). Aborta ante entradas invalidas.
    """
    for a in files:
        if not a.get("path") or not a.get("sha256") or len(a["sha256"]) != 64:
            raise HashMismatchError("invalid_file_entry", stage="C9",
                                    detail={"archivo": a})
    if release_dir is not None:
        release_dir = Path(release_dir)
        for a in files:
            p = release_dir / a["path"]
            if not p.is_file():
                raise HashMismatchError("missing_release_file", stage="C9",
                                        detail={"archivo": a["path"]})
            real = sha256_file(p)
            if real != a["sha256"]:
                raise HashMismatchError("hash_mismatch", stage="C9",
                                        detail={"archivo": a["path"],
                                                 "esperado": a["sha256"],
                                                 "real": real})

    manifest = {
        "schema_version": 1,
        "release_id": compute_release_id(files),
        "content_hash": compute_content_hash(files),
        "pipeline_version": "0.1.0",
        "vault_hash": "",  # se llena desde el runner
        "counts": {
            "concepts": concepts,
            "areas": areas,
            "relations": relations,
            "journey_records": journey_records,
            "evidence": evidence_items,
            "chunks": chunks,
        },
        "files": sorted(files, key=lambda x: x["path"]),
    }
    return manifest


def save_manifest(workdir: Path, manifest: Dict[str, Any]) -> Path:
    """Guarda manifest.json de forma atomica y actualiza latest.json."""
    release_dir = workdir / "releases" / manifest["release_id"]
    release_dir.mkdir(parents=True, exist_ok=True)
    dest = release_dir / "manifest.json"
    write_json_atomic(dest, manifest)
    latest = workdir / "releases" / "latest.json"
    write_json_atomic(latest, {"release_id": manifest["release_id"]})
    return dest