# -*- coding: utf-8 -*-
"""Tests de release loader (L2)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.release.loader import cargar_release, validar_compatibilidad, listar_releases


def _crear_release(tmp: Path, release_id: str) -> Path:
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


def test_cargar_release_ok():
    with tempfile.TemporaryDirectory() as tmp:
        rdir = _crear_release(Path(tmp), "rel-001")
        release = cargar_release("rel-001", rdir)
        assert release.release_id == "rel-001"


def test_cargar_release_no_existe():
    with tempfile.TemporaryDirectory() as tmp:
        try:
            cargar_release("no-existe", Path(tmp) / "no-existe")
            assert False, "should raise"
        except Exception:
            pass


def test_manifest_content_hash_estable_y_release_carga(tmp_path):
    from ikm.content.package import (
        calcular_content_hash,
        calcular_release_id,
        empaquetar,
        escribir_archivos_release,
        guardar_manifest,
    )
    from ikm.content.release_files import serializar_json
    from ikm.contracts.utils import sha256_bytes

    payloads = {"data.json": {"hola": 1}}
    previstos = [{"path": p, "sha256": sha256_bytes(serializar_json(o))}
                 for p, o in sorted(payloads.items())]
    rid = calcular_release_id(previstos)
    rdir = tmp_path / "workdir" / "releases" / rid
    reales = escribir_archivos_release(rdir, payloads)
    manifest = empaquetar(
        workdir=tmp_path / "workdir", conceptos=0, areas=0, relaciones=0,
        journey_records=0, evidencias=0, chunks=0,
        archivos=reales, release_dir=rdir)
    # content_hash: completo, estable (sin fecha) y sufijo del release_id.
    assert manifest["content_hash"] == calcular_content_hash(reales)
    assert len(manifest["content_hash"]) == 64
    assert manifest["release_id"] == rid
    assert rid.endswith(manifest["content_hash"][:8])
    # Mismo contenido en otro orden de archivos => mismo content_hash.
    manifest2 = empaquetar(
        workdir=tmp_path / "workdir", conceptos=0, areas=0, relaciones=0,
        journey_records=0, evidencias=0, chunks=0,
        archivos=list(reversed(reales)))
    assert manifest2["content_hash"] == manifest["content_hash"]
    # El release sigue cargando con el campo nuevo en el manifest.
    guardar_manifest(tmp_path / "workdir", manifest)
    rel = cargar_release(rid, rdir)
    assert rel.manifest["content_hash"] == manifest["content_hash"]


def test_validar_compatibilidad():
    assert validar_compatibilidad("r1", "r1") is True
    assert validar_compatibilidad("r1", "r2") is False


def test_listar_releases():
    with tempfile.TemporaryDirectory() as tmp:
        _crear_release(Path(tmp), "rel-001")
        _crear_release(Path(tmp), "rel-002")
        releases = listar_releases(Path(tmp))
        assert "rel-001" in releases
        assert "rel-002" in releases
