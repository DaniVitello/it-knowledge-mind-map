# -*- coding: utf-8 -*-
"""Build sobre el vault real. Solo corre donde el vault existe (es privado);
el mismo recorrido con notas de prueba esta en test_release_ops.py."""
from __future__ import annotations

from pathlib import Path

import pytest

from ikm.content.publish_config import PublishConfig
from ikm.content.release_build import release_build


def test_release_build_end_to_end(tmp_path):
    pc = PublishConfig.cargar()
    if not Path(pc.vault_root).is_dir():
        pytest.skip(f"sin vault en {pc.vault_root}")
    manifest = release_build(pc, tmp_path)
    assert manifest["counts"]["concepts"] > 0
    assert manifest["counts"]["relations"] > 0
    assert manifest["counts"]["chunks"] > 0
    assert len(manifest["files"]) > 0
