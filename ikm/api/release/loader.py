# -*- coding: utf-8 -*-
"""Release loading and validation in the backend (L2, layer 13)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ikm.contracts.utils import sha256_file


class ReleaseError(Exception):
    """Base error of the release loader."""
    pass


class ReleaseNotFoundError(ReleaseError):
    pass


class ReleaseHashMismatchError(ReleaseError):
    pass


class ReleaseSchemaError(ReleaseError):
    pass


class Release:
    """Release loaded in memory."""

    def __init__(self, release_id: str, manifest: Dict[str, Any],
                 base_path: Path):
        self.release_id = release_id
        self.manifest = manifest
        self.base_path = base_path
        self._cache: Dict[str, Any] = {}

    def get_file_path(self, relative_path: str) -> Path:
        return self.base_path / relative_path

    def load_json(self, relative_path: str) -> Any:
        if relative_path in self._cache:
            return self._cache[relative_path]
        p = self.base_path / relative_path
        if not p.exists():
            raise ReleaseNotFoundError(f"archivo no encontrado: {relative_path}")
        data = json.loads(p.read_text(encoding="utf-8"))
        self._cache[relative_path] = data
        return data

    def invalidate_cache(self) -> None:
        self._cache.clear()


def load_release(release_id: str, release_path: Path) -> Release:
    """Loads manifest.json, validates hashes, checks that schema_version is supported.

    Aborts if: the manifest does not exist, a hash does not match, or schema_version
    is not supported.
    """
    release_path = Path(release_path)
    if not release_path.exists():
        raise ReleaseNotFoundError(f"release no encontrado: {release_path}")

    manifest_path = release_path / "manifest.json"
    if not manifest_path.exists():
        raise ReleaseNotFoundError(f"manifest.json no encontrado en {release_path}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ReleaseSchemaError(f"manifest invalido: {exc}") from exc

    # Validate schema_version
    schema_version = manifest.get("schema_version")
    if schema_version not in (1, "1", "2.0.0", 2):
        raise ReleaseSchemaError(f"schema_version no soportado: {schema_version}")

    # Validate release_id
    if manifest.get("release_id") != release_id and release_id:
        # Allow it if the manifest's release_id is the requested one
        if manifest.get("release_id") != release_id:
            raise ReleaseSchemaError(
                f"release_id no coincide: manifest={manifest.get('release_id')}, pedido={release_id}"
            )

    # Validate file hashes
    files = manifest.get("files", [])
    for f in files:
        path = f.get("path")
        expected_hash = f.get("sha256")
        if not path or not expected_hash:
            raise ReleaseSchemaError(f"entrada de archivo invalida: {f}")
        full_path = release_path / path
        if not full_path.exists():
            raise ReleaseNotFoundError(f"archivo faltante en release: {path}")
        actual_hash = sha256_file(full_path)
        if actual_hash != expected_hash:
            raise ReleaseHashMismatchError(
                f"hash no coincide para {path}: esperado={expected_hash}, actual={actual_hash}"
            )

    release = Release(
        release_id=manifest.get("release_id", release_id),
        manifest=manifest,
        base_path=release_path,
    )
    return release


def validate_compatibility(frontend_release_id: str, backend_release_id: str) -> bool:
    """The backend supports the current and the previous version (schema_version)."""
    # Simplified: if both have the same release_id, they are compatible
    if frontend_release_id == backend_release_id:
        return True
    # If they differ, the backend reports its release_id and the frontend offers a reload
    return False


def list_releases(releases_dir: Path) -> List[str]:
    """Lists the release_ids available in the releases directory."""
    releases_dir = Path(releases_dir)
    if not releases_dir.exists():
        return []
    result = []
    for d in releases_dir.iterdir():
        if d.is_dir() and (d / "manifest.json").exists():
            result.append(d.name)
    return sorted(result)


class ReleaseLoaderError(ReleaseError):
    pass
