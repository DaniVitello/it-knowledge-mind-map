# -*- coding: utf-8 -*-
"""Publish, compare and build releases end to end, without touching the real vault."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ikm.content import cli
from ikm.content.link_suggestions import load, review, suggest
from ikm.content.publish_config import PublishConfig
from ikm.content.release_build import release_build
from ikm.content.release_ops import (
    PUBLISHED_DIR, PublishBlockedError, differences, write_release, read_release, publish,
)
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import vault_tree_hash
from ikm.tests.test_enrich import _link, _release, _uid

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vault"


def _build_payloads(relations, n=3):
    p = _release([(i, f"Concepto {i}", "backend", None, None) for i in range(1, n + 1)], relations)
    p["release.json"]["counts"].update({"concepts": n, "areas": 1, "chunks": len(p["chunks.json"])})
    return p


COMPLETE = [_link(1, 2, "Uno usa dos."), _link(2, 3, "Dos usa tres.")]


@pytest.fixture()
def two_releases(tmp_path):
    good = write_release(_build_payloads(COMPLETE), tmp_path / "w", "h")
    worse = write_release(_build_payloads(COMPLETE[:1]), tmp_path / "w", "h")
    d = tmp_path / "w" / "releases"
    return d / good["release_id"], d / worse["release_id"], tmp_path / "sitio"


def test_publish_blocks_a_worse_map_and_does_not_touch_what_is_published(two_releases):
    good, worse, site = two_releases
    publish(good, site)
    with pytest.raises(PublishBlockedError) as e:
        publish(worse, site)
    assert "aislados: 0 -> 1" in e.value.detail["motivos"]
    assert read_release(site)[0]["release_id"] == good.name
    publish(worse, site, allow_regression=True)
    assert read_release(site)[0]["release_id"] == worse.name


def test_publish_removes_only_the_files_of_the_previous_release(tmp_path, two_releases):
    good, _worse, site = two_releases
    large = write_release(_build_payloads([*COMPLETE, _link(3, 4, "x")], 4), tmp_path / "w", "h")
    publish(tmp_path / "w" / "releases" / large["release_id"], site)
    (site / "ajeno.txt").write_text("no tocar", encoding="utf-8")
    publish(good, site, allow_regression=True)
    assert not (site / f"concepts/{_uid(4)}.json").exists() and (site / "ajeno.txt").exists()


def test_a_tampered_release_is_not_published(two_releases):
    good, _worse, site = two_releases
    (good / "relations.json").write_text("[]", encoding="utf-8")
    with pytest.raises(AbortStage):
        publish(good, site)
    assert not site.exists()


def test_differences_names_what_changed():
    d = differences(_build_payloads(COMPLETE), _build_payloads(COMPLETE[:1]))
    assert d["relaciones_quitadas"] == ["Concepto 2 — Concepto 3"] and d["relaciones_nuevas"] == []
    assert d["regresiones"]


def test_suggest_and_review(tmp_path):
    path = tmp_path / "links.yml"
    p = _build_payloads([])
    for i, t in ((1, "handshake paquetes orden"), (2, "handshake paquetes orden rapido"), (3, "colores tipografia")):
        p[f"concepts/{_uid(i)}.json"]["sections"]["objetivo"] = t
    (s,) = suggest(p, [], minimum=0.1)
    assert (s["source"], s["target"], s["status"]) == ("backend/Concepto 1", "backend/Concepto 2", "pending")
    with pytest.raises(AbortStage):
        review(path, s["source"], s["target"], "approved")
    review(path, s["source"], s["target"], "rejected")
    assert suggest(p, load(path), minimum=0.1) == []


def test_build_from_a_vault_without_modifying_it(tmp_path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE, vault)
    before = vault_tree_hash(vault)
    curated = tmp_path / "curado"
    curated.mkdir()
    m = release_build(PublishConfig(vault_root=str(vault)), tmp_path / "w", curated)
    assert vault_tree_hash(vault) == before
    manifest, p = read_release(tmp_path / "w" / "releases" / m["release_id"])
    assert manifest["counts"]["concepts"] == len(p["release.json"]["concepts"]) > 0
    assert manifest["counts"]["relations"] == len(p["relations.json"]) == len(p["graph.json"]["edges"]) > 0


def test_cli_enriches_and_compares_without_publishing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "WORKDIR", tmp_path)
    before = (PUBLISHED_DIR / "manifest.json").read_bytes()
    assert cli.main(["release", "enrich"]) == 0
    assert cli.main(["release", "diff"]) == 0
    assert "relaciones" in capsys.readouterr().out
    assert (PUBLISHED_DIR / "manifest.json").read_bytes() == before
    rid = json.loads((tmp_path / "releases" / "latest.json").read_text(encoding="utf-8"))["release_id"]
    _m, p = read_release(tmp_path / "releases" / rid)
    assert all(r["explanation"] is None or "[[" not in r["explanation"]["text"] for r in p["relations.json"])
