# -*- coding: utf-8 -*-
"""Normalizacion de texto compartida por el indice, el chat y el contenido.

Indice y consulta DEBEN pasar por la misma funcion: si no, las palabras con
tilde nunca coinciden. Espejo de `web/api/_lib/text.ts`.
"""
from __future__ import annotations

import re
import unicodedata
from typing import List

_TOKEN = re.compile(r"[a-z0-9_]+")


def normalize(s: str) -> str:
    # Los modelos escriben guiones tipograficos ("go‑to‑market").
    s = re.sub("[\u2010-\u2015]", "-", s or "")
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


def tokenize(text: str) -> List[str]:
    return _TOKEN.findall(normalize(text))


def phrase_position(normalized_text: str, phrase: str) -> int:
    """Posicion de `frase` como palabra o frase completa en un texto ya
    normalizado; -1 si no esta ("ip" no aparece dentro de "javascript")."""
    p = normalize(phrase)
    if len(p) < 2:
        return -1
    m = re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", normalized_text)
    return m.start() if m else -1
