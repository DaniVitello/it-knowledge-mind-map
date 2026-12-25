# -*- coding: utf-8 -*-
"""Tests of the common pipeline rules (L1.0)."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.content.pipeline import ContentRunner, run_stage, Stage
from ikm.contracts.config import Config


def test_run_stage_cache_hit():
    cfg = Config()
    workdir = Path(tempfile.mkdtemp())
    runner = ContentRunner(workdir, cfg, str(workdir))
    calls = {"n": 0}

    def run():
        calls["n"] += 1
        return {"value": 42}

    def validate(x):
        return x

    e1 = run_stage("C0", {"input": "test"}, cfg, workdir, run, validate, runner.cache)
    assert e1.cache_hit is False
    assert calls["n"] == 1

    e2 = run_stage("C0", {"input": "test"}, cfg, workdir, run, validate, runner.cache)
    assert e2.cache_hit is True
    assert calls["n"] == 1  # it was not run again


def test_run_stage_with_different_input():
    cfg = Config()
    workdir = Path(tempfile.mkdtemp())
    runner = ContentRunner(workdir, cfg, str(workdir))
    calls = {"n": 0}

    def run():
        calls["n"] += 1
        return {"value": calls["n"]}

    def validate(x):
        return x

    e1 = run_stage("C0", {"input": "a"}, cfg, workdir, run, validate, runner.cache)
    e2 = run_stage("C0", {"input": "b"}, cfg, workdir, run, validate, runner.cache)
    assert e1.cache_hit is False
    assert e2.cache_hit is False
    assert calls["n"] == 2


def test_content_runner_save_output():
    cfg = Config()
    workdir = Path(tempfile.mkdtemp())
    runner = ContentRunner(workdir, cfg, str(workdir))
    runner.save_output("test", {"hello": "world"})
    assert (workdir / "test.json").exists()
    import json
    data = json.loads((workdir / "test.json").read_text())
    assert data == {"hello": "world"}


def test_content_runner_record():
    cfg = Config()
    workdir = Path(tempfile.mkdtemp())
    runner = ContentRunner(workdir, cfg, str(workdir))

    def run():
        return {"value": 1}

    def validate(x):
        return x

    stage = run_stage("C0", {"input": "x"}, cfg, workdir, run, validate, runner.cache)
    runner.record(stage)
    assert "C0" in runner.completed_stages()
    assert (workdir / "run.json").exists()


def test_chunk_split_preserves_punctuation_and_line_breaks():
    from ikm.content.derived_data import _split_into_chunks
    text = "Hola, mundo.\n\nSegundo parrafo (con parentesis): ¿que tal?\n"
    chunks = _split_into_chunks(text)
    assert chunks == [text.strip()]


def test_long_chunk_split_overlaps_and_preserves():
    from ikm.content.derived_data import _split_into_chunks
    text = " ".join([f"palabra-{i}." for i in range(900)])
    chunks = _split_into_chunks(text, max_tokens=400, overlap=50)
    assert len(chunks) == 3
    assert chunks[0].startswith("palabra-0.")
    assert chunks[0].endswith("palabra-399.")
    # The second chunk starts in the overlap zone (token 350).
    assert chunks[1].startswith("palabra-350.")
    assert "palabra-899." in chunks[-1]


def test_generate_chunks_accepts_a_pydantic_model():
    from ikm.content.derived_data import generate_chunks
    from ikm.content.schemas import ConceptSections
    concept = {
        "uid": "c_TEST000001",
        "title": "Prueba",
        "area_uid": "area-a",
        "sections": ConceptSections(objetivo="Entender la prueba."),
    }
    chunks = generate_chunks([concept])
    assert len(chunks) == 1
    assert chunks[0]["chunk_id"] == "c_TEST000001#objetivo#0"
    assert "Entender la prueba." in chunks[0]["text"]


def test_stage_to_record():
    stage = Stage("C0", {"v": 1}, "hash123", 0.5, cache_hit=False, warnings=["w1"])
    record = stage.to_record()
    assert record.etapa == "C0"
    assert record.version == 1
    assert record.duracion_s == 0.5
    assert record.warnings == ["w1"]
    assert record.cache_hit is False
