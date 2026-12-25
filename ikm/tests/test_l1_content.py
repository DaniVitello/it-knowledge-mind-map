# -*- coding: utf-8 -*-
"""Tests of layer L1 (C0 inventory + C1 parsing).

Acceptance criteria (design 22.2 KB):
* every concept in the release comes from a note in the inventory;
* the vault does not change (hashes);
* verification marks recorded per section;
* WikiLinks with position and sentence.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ikm.content.inventory import build_inventory
from ikm.content.parse import parse_vault, _canonical_section, _find_zones
from ikm.content.publish_config import PublishConfig, ALWAYS_EXCLUDED_ZONES
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import vault_tree_hash

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "vault"


@pytest.fixture()
def cfg():
    return PublishConfig(vault_root=str(FIX), include=["**/*.md"],
                         exclude=["**/00 - *ndice*.md", "**/00 - *Index*.md"])


# --- C0 ----------------------------------------------------------------------

def test_c0_inventories_and_classifies_as_private(cfg):
    inv = build_inventory(cfg)
    assert inv.summary.total == 6
    assert inv.summary.por_tipo == {"markdown": 6}
    assert inv.summary.por_clasificacion == {"private": 6}
    assert all(i.clasificacion == "private" for i in inv.items)


def test_c0_does_not_modify_the_vault(cfg):
    before = vault_tree_hash(cfg.vault_root)
    build_inventory(cfg)
    assert vault_tree_hash(cfg.vault_root) == before


def test_c0_detects_signals(cfg):
    inv = build_inventory(cfg)
    gamma = next(i for i in inv.items if "Gamma" in i.hash_de_ruta or i.id_temporal)
    by_file = {i.sha256: i for i in inv.items}
    # locate Gamma by its content
    kinds = set()
    for i in inv.items:
        kinds |= {s.kind for s in i.signals}
    assert "secret_pattern" in kinds      # AKIA...
    assert "email" in kinds
    assert "absolute_path" in kinds
    assert "private_url" in kinds


def test_c0_excludes_indexes(cfg):
    inv = build_inventory(cfg)
    assert inv.summary.total == 6     # 7 notes - 2 indexes


def test_c0_invalid_config():
    with pytest.raises(AbortStage):
        PublishConfig.load("/ruta/que/no/existe.yml")


# --- C1 ----------------------------------------------------------------------

def test_c1_parses_a_complete_note(cfg):
    note = FIX / "01 - Area A" / "01 - Alpha.md"
    parsed = parse_vault([(note, "t1")], cfg)[0]
    assert parsed.titulo == "Alpha"
    assert parsed.sections.objetivo.startswith("Entender Alpha")
    assert parsed.sections.ejemplo_minimo is not None
    assert parsed.sections_missing == []


def test_c1_reports_missing_sections(cfg):
    note = FIX / "01 - Area A" / "02 - Beta.md"
    parsed = parse_vault([(note, "t2")], cfg)[0]
    assert parsed.sections_missing == list(PublishConfig().secciones_contrato)
    assert parsed.sections.objetivo is None


def test_c1_title_variants(cfg):
    assert _canonical_section("Ideas clave") == "ideas_clave"
    assert _canonical_section("Como funciona") == "como_funciona"
    assert _canonical_section("Ejemplo minimo") == "ejemplo_minimo"
    assert _canonical_section("Preguntas de repaso") == "preguntas_repaso"
    assert _canonical_section("Esto no es una seccion") is None


def test_c1_wikilinks_with_sentence_and_exclusions(cfg):
    note = FIX / "01 - Area A" / "01 - Alpha.md"
    parsed = parse_vault([(note, "t3")], cfg)[0]
    targets = {w.destino_textual for w in parsed.wikilinks}
    # includes those in Relacionados and those in the AI block
    assert any("02 - Beta" in d for d in targets)
    assert any("CANARY" in d for d in targets)
    # excludes navigation (blockquote, footer) and Mis notas
    for w in parsed.wikilinks:
        assert "Indice" not in w.destino_textual
        assert w.zona != "mis_notas"
        assert w.zona != "navegacion"
        assert w.zona != "pie"
    # the wikilink inside the code block does NOT count
    assert not any("Oculto" in d for d in targets)
    # every wikilink has a sentence
    assert all(w.oracion for w in parsed.wikilinks)


def test_c1_marks_per_section(cfg):
    alpha = parse_vault([(FIX / "01 - Area A" / "01 - Alpha.md", "t4")], cfg)[0]
    assert any(m.kind == "sin_verificar" for m in alpha.marks)
    gamma = parse_vault([(FIX / "01 - Area A" / "03 - Gamma.md", "t5")], cfg)[0]
    assert any(m.kind == "verificar" for m in gamma.marks)


def test_c1_sources(cfg):
    gamma = parse_vault([(FIX / "01 - Area A" / "03 - Gamma.md", "t6")], cfg)[0]
    assert gamma.sources == []  # it only cites a localhost: that is not a source


def test_c1_publishable_and_excluded_zones(cfg):
    note = FIX / "01 - Area A" / "01 - Alpha.md"
    text = note.read_text(encoding="utf-8")
    _, body, _ = __import__("ikm.content.parse", fromlist=["_extract_frontmatter"])._extract_frontmatter(text)
    zones = _find_zones(body, cfg)
    by_kind = {z.kind.value: z for z in zones}
    assert by_kind["bloque_ai"].publicable is True
    assert by_kind["relacionados"].publicable is True
    assert by_kind["mis_notas"].publicable is False
    assert by_kind["navegacion"].publicable is False
    assert "mis_notas" in ALWAYS_EXCLUDED_ZONES


def test_c1_invalid_frontmatter_raises(tmp_path, cfg):
    bad = tmp_path / "mala.md"
    bad.write_text("---\ntitle: [sin cerrar\n---\n# Hola\n", encoding="utf-8")
    with pytest.raises(AbortStage) as ei:
        parse_vault([(bad, "t7")], cfg)
    assert ei.value.cause == "invalid_frontmatter"


def test_c1_unresolvable_title_raises(tmp_path, cfg):
    odd = tmp_path / "rara.md"
    odd.write_text("---\narea: X\n---\n## Que abarca\n- nada\n", encoding="utf-8")
    with pytest.raises(AbortStage) as ei:
        parse_vault([(odd, "t8")], cfg)
    assert ei.value.cause == "unresolvable_title"


def test_c1_round_trip(cfg):
    note = FIX / "01 - Area A" / "01 - Alpha.md"
    parsed = parse_vault([(note, "t9")], cfg)[0]
    round_trip = type(parsed).model_validate(json.loads(parsed.model_dump_json()))
    assert round_trip == parsed


def test_c1_ideas_clave_is_a_canonical_section(cfg):
    note = FIX / "01 - Area A" / "04 - Ideas.md"
    parsed = parse_vault([(note, "t10")], cfg)[0]
    assert parsed.sections.ideas_clave is not None
    assert "Punto" in parsed.sections.ideas_clave
    assert parsed.sections_missing == []


def test_c1_subtitles_do_not_truncate_sections(cfg):
    note = FIX / "01 - Area A" / "04 - Ideas.md"
    parsed = parse_vault([(note, "t11")], cfg)[0]
    # the ## Uso / ## Metricas subtitles stay inside Detalles
    assert "Subtitulo interno" in parsed.sections.detalles
    assert "Otro subtitulo" in parsed.sections.detalles
    # code with a # comment does not open a section
    assert "Variables y tipos" in parsed.sections.ejemplo_minimo
    assert parsed.sections.errores_comunes is not None


def test_c1_canonical_ideas_clave():
    assert _canonical_section("Ideas clave") == "ideas_clave"
    assert _canonical_section("Ideas Clave") == "ideas_clave"
