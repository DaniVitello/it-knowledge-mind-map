# -*- coding: utf-8 -*-
"""Release loader tests (L2)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.release.loader import load_release, validate_compatibility, list_releases


def _create_release(tmp: Path, release_id: str) -> Path:
    rdir = tmp / release_id
    rdir.mkdir()
    manifest = {
        "schema_version": 1,
        "release_id": release_id,
        "counts": {"concepts": 1},
        "files": [],
    }
    (rdir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return rdir


def test_load_release_ok():
    with tempfile.TemporaryDirectory() as tmp:
        rdir = _create_release(Path(tmp), "rel-001")
        release = load_release("rel-001", rdir)
        assert release.release_id == "rel-001"


def test_load_release_that_does_not_exist():
    with tempfile.TemporaryDirectory() as tmp:
        try:
            load_release("no-existe", Path(tmp) / "no-existe")
            assert False, "should raise"
        except Exception:
            pass


def test_manifest_content_hash_is_stable_and_release_loads(tmp_path):
    from ikm.content.package import (
        compute_content_hash,
        compute_release_id,
        package_release,
        write_release_files,
        save_manifest,
    )
    from ikm.content.release_files import serialize_json
    from ikm.contracts.utils import sha256_bytes

    payloads = {"data.json": {"hola": 1}}
    planned = [{"path": p, "sha256": sha256_bytes(serialize_json(o))}
                 for p, o in sorted(payloads.items())]
    rid = compute_release_id(planned)
    rdir = tmp_path / "workdir" / "releases" / rid
    actual = write_release_files(rdir, payloads)
    manifest = package_release(
        workdir=tmp_path / "workdir", concepts=0, areas=0, relations=0,
        journey_records=0, evidence_items=0, chunks=0,
        files=actual, release_dir=rdir)
    # content_hash: complete, stable (no date) and suffix of the release_id.
    assert manifest["content_hash"] == compute_content_hash(actual)
    assert len(manifest["content_hash"]) == 64
    assert manifest["release_id"] == rid
    assert rid.endswith(manifest["content_hash"][:8])
    # Same content with the files in another order => same content_hash.
    manifest2 = package_release(
        workdir=tmp_path / "workdir", concepts=0, areas=0, relations=0,
        journey_records=0, evidence_items=0, chunks=0,
        files=list(reversed(actual)))
    assert manifest2["content_hash"] == manifest["content_hash"]
    # The release still loads with the new field in the manifest.
    save_manifest(tmp_path / "workdir", manifest)
    rel = load_release(rid, rdir)
    assert rel.manifest["content_hash"] == manifest["content_hash"]


def test_validate_compatibility():
    assert validate_compatibility("r1", "r1") is True
    assert validate_compatibility("r1", "r2") is False


def test_list_releases():
    with tempfile.TemporaryDirectory() as tmp:
        _create_release(Path(tmp), "rel-001")
        _create_release(Path(tmp), "rel-002")
        releases = list_releases(Path(tmp))
        assert "rel-001" in releases
        assert "rel-002" in releases
