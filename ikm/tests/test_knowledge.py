# -*- coding: utf-8 -*-
"""Knowledge orchestrator: detect gaps, plan, complete and publish."""
from __future__ import annotations

import json

import pytest

from ikm.content import cli
from ikm.content.enrich import enrich
from ikm.content.gaps import compare_knowledge, plan_jobs
from ikm.content.orchestrate import complete
from ikm.content.release_ops import PublishBlockedError, write_release, publish
from ikm.content.sources import extract_sources
from ikm.tests.test_enrich import _release, _uid
from ikm.tests.test_enrich import curated  # noqa: F401 - fixture

REAL = {"url": "https://www.rfc-editor.org/rfc9110", "title": "HTTP Semantics"}


def _build_map(**concept_pages):
    p = _release([(1, "HTTP", "backend", "- **Caché**: HTTP usa caché.\n- **SEO**: depende de HTTP.", None),
                  (2, "Caché", "backend", "- **HTTP**: base.", "HTTP"),
                  (3, "DNS", "networking", "- **SEO**: afecta.\n- **HTTP**: va antes.\n- **Caché**: guarda respuestas.", None)])
    for n in (1, 2, 3):
        f = p[f"concepts/{_uid(n)}.json"]
        f.update({"sources": [REAL["url"]], "sources_detail": [dict(REAL)], "sections_missing": [], "verification_marks": []})
        f.update(concept_pages.get(f"c{n}", {}))
    p["release.json"]["counts"].update({"concepts": 3, "areas": 2, "chunks": len(p["chunks.json"])})
    return p


def test_a_code_example_is_not_a_source():
    md = ("Ver https://developer.mozilla.org/docs/Web/HTTP.\n```bash\ncurl https://api.github.com/x\n```\n"
          "Pedir `https://esm.sh/react`, http://example.com, http://localhost:80/a y http://10.0.0.1/x\n"
          "## Fuentes\n- [RFC [HTTP]](https://www.rfc-editor.org/rfc9110_(v2))\n")
    assert [(f.url, f.title) for f in extract_sources(md)] == [
        ("https://www.rfc-editor.org/rfc9110_(v2)", "RFC [HTTP]"), ("https://developer.mozilla.org/docs/Web/HTTP", None)]


def test_the_release_says_what_each_note_is_missing(curated):  # noqa: F811
    p = _build_map(c1={"sources": ["http://example.com"], "sources_detail": [{"url": "http://example.com", "title": None}]},
              c3={"sections_missing": ["detalles"], "verification_marks": [{"section": "detalles", "kind": "verificar"}]})
    out, _ = enrich(p, curated)
    k = out["knowledge.json"]
    assert k["gaps"] == {_uid(1): ["fuentes"], _uid(3): ["secciones", "sin_verificar"]}
    assert out[f"concepts/{_uid(1)}.json"]["sources"] == [] == out[f"concepts/{_uid(1)}.json"]["sources_detail"]
    assert out[f"concepts/{_uid(2)}.json"]["sources"] == [REAL["url"]]
    assert {a["uid"]: (a["concepts"], a["with_sources"], a["complete"]) for a in k["by_area"]} == {
        "backend": (2, 1, 1), "networking": (1, 1, 0)}
    assert k["missing"] == []
    loose, _ = enrich(_release([(9, "Isla", "backend", None, None)]), curated)
    assert loose["knowledge.json"]["gaps"] == {_uid(9): ["fuentes", "conexiones"]}


def test_the_plan_prioritizes_the_most_serious_and_what_others_need(curated):  # noqa: F811
    without = {"sources": [], "sources_detail": []}
    out, _ = enrich(_build_map(c1=without, c2=without, c3={"sections_missing": ["detalles"]}), curated)
    jobs = plan_jobs(out)
    assert [t["title"] for t in jobs] == ["DNS", "HTTP", "Caché"]
    assert jobs[1] == {"action": "complete", "title": "HTTP", "area": "Backend", "area_uid": "backend",
                           "uid": _uid(1), "reasons": ["fuentes"]}
    assert [t["title"] for t in plan_jobs(out, area="networking")] == ["DNS"]


