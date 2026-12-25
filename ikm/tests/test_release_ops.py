# -*- coding: utf-8 -*-
"""Publicar, comparar y construir releases de punta a punta, sin tocar el vault real."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from ikm.content import cli
from ikm.content.link_suggestions import cargar, revisar, sugerir
from ikm.content.publish_config import PublishConfig
from ikm.content.release_build import release_build
from ikm.content.release_ops import (
    PUBLICADO, PublishBlockedError, diferencias, escribir_release, leer_release, publicar,
)
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import hash_arbol_vault
from ikm.tests.test_enrich import _link, _release, _uid

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "vault"


def _armar(relaciones, n=3):
    p = _release([(i, f"Concepto {i}", "backend", None, None) for i in range(1, n + 1)], relaciones)
    p["release.json"]["counts"].update({"concepts": n, "areas": 1, "chunks": len(p["chunks.json"])})
    return p


COMPLETO = [_link(1, 2, "Uno usa dos."), _link(2, 3, "Dos usa tres.")]


@pytest.fixture()
def dos(tmp_path):
    bueno = escribir_release(_armar(COMPLETO), tmp_path / "w", "h")
    peor = escribir_release(_armar(COMPLETO[:1]), tmp_path / "w", "h")
    d = tmp_path / "w" / "releases"
    return d / bueno["release_id"], d / peor["release_id"], tmp_path / "sitio"


def test_publicar_bloquea_un_mapa_peor_y_no_toca_lo_publicado(dos):
    bueno, peor, sitio = dos
    publicar(bueno, sitio)
    with pytest.raises(PublishBlockedError) as e:
        publicar(peor, sitio)
    assert "aislados: 0 -> 1" in e.value.detalle["motivos"]
    assert leer_release(sitio)[0]["release_id"] == bueno.name
    publicar(peor, sitio, permitir_regresion=True)
    assert leer_release(sitio)[0]["release_id"] == peor.name


def test_publicar_quita_solo_los_archivos_del_release_anterior(tmp_path, dos):
    bueno, _peor, sitio = dos
    grande = escribir_release(_armar([*COMPLETO, _link(3, 4, "x")], 4), tmp_path / "w", "h")
    publicar(tmp_path / "w" / "releases" / grande["release_id"], sitio)
    (sitio / "ajeno.txt").write_text("no tocar", encoding="utf-8")
    publicar(bueno, sitio, permitir_regresion=True)
    assert not (sitio / f"concepts/{_uid(4)}.json").exists() and (sitio / "ajeno.txt").exists()


def test_no_se_publica_un_release_alterado(dos):
    bueno, _peor, sitio = dos
    (bueno / "relations.json").write_text("[]", encoding="utf-8")
    with pytest.raises(AbortStage):
        publicar(bueno, sitio)
    assert not sitio.exists()


def test_diferencias_nombra_lo_que_cambio():
    d = diferencias(_armar(COMPLETO), _armar(COMPLETO[:1]))
    assert d["relaciones_quitadas"] == ["Concepto 2 — Concepto 3"] and d["relaciones_nuevas"] == []
    assert d["regresiones"]


def test_sugerir_y_revisar(tmp_path):
    ruta = tmp_path / "links.yml"
    p = _armar([])
    for i, t in ((1, "handshake paquetes orden"), (2, "handshake paquetes orden rapido"), (3, "colores tipografia")):
        p[f"concepts/{_uid(i)}.json"]["sections"]["objetivo"] = t
    (s,) = sugerir(p, [], minimo=0.1)
    assert (s["source"], s["target"], s["status"]) == ("backend/Concepto 1", "backend/Concepto 2", "pending")
    with pytest.raises(AbortStage):
        revisar(ruta, s["source"], s["target"], "approved")
    revisar(ruta, s["source"], s["target"], "rejected")
    assert sugerir(p, cargar(ruta), minimo=0.1) == []


def test_build_desde_un_vault_sin_modificarlo(tmp_path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE, vault)
    antes = hash_arbol_vault(vault)
    curado = tmp_path / "curado"
    curado.mkdir()
    m = release_build(PublishConfig(vault_root=str(vault)), tmp_path / "w", curado)
    assert hash_arbol_vault(vault) == antes
    manifest, p = leer_release(tmp_path / "w" / "releases" / m["release_id"])
    assert manifest["counts"]["concepts"] == len(p["release.json"]["concepts"]) > 0
    assert manifest["counts"]["relations"] == len(p["relations.json"]) == len(p["graph.json"]["edges"]) > 0


def test_cli_enriquece_y_compara_sin_publicar(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "WORKDIR", tmp_path)
    antes = (PUBLICADO / "manifest.json").read_bytes()
    assert cli.main(["release", "enrich"]) == 0
    assert cli.main(["release", "diff"]) == 0
    assert "relaciones" in capsys.readouterr().out
    assert (PUBLICADO / "manifest.json").read_bytes() == antes
    rid = json.loads((tmp_path / "releases" / "latest.json").read_text(encoding="utf-8"))["release_id"]
    _m, p = leer_release(tmp_path / "releases" / rid)
    assert all(r["explanation"] is None or "[[" not in r["explanation"]["text"] for r in p["relations.json"])
