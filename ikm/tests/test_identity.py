# -*- coding: utf-8 -*-
"""Tests of C2 — Stable identity."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.content.identity import assign_uids, detect_rename
from ikm.content.schemas import ParsedConcept


def _make_parsed(note_id, path, title, content_hash="abc123"):
    return ParsedConcept(
        note_id=note_id,
        ruta=path,
        titulo=title,
        content_hash=content_hash,
    )


def test_assign_uids_to_new_concepts():
    with tempfile.TemporaryDirectory() as tmp:
        registry = Path(tmp) / "registry.yml"
        parsed = [
            _make_parsed("n1", "/vault/a.md", "Alpha", "hash1"),
            _make_parsed("n2", "/vault/b.md", "Beta", "hash2"),
        ]
        result = assign_uids(parsed, registry)
        assert len(result) == 2
        assert len(set(r.uid for r in result)) == 2
        assert all(r.uid.startswith("c_") for r in result)
        assert registry.exists()


def test_assign_uids_reuses_by_path():
    with tempfile.TemporaryDirectory() as tmp:
        registry = Path(tmp) / "registry.yml"
        # First run
        parsed1 = [_make_parsed("n1", "/vault/a.md", "Alpha", "hash1")]
        r1 = assign_uids(parsed1, registry)
        uid1 = r1[0].uid
        # Second run (same path)
        parsed2 = [_make_parsed("n1", "/vault/a.md", "Alpha", "hash1")]
        r2 = assign_uids(parsed2, registry)
        assert r2[0].uid == uid1


def test_assign_uids_detects_rename():
    with tempfile.TemporaryDirectory() as tmp:
        registry = Path(tmp) / "registry.yml"
        parsed1 = [_make_parsed("n1", "/vault/a.md", "Alpha", "hash1")]
        r1 = assign_uids(parsed1, registry)
        uid1 = r1[0].uid
        # Rename: new path, same hash
        parsed2 = [_make_parsed("n2", "/vault/renamed.md", "Alpha", "hash1")]
        r2 = assign_uids(parsed2, registry)
        assert r2[0].uid == uid1


def test_detect_rename():
    old = {"ruta": "/vault/a.md", "content_hash": "h1", "titulo": "Alpha"}
    new = _make_parsed("n1", "/vault/a.md", "Alpha", "h1")
    assert detect_rename(old, new) is True

    old2 = {"ruta": "/vault/a.md", "content_hash": "h1", "titulo": "Alpha"}
    new2 = _make_parsed("n2", "/vault/b.md", "Beta", "h2")
    assert detect_rename(old2, new2) is False
