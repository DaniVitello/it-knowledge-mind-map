# -*- coding: utf-8 -*-
"""Text normalization shared by the index, the chat and the content.

Index and query MUST go through the same function: otherwise, accented words
never match. Mirror of `web/api/_lib/text.ts`.
"""
from __future__ import annotations

import re
import unicodedata
from typing import List

_TOKEN = re.compile(r"[a-z0-9_]+")


def normalize(s: str) -> str:
    # Models write typographic hyphens ("go‑to‑market").
    s = re.sub("[\u2010-\u2015]", "-", s or "")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


def tokenize(text: str) -> List[str]:
    return _TOKEN.findall(normalize(text))


def phrase_position(normalized_text: str, phrase: str) -> int:
    """Position of `phrase` as a whole word or phrase in an already normalized
    text; -1 if it is absent ("ip" does not appear inside "javascript").
    """
    p = normalize(phrase)
    if len(p) < 2:
        return -1
    m = re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", normalized_text)
    return m.start() if m else -1
