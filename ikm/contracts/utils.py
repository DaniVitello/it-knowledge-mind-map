# -*- coding: utf-8 -*-
"""Shared utilities (L0.4): hashes, atomic write, cache key."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Union

PathLike = Union[str, os.PathLike]


def sha256_text(text: Union[str, bytes]) -> str:
    if isinstance(text, str):
        text = text.encode("utf-8")
    return hashlib.sha256(text).hexdigest()


def sha256_file(path: PathLike) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic_write(path: PathLike, data: bytes) -> None:
    """Writes to a temporary file and renames it: a half-written file never remains."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=target.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json_atomic(path: PathLike, obj: Any) -> None:
    """Deterministic JSON: sorted keys, no timestamps."""
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)
    atomic_write(path, text.encode("utf-8"))


def cache_key(entry: Any, stage_version: Union[int, str], config_hash: str) -> str:
    """key = hash(input) + stage_version + config_hash.

    If the key did not change, the stage is skipped (idempotence, 6.1).
    """
    if isinstance(entry, (dict, list)):
        raw = json.dumps(entry, ensure_ascii=False, sort_keys=True)
    else:
        raw = entry if isinstance(entry, str) else str(entry)
    return f"{sha256_text(raw)}:{stage_version}:{config_hash}"


def vault_tree_hash(root: PathLike) -> str:
    """Stable hash of a tree (relative path + sha256 of each file)."""
    root = Path(root)
    h = hashlib.sha256()
    if not root.exists():
        return sha256_text("")
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(sha256_file(path).encode("ascii"))
    return h.hexdigest()
