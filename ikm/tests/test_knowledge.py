# -*- coding: utf-8 -*-
"""Orquestador de conocimiento: detectar huecos, planear, completar y publicar."""
from __future__ import annotations

import json

import pytest

from ikm.content import cli
from ikm.content.enrich import enriquecer
from ikm.content.gaps import comparar_conocimiento, planear
from ikm.content.orchestrate import completar
from ikm.content.release_ops import PublishBlockedError, escribir_release, publicar
from ikm.content.sources import fuentes_de
from ikm.tests.test_enrich import _release, _uid
from ikm.tests.test_enrich import curado  # noqa: F401 - fixture

REAL = {"url": "https://www.rfc-editor.org/rfc9110", "title": "HTTP Semantics"}


def _mapa(**fichas):
    p = _release([(1, "HTTP", "backend", "- **Caché**: HTTP usa caché.\n- **SEO**: depende de HTTP.", None),
                  (2, "Caché", "backend", "- **HTTP**: base.", "HTTP"),
                  (3, "DNS", "networking", "- **SEO**: afecta.\n- **HTTP**: va antes.\n- **Caché**: guarda respuestas.", None)])
    for n in (1, 2, 3):
        f = p[f"concepts/{_uid(n)}.json"]
        f.update({"sources": [REAL["url"]], "sources_detail": [dict(REAL)], "sections_missing": [], "verification_marks": []})
        f.update(fichas.get(f"c{n}", {}))
    p["release.json"]["counts"].update({"concepts": 3, "areas": 2, "chunks": len(p["chunks.json"])})
    return p


def test_un_ejemplo_de_codigo_no_es_una_fuente():
    md = ("Ver https://developer.mozilla.org/docs/Web/HTTP.\n```bash\ncurl https://api.github.com/x\n```\n"
          "Pedir `https://esm.sh/react`, http://example.com, http://localhost:80/a y http://10.0.0.1/x\n"
          "## Fuentes\n- [RFC [HTTP]](https://www.rfc-editor.org/rfc9110_(v2))\n")
    assert [(f.url, f.title) for f in fuentes_de(md)] == [
        ("https://www.rfc-editor.org/rfc9110_(v2)", "RFC [HTTP]"), ("https://developer.mozilla.org/docs/Web/HTTP", None)]


def test_el_release_dice_que_le_falta_a_cada_nota(curado):  # noqa: F811
    p = _mapa(c1={"sources": ["http://example.com"], "sources_detail": [{"url": "http://example.com", "title": None}]},
              c3={"sections_missing": ["detalles"], "verification_marks": [{"section": "detalles", "kind": "verificar"}]})
    out, _ = enriquecer(p, curado)
    k = out["knowledge.json"]
    assert k["gaps"] == {_uid(1): ["fuentes"], _uid(3): ["secciones", "sin_verificar"]}
    assert out[f"concepts/{_uid(1)}.json"]["sources"] == [] == out[f"concepts/{_uid(1)}.json"]["sources_detail"]
    assert out[f"concepts/{_uid(2)}.json"]["sources"] == [REAL["url"]]
    assert {a["uid"]: (a["concepts"], a["with_sources"], a["complete"]) for a in k["by_area"]} == {
        "backend": (2, 1, 1), "networking": (1, 1, 0)}
    assert k["missing"] == []
    suelta, _ = enriquecer(_release([(9, "Isla", "backend", None, None)]), curado)
    assert suelta["knowledge.json"]["gaps"] == {_uid(9): ["fuentes", "conexiones"]}


def test_el_plan_prioriza_lo_mas_grave_y_lo_que_otros_necesitan(curado):  # noqa: F811
    sin = {"sources": [], "sources_detail": []}
    out, _ = enriquecer(_mapa(c1=sin, c2=sin, c3={"sections_missing": ["detalles"]}), curado)
    trabajos = planear(out)
    assert [t["title"] for t in trabajos] == ["DNS", "HTTP", "Caché"]
    assert trabajos[1] == {"action": "complete", "title": "HTTP", "area": "Backend", "area_uid": "backend",
                           "uid": _uid(1), "reasons": ["fuentes"]}
    assert [t["title"] for t in planear(out, area="networking")] == ["DNS"]