def test_a_missing_concept_is_created_only_if_someone_approves_it(curated, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(cli, "CURATED_DIR", curated)
    d = curated / "w"
    r = write_release(_build_map(), d, "h")
    monkeypatch.setattr(cli, "PUBLISHED_DIR", d / "releases" / r["release_id"])
    assert cli.main(["knowledge", "status"]) == 0
    assert "SEO" in capsys.readouterr().out
    assert plan_jobs(enrich(_build_map(), curated)[0]) == []
    assert cli.main(["knowledge", "add", "HTTP", "--area", "backend"]) == 1
    assert cli.main(["knowledge", "add", "SEO", "--area", "no-existe"]) == 1
    assert cli.main(["knowledge", "add", "SEO", "--area", "networking", "--idea", "Indexación"]) == 0
    out, _ = enrich(_build_map(), curated)
    assert out["knowledge.json"]["missing"] == [
        {"title": "SEO", "area_uid": "networking", "ideas": ["Indexación"], "mentioned_by": [_uid(1), _uid(3)]}]
    assert plan_jobs(out)[0] == {"action": "create", "title": "SEO", "area": "Networking & Internet",
                               "area_uid": "networking", "reasons": ["falta"], "ideas": ["Indexación"]}
    capsys.readouterr()
    assert cli.main(["knowledge", "reject", "SEO"]) == 0
    capsys.readouterr()
    assert cli.main(["knowledge", "status"]) == 0
    assert "SEO" not in capsys.readouterr().out


JOBS = [{"action": "create", "title": "SEO", "area": "Frontend", "area_uid": "frontend", "reasons": ["falta"], "ideas": ["Indexación"]},
            {"action": "complete", "title": "HTTP", "area": "Backend", "area_uid": "backend", "uid": "c_1", "reasons": ["fuentes"]},
            {"action": "complete", "title": "DNS", "area": "Networking & Internet", "area_uid": "networking", "uid": "c_2", "reasons": ["fuentes"]}]


class V1:
    def __init__(self, **exit_codes):
        self.exit_codes, self.calls = exit_codes, []

    def __call__(self, *args):
        self.calls.append(args)
        key = args[0] if args[0] != "run" else args[args.index("--concept") + 1]
        return self.exit_codes.get(key, 0)


def test_complete_delegates_to_the_pipeline_and_stops_if_it_pauses():
    v1 = V1(HTTP=2)
    r = complete(JOBS, v1)
    assert (r["done"], r["failed"], r["pending"]) == (["SEO"], [], ["HTTP", "DNS"]) and r["paused"]
    assert v1.calls == [("check",), ("add", "SEO", "--area", "Frontend", "--idea", "Indexación"),
                           ("run", "--concept", "SEO", "--area", "Frontend", "--redo"),
                           ("run", "--concept", "HTTP", "--area", "Backend", "--redo")]


def test_complete_continues_after_a_failure_and_separates_what_awaits_review():
    r = complete(JOBS, V1(add=1, HTTP=1, DNS=3))
    assert (r["done"], r["failed"], r["review"], r["paused"]) == (["SEO"], ["HTTP"], ["DNS"], False)


def test_does_not_start_if_the_pipeline_is_not_ready():
    v1 = V1(check=1)
    r = complete(JOBS, v1)
    assert r["paused"] and v1.calls == [("check",)] and len(r["pending"]) == 3


def test_publish_does_not_accept_losing_sources_or_sections(tmp_path, curated):  # noqa: F811
    before, _ = enrich(_build_map(), curated)
    now, _ = enrich(_build_map(c1={"sources": [], "sources_detail": []}, c2={"sections_missing": ["detalles"]}), curated)
    assert len(compare_knowledge(before, now)) == 2 and compare_knowledge(now, before) == []
    # A release from before this measurement has nothing to be compared with.
    assert compare_knowledge({}, now) == []
    a = write_release(before, tmp_path / "w", "h")["release_id"]
    b = write_release(now, tmp_path / "w", "h")["release_id"]
    publish(tmp_path / "w/releases" / a, tmp_path / "sitio")
    with pytest.raises(PublishBlockedError):
        publish(tmp_path / "w/releases" / b, tmp_path / "sitio")


def test_knowledge_run_completes_rebuilds_and_publishes(tmp_path, curated, monkeypatch, capsys):  # noqa: F811
    before = _build_map(c1={"sources": [], "sources_detail": []})
    r = write_release(enrich(before, curated)[0], tmp_path / "w", "h")
    site = tmp_path / "sitio"
    publish(tmp_path / "w/releases" / r["release_id"], site)
    monkeypatch.setattr(cli, "PUBLISHED_DIR", site)
    monkeypatch.setattr(cli, "CURATED_DIR", curated)
    monkeypatch.setattr(cli, "WORKDIR", tmp_path / "w")
    v1 = V1()
    monkeypatch.setattr(cli, "v1_runner", lambda vault: v1)
    monkeypatch.setattr(cli, "release_build", lambda workdir: write_release(enrich(_build_map(), curated)[0], workdir, "h2"))

    monkeypatch.setenv("IKM_VAULT_ROOT", str(tmp_path / "no-existe"))
    assert cli.main(["knowledge", "run"]) == 1 and v1.calls == []
    assert "IKM_VAULT_ROOT" in "".join(capsys.readouterr())

    monkeypatch.setenv("IKM_VAULT_ROOT", str(tmp_path))
    assert cli.main(["knowledge", "run"]) == 0
    assert json.loads((site / "knowledge.json").read_text(encoding="utf-8"))["gaps"]
    assert cli.main(["knowledge", "run", "--publish"]) == 0
    assert _uid(1) not in json.loads((site / "knowledge.json").read_text(encoding="utf-8"))["gaps"]
