# -*- coding: utf-8 -*-
"""Contract tests (L0)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from ikm.contracts.ids import new_uid, is_valid_uid, relation_uid, slugify
from ikm.contracts.utils import sha256_text, cache_key
from ikm.contracts.config import Config


def test_new_uid_format():
    uid = new_uid("concept")
    assert uid.startswith("c_")
    assert len(uid) == 12  # c_ + 10 chars
    assert is_valid_uid(uid)


def test_relation_uid_is_deterministic():
    a = "c_AAAAAAAAAA"
    b = "c_BBBBBBBBBB"
    r1 = relation_uid(a, b)
    r2 = relation_uid(a, b)
    assert r1 == r2
    assert r1.startswith("r_")
    # Directed: (A,B) != (B,A)
    assert relation_uid(a, b) != relation_uid(b, a)


def test_slugify():
    assert slugify("HTTP Protocol") == "http-protocol"
    assert slugify("") == "sin-slug"


def test_sha256_text():
    h = sha256_text("hello")
    assert len(h) == 64
    assert sha256_text("hello") == sha256_text("hello")


def test_cache_key():
    key = cache_key({"a": 1}, 1, "hashcfg")
    assert ":" in key
    assert cache_key({"a": 1}, 1, "hashcfg") == key


def test_config_hash():
    cfg = Config()
    h1 = cfg.config_hash()
    h2 = cfg.config_hash()
    assert h1 == h2
    assert len(h1) == 64