def test_un_concepto_que_falta_se_crea_solo_si_alguien_lo_aprueba(curado, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(cli, "CURATED_DIR", curado)
    d = curado / "w"
    r = escribir_release(_mapa(), d, "h")
    monkeypatch.setattr(cli, "PUBLICADO", d / "releases" / r["release_id"])
    assert cli.main(["knowledge", "status"]) == 0
    assert "SEO" in capsys.readouterr().out
    assert planear(enriquecer(_mapa(), curado)[0]) == []
    assert cli.main(["knowledge", "add", "HTTP", "--area", "backend"]) == 1
    assert cli.main(["knowledge", "add", "SEO", "--area", "no-existe"]) == 1
    assert cli.main(["knowledge", "add", "SEO", "--area", "networking", "--idea", "Indexación"]) == 0
    out, _ = enriquecer(_mapa(), curado)
    assert out["knowledge.json"]["missing"] == [
        {"title": "SEO", "area_uid": "networking", "ideas": ["Indexación"], "mentioned_by": [_uid(1), _uid(3)]}]
    assert planear(out)[0] == {"action": "create", "title": "SEO", "area": "Networking & Internet",
                               "area_uid": "networking", "reasons": ["falta"], "ideas": ["Indexación"]}
    capsys.readouterr()
    assert cli.main(["knowledge", "reject", "SEO"]) == 0
    capsys.readouterr()
    assert cli.main(["knowledge", "status"]) == 0
    assert "SEO" not in capsys.readouterr().out


TRABAJOS = [{"action": "create", "title": "SEO", "area": "Frontend", "area_uid": "frontend", "reasons": ["falta"], "ideas": ["Indexación"]},
            {"action": "complete", "title": "HTTP", "area": "Backend", "area_uid": "backend", "uid": "c_1", "reasons": ["fuentes"]},
            {"action": "complete", "title": "DNS", "area": "Networking & Internet", "area_uid": "networking", "uid": "c_2", "reasons": ["fuentes"]}]


class V1:
    def __init__(self, **codigos):
        self.codigos, self.llamadas = codigos, []

    def __call__(self, *args):
        self.llamadas.append(args)
        clave = args[0] if args[0] != "run" else args[args.index("--concept") + 1]
        return self.codigos.get(clave, 0)


def test_completar_delega_en_el_pipeline_y_frena_si_queda_en_pausa():
    v1 = V1(HTTP=2)
    r = completar(TRABAJOS, v1)
    assert (r["done"], r["failed"], r["pending"]) == (["SEO"], [], ["HTTP", "DNS"]) and r["paused"]
    assert v1.llamadas == [("check",), ("add", "SEO", "--area", "Frontend", "--idea", "Indexación"),
                           ("run", "--concept", "SEO", "--area", "Frontend", "--redo"),
                           ("run", "--concept", "HTTP", "--area", "Backend", "--redo")]


def test_completar_sigue_ante_un_fallo_y_separa_lo_que_espera_revision():
    r = completar(TRABAJOS, V1(add=1, HTTP=1, DNS=3))
    assert (r["done"], r["failed"], r["review"], r["paused"]) == (["SEO"], ["HTTP"], ["DNS"], False)


def test_si_el_pipeline_no_esta_listo_no_empieza():
    v1 = V1(check=1)
    r = completar(TRABAJOS, v1)
    assert r["paused"] and v1.llamadas == [("check",)] and len(r["pending"]) == 3


def test_publicar_no_acepta_perder_fuentes_ni_secciones(tmp_path, curado):  # noqa: F811
    antes, _ = enriquecer(_mapa(), curado)
    ahora, _ = enriquecer(_mapa(c1={"sources": [], "sources_detail": []}, c2={"sections_missing": ["detalles"]}), curado)
    assert len(comparar_conocimiento(antes, ahora)) == 2 and comparar_conocimiento(ahora, antes) == []
    # Un release anterior a esta medicion no tiene con que compararse.
    assert comparar_conocimiento({}, ahora) == []
    a = escribir_release(antes, tmp_path / "w", "h")["release_id"]
    b = escribir_release(ahora, tmp_path / "w", "h")["release_id"]
    publicar(tmp_path / "w/releases" / a, tmp_path / "sitio")
    with pytest.raises(PublishBlockedError):
        publicar(tmp_path / "w/releases" / b, tmp_path / "sitio")


def test_knowledge_run_completa_reconstruye_y_publica(tmp_path, curado, monkeypatch, capsys):  # noqa: F811
    antes = _mapa(c1={"sources": [], "sources_detail": []})
    r = escribir_release(enriquecer(antes, curado)[0], tmp_path / "w", "h")
    sitio = tmp_path / "sitio"
    publicar(tmp_path / "w/releases" / r["release_id"], sitio)
    monkeypatch.setattr(cli, "PUBLICADO", sitio)
    monkeypatch.setattr(cli, "CURATED_DIR", curado)
    monkeypatch.setattr(cli, "WORKDIR", tmp_path / "w")
    v1 = V1()
    monkeypatch.setattr(cli, "correr_v1", lambda vault: v1)
    monkeypatch.setattr(cli, "release_build", lambda workdir: escribir_release(enriquecer(_mapa(), curado)[0], workdir, "h2"))

    monkeypatch.setenv("IKM_VAULT_ROOT", str(tmp_path / "no-existe"))
    assert cli.main(["knowledge", "run"]) == 1 and v1.llamadas == []
    assert "IKM_VAULT_ROOT" in "".join(capsys.readouterr())

    monkeypatch.setenv("IKM_VAULT_ROOT", str(tmp_path))
    assert cli.main(["knowledge", "run"]) == 0
    assert json.loads((sitio / "knowledge.json").read_text(encoding="utf-8"))["gaps"]
    assert cli.main(["knowledge", "run", "--publish"]) == 0
    assert _uid(1) not in json.loads((sitio / "knowledge.json").read_text(encoding="utf-8"))["gaps"]
