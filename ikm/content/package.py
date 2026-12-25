# -*- coding: utf-8 -*-
"""C9 — Packaging (L1, layer 11).

Writes the release files atomically, generates manifest.json with the ACTUAL
hashes of the bytes on disk, and the release_id. Does not publish.

Fail-closed: if a file is missing or its hash does not match, it aborts.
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
    """release_id = UTC date + prefix of the content hash (which has no date)."""
    content_hash = _release_content_hash(files)
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"{date}-{content_hash[:8]}"


def compute_content_hash(files: List[Dict[str, Any]]) -> str:
    """Stable, complete hash of the release content (no date).

    It is the identifier for comparing releases: same content => same
    content_hash, even if the release_id (which includes the date) differs.
    Computed only over the payload files, never over the manifest.
    """
    return _release_content_hash(files)


def _release_content_hash(files: List[Dict[str, Any]]) -> str:
    """Hash of the release content (stable order by path, no date)."""
    h = hashlib.sha256()
    for a in sorted(files, key=lambda x: x["path"]):
        h.update(a["path"].encode("utf-8"))
        h.update(b"\0")
        h.update(a["sha256"].encode("ascii"))
    return h.hexdigest()


def list_release_files(release_dir: Path) -> List[Dict[str, str]]:
    """Lists every release file with its actual sha256 on disk."""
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
    """Writes each JSON payload atomically and returns path + actual sha256.

    Paths may be nested (concepts/<uid>.json). The directory is created if it
    does not exist; each file is written as tmp+rename (never half-written).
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
    """Generates the manifest with counts, files (path + sha256) and release_id.

    If `release_dir` is given, checks against disk that each file exists and
    its hash matches (fail-closed). Aborts on invalid input.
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
        "vault_hash": "",  # filled in by the runner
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
    """Saves manifest.json atomically and updates latest.json."""
    release_dir = workdir / "releases" / manifest["release_id"]
    release_dir.mkdir(parents=True, exist_ok=True)
    dest = release_dir / "manifest.json"
    write_json_atomic(dest, manifest)
    latest = workdir / "releases" / "latest.json"
    write_json_atomic(latest, {"release_id": manifest["release_id"]})
    return dest