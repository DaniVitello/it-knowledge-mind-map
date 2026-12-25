# -*- coding: utf-8 -*-
"""Verification tests (L3)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.api.verify.verifier import ResponseVerifier, verify


def test_verifier_v2_invalid_sources():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [{"text": "test", "basis": "documented", "sources": ["chunk_invalido"]}], "ui_actions": [], "suggestions": []}
    result = rv.verify(resp)
    # The invalid source is removed
    assert result["blocks"][0]["sources"] == []


def test_verifier_v3_documented_without_sources():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [{"text": "sin entidades", "basis": "documented", "sources": []}], "ui_actions": [], "suggestions": []}
    result = rv.verify(resp)
    # It is downgraded to general
    assert result["blocks"][0]["basis"] == "general"


def test_verifier_v8_removes_urls():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [{"text": "ver https://example.com mas", "basis": "general", "sources": []}], "ui_actions": [], "suggestions": []}
    result = rv.verify(resp)
    assert "https://example.com" not in result["blocks"][0]["text"]


def test_verifier_v9_trims():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    long_text = "a" * 3000
    resp = {"blocks": [{"text": long_text, "basis": "general", "sources": []}], "ui_actions": [], "suggestions": []}
    result = rv.verify(resp)
    assert len(result["blocks"][0]["text"]) <= 2000


def test_verifier_v7_invalid_actions():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [], "ui_actions": [{"type": "invalid_action", "payload": {"uids": []}}], "suggestions": []}
    result = rv.verify(resp)
    assert len(result["ui_actions"]) == 0


class FakeRelease:
    """Minimal in-memory release for the verifier."""

    def __init__(self, files):
        self._files = files
        self.manifest = {}

    def load_json(self, path):
        if path not in self._files:
            raise FileNotFoundError(path)
        return self._files[path]


UID_REL_REAL = "r_" + "a" * 64
UID_REC_REAL = "j_CCCCCCCCCC"


def _release_fake():
    return FakeRelease({
        "graph.json": {"nodes": [{"uid": "c_AAAAAAAAAA"}, {"uid": "c_BBBBBBBBBB"}]},
        "relations.json": [{"uid": UID_REL_REAL}, {"uid": "r_" + "b" * 64}],
        "journey.json": {"records": [{"uid": UID_REC_REAL}]},
    })


def test_verifier_v4_documented_relation_with_real_uid_is_kept():
    rv = ResponseVerifier(release=_release_fake(), retrieved_chunks=[])
    assert UID_REL_REAL in rv.valid_relation_uids
    assert UID_REC_REAL in rv.valid_record_uids
    assert "c_AAAAAAAAAA" in rv.valid_concept_uids
    resp = {"blocks": [], "relation_claims": [
        {"relation_uid": UID_REL_REAL, "basis": "documented"},
        {"relation_uid": "r_" + "z" * 64, "basis": "documented"},
    ]}
    result = rv.verify(resp)
    assert result["relation_claims"][0]["basis"] == "documented"
    assert result["relation_claims"][1]["basis"] == "inferred"


def test_verifier_v6_journey_with_real_uid_is_kept():
    rv = ResponseVerifier(release=_release_fake(), retrieved_chunks=[])
    resp = {"blocks": [], "journey_claims": [
        {"record_uid": UID_REC_REAL},
        {"record_uid": "j_UNKNOWN001"},
        {"record_uid": "j_UNKNOWN002"},
    ]}
    result = rv.verify(resp)
    # Only the real record survives; the two consecutive unknown ones must also
    # go (no skips from mutating the list while iterating over it).
    assert [c["record_uid"] for c in result["journey_claims"]] == [UID_REC_REAL]


def test_verifier_v3_documented_blocks_without_source_are_all_removed():
    rv = ResponseVerifier(release=None, retrieved_chunks=[])
    resp = {"blocks": [
        {"text": "ver c_ABC123 aca", "basis": "documented", "sources": []},
        {"text": "ver c_DEF456 aca", "basis": "documented", "sources": []},
        {"text": "texto general", "basis": "general", "sources": []},
    ]}
    result = rv.verify(resp)
    assert [b["text"] for b in result["blocks"]] == ["texto general"]


def test_verifier_without_journey_in_release_does_not_fail():
    rel = FakeRelease({
        "graph.json": {"nodes": [{"uid": "c_AAAAAAAAAA"}]},
        "relations.json": [{"uid": UID_REL_REAL}],
    })
    rv = ResponseVerifier(release=rel, retrieved_chunks=[])
    assert rv.valid_record_uids == set()
    resp = {"blocks": [], "journey_claims": [{"record_uid": "j_UNKNOWN001"}]}
    result = rv.verify(resp)
    assert result["journey_claims"] == []


def test_verify_function():
    result = verify({"blocks": [], "ui_actions": [], "suggestions": []}, [], None)
    assert isinstance(result, dict)
