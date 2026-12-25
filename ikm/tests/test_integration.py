# -*- coding: utf-8 -*-
"""Build over the real vault. Only runs where the vault exists (it is private);
the same path with test notes is in test_release_ops.py.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from ikm.content.publish_config import PublishConfig
from ikm.content.release_build import release_build


def test_release_build_end_to_end(tmp_path):
    pc = PublishConfig.load()
    if not Path(pc.vault_root).is_dir():
        pytest.skip(f"sin vault en {pc.vault_root}")
    manifest = release_build(pc, tmp_path)
    assert manifest["counts"]["concepts"] > 0
    assert manifest["counts"]["relations"] > 0
    assert manifest["counts"]["chunks"] > 0
    assert len(manifest["files"]) > 0
