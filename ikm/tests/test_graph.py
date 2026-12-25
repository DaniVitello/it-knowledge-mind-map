# -*- coding: utf-8 -*-
"""Tests de C3 â€” Grafo."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.content.graph import resolve_links, _normalize_name
from ikm.content.schemas import ParsedConcept, WikiLink
from ikm.content.identity import assign_uids


def _make_parsed(note_id, path, title, wikilinks=None):
    pc = ParsedConcept(
        note_id=note_id,
        ruta=path,
        titulo=title,
        content_hash="hash_" + note_id,
        wikilinks=wikilinks or [],
    )
    return pc


def test_normalizar_nombre():
    assert _normalize_name("01 - Programming Fundamentals.md") == "programming fundamentals"
    assert _normalize_name("HTTP") == "http"
    assert _normalize_name("03 - IPv4 - IPv6.md") == "ipv4 - ipv6"


def test_resolver_links_basico():
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "reg.yml"
        parsed = [
            _make_parsed("n1", "/vault/a.md", "Alpha", [
                WikiLink(destino_textual="Beta", seccion="Relacionados", oracion="usa Beta", offset=0, zona="relacionados"),
            ]),
            _make_parsed("n2", "/vault/b.md", "Beta", []),
        ]
        concepts = assign_uids(parsed, record)
        rels, broken = resolve_links(parsed, concepts, {})
        assert len(rels) == 1
        assert rels[0].source_uid != rels[0].target_uid
        assert len(broken) == 0


def test_resolver_links_roto():
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "reg.yml"
        parsed = [
            _make_parsed("n1", "/vault/a.md", "Alpha", [
                WikiLink(destino_textual="NoExiste", seccion="Relacionados", oracion="link roto", offset=0, zona="relacionados"),
            ]),
        ]
        concepts = assign_uids(parsed, record)
        rels, broken = resolve_links(parsed, concepts, {})
        assert len(rels) == 0
        assert len(broken) == 1
        assert broken[0] == "NoExiste"


def test_resolver_links_self_link_ignorado():
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "reg.yml"
        parsed = [
            _make_parsed("n1", "/vault/a.md", "Alpha", [
                WikiLink(destino_textual="Alpha", seccion="Relacionados", oracion="self", offset=0, zona="relacionados"),
            ]),
        ]
        concepts = assign_uids(parsed, record)
        rels, broken = resolve_links(parsed, concepts, {})
        assert len(rels) == 0


def test_cross_area():
    with tempfile.TemporaryDirectory() as tmp:
        record = Path(tmp) / "reg.yml"
        parsed = [
            _make_parsed("n1", "/vault/a.md", "Alpha", [
                WikiLink(destino_textual="Beta", seccion="Relacionados", oracion="usa Beta", offset=0, zona="relacionados"),
            ]),
            _make_parsed("n2", "/vault/b.md", "Beta", []),
        ]
        # Set area in frontmatter
        parsed[0].frontmatter = {"area": "Frontend"}
        parsed[1].frontmatter = {"area": "Backend"}
        concepts = assign_uids(parsed, record)
        rels, broken = resolve_links(parsed, concepts, {})
        assert len(rels) == 1
        assert rels[0].cross_area is True
