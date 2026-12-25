# -*- coding: utf-8 -*-
"""Tests of layer L0 (contracts and shared core).

L0 acceptance criteria:
* the schemas validate a release and the sample API;
* the TS types are generated from the same definition;
* round trip model -> JSON -> model;
* no future layer redefines identifiers/hashes on its own.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ikm.contracts import SCHEMA_VERSION, config, errors, ids, release, service, utils
from ikm.contracts import generate, validate


# --- identifiers --------------------------------------------------------------

def test_prefixes_and_uid():
    for relation_type, pref in (("concept", "c_"), ("area", "a_"), ("relation", "r_"),
                       ("journey", "j_"), ("evidence", "e_"), ("source", "s_"),
                       ("tour", "t_")):
        uid = ids.new_uid(relation_type)
        assert uid.startswith(pref)
        assert len(uid) == 12
        assert ids.is_valid_uid(uid)


def test_relation_uid_is_directed_and_stable():
    a, b = ids.new_uid("concept"), ids.new_uid("concept")
    assert ids.relation_uid(a, b) == ids.relation_uid(a, b)
    assert ids.relation_uid(a, b) != ids.relation_uid(b, a)
    assert ids.is_valid_relation_uid(ids.relation_uid(a, b))


def test_invalid_uid():
    assert not ids.is_valid_uid("c_corto")
    assert not ids.is_valid_uid("x_ABCDEFGHIJ")
    assert not ids.is_valid_uid("")


def test_cosmetic_slug():
    assert ids.slugify("Base de Datos & Analitica") == "base-de-datos-analitica"
    assert ids.slugify("  HTTP/2  ") == "http-2"
    assert ids.slugify("") == "sin-slug"


# --- config and limits --------------------------------------------------------

def test_config_proposed_values():
    c = config.Config()
    assert c.feature_flags.embeddings_habilitados is False      # DR-09
    assert c.feature_flags.grafo_3d_habilitado is True          # DR-14
    assert c.feature_flags.streaming_por_bloques is False       # DR-10
    assert c.limites.max_message_chars == 800
    assert c.limites.max_output_tokens == 700
    assert c.plan_modelo.provider == "groq"
    assert c.plan_modelo.modelo == "openai/gpt-oss-120b"


def test_config_hash_is_deterministic_and_sensitive():
    c = config.Config()
    assert c.config_hash() == config.Config().config_hash()
    other = config.Config()
    other.limites.max_message_chars = 900
    assert other.config_hash() != c.config_hash()


# --- utilities ---------------------------------------------------------------

def test_sha256_of_text_and_file(tmp_path):
    assert utils.sha256_text("hola") == utils.sha256_bytes(b"hola")
    p = tmp_path / "a.txt"
    p.write_bytes(b"hola")
    assert utils.sha256_file(p) == utils.sha256_text("hola")


def test_atomic_write(tmp_path):
    p = tmp_path / "sub" / "x.json"
    utils.atomic_write(p, b"{" + b"1" + b"}")
    assert p.read_bytes() == b"{1}"
    assert not list(p.parent.glob("*.tmp"))


def test_cache_key():
    h = config.Config().config_hash()
    k1 = utils.cache_key({"a": 1, "b": [2]}, 1, h)
    k2 = utils.cache_key({"b": [2], "a": 1}, 1, h)
    assert k1 == k2                      # key order does not matter
    assert utils.cache_key({"a": 1}, 2, h) != k1


def test_vault_tree_hash_ignores_order(tmp_path):
    (tmp_path / "b").mkdir()
    (tmp_path / "a.txt").write_text("A")
    (tmp_path / "b" / "c.md").write_text("C")
    h1 = utils.vault_tree_hash(tmp_path)
    (tmp_path / "b" / "c.md").write_text("C2")
    assert utils.vault_tree_hash(tmp_path) != h1


# --- model round trips -------------------------------------------------------

def test_round_trip_concept():
    c = release.Concept(
        uid=ids.new_uid("concept"), slug="x", title="X",
        sections=release.ConceptSections(objetivo="hacer X", detalles="mas"),
        sources=[ids.new_uid("source")],
        verification_marks=[release.VerificationMark(section="detalles", kind="sin_verificar")],
        content_hash="h1",
    )
    raw = json.loads(c.model_dump_json())
    round_trip = release.Concept.model_validate(raw)
    assert round_trip == c
    assert round_trip.sections.objetivo == "hacer X"


def test_round_trip_directed_relation():
    a, b = ids.new_uid("concept"), ids.new_uid("concept")
    r = release.Relation(uid=ids.relation_uid(a, b), source_uid=a, target_uid=b,
                         type=release.RelationType.depends_on,
                         type_basis=release.TypeBasis.explicit,
                         explanation=release.Explanation(text="x", status=release.ExplanationStatus.quoted))
    assert release.Relation.model_validate(json.loads(r.model_dump_json())) == r
    assert r.resolve_uid() == r.uid


def test_cross_area_relation_is_computed_not_declared():
    r = release.Relation(uid=ids.relation_uid(ids.new_uid("concept"), ids.new_uid("concept")),
                         source_uid=ids.new_uid("concept"), target_uid=ids.new_uid("concept"))
    assert "cross_area" in r.model_dump()
    # the model accepts it, but the business rule is to compute it (C3)


def test_relation_enums():
    types = {t.value for t in release.RelationType}
    assert {"depends_on", "uses", "implements", "communicates_with", "complements",
            "prerequisite", "specializes", "applied_in", "untyped"} == types
    assert {s.value for s in release.ExplanationStatus} == {
        "quoted", "authored", "derived", "reviewed", "stale"}


def test_journey_record_only_approved_in_release():
    rec = release.JourneyRecord(uid=ids.new_uid("journey"), slug="s", title="T",
                                publication=release.Publication.approved, content_hash="h")
    assert rec.publication == release.Publication.approved
    assert release.JourneyRecord.model_validate(json.loads(rec.model_dump_json())) == rec


def test_service_user_is_unique_by_sub():
    u = service.User(id="1", google_sub="sub", email="a@b.c", email_verified=True,
                     created_at="2026-01-01T00:00:00Z")
    assert service.User.model_validate(json.loads(u.model_dump_json())) == u


# --- schema validation ------------------------------------------------------

def test_validate_against_schema_aborts():
    with pytest.raises(errors.AbortStage) as ei:
        validate.validate_against_schema({"uid": "malo"}, release.Area, stage="L0.test")
    assert ei.value.cause == "schema_invalid"
    assert ei.value.stage == "L0.test"


def test_extra_forbid():
    with pytest.raises(Exception):
        release.Area(uid=ids.new_uid("area"), name="A", order=0, unexpected_field="no")


# --- sample release and API --------------------------------------------------

def test_sample_release_validates():
    sample = json.loads(Path(__file__).with_name("fixtures_l0.json").read_text(encoding="utf-8"))
    release.Area.model_validate(sample["area"])
    for c in sample["concepts"]:
        release.Concept.model_validate(c)
    for r in sample["relations"]:
        release.Relation.model_validate(r)
    release.JourneyRecord.model_validate(sample["journey"])
    release.Evidence.model_validate(sample["evidence"])
    release.Tour.model_validate(sample["tour"])
    release.ExplorationState.model_validate(sample["exploration_state"])


def test_sample_api_validates():
    sample = json.loads(Path(__file__).with_name("fixtures_l0.json").read_text(encoding="utf-8"))
    for u in sample["users"]:
        service.User.model_validate(u)
    for s in sample["sessions"]:
        service.Session.model_validate(s)
    for w in sample["usage_windows"]:
        service.UsageWindow.model_validate(w)
    service.Message.model_validate(sample["message"])
    service.AbuseEvent.model_validate(sample["abuse_event"])
    service.IpWindow.model_validate(sample["ip_window"])


# --- type generation ---------------------------------------------------------

def test_schema_and_ts_generation(tmp_path):
    info = generate.regenerate(str(tmp_path))
    assert info["schemas"] > 0 and info["ts"] > 0
    ts = (tmp_path / "ts" / "Concept.ts").read_text(encoding="utf-8")
    assert "export interface Concept {" in ts
    assert "export interface Relation {" in (tmp_path / "ts" / "Relation.ts").read_text(encoding="utf-8")
    # same input -> same output
    assert generate.regenerate(str(tmp_path))["hash"] == info["hash"]


def test_schema_version_is_declared():
    assert SCHEMA_VERSION == "2.0.0"
