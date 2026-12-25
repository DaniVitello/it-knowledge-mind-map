# -*- coding: utf-8 -*-
"""Que cuenta como fuente de una nota.

La URL de un ejemplo de codigo no respalda nada: solo valen las de la seccion
`## Fuentes` y las citadas en la prosa que apuntan a un sitio real.
"""
from __future__ import annotations

import ipaddress
import re
from typing import List
from urllib.parse import urlsplit

from .schemas import SourceRef

_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
_URL = re.compile(r"https?://[^\s\)\]\}>\"'`]+")
_SECTION = re.compile(r"^##\s+Fuentes\s*$(.*?)(?=^##\s|\Z)", re.S | re.M | re.I)
_LINK = re.compile(r"^\s*[-*]\s+\[(.*)\]\((https?://\S+)\)\s*$", re.M)
_EXAMPLE_HOST = re.compile(r"(^|[.-])(example|ejemplo|test|invalid|localhost|jsonplaceholder)([.-]|$)")


def is_real_url(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host and not _EXAMPLE_HOST.search(host)


def extract_sources(markdown: str) -> List[SourceRef]:
    """Fuentes en orden, sin repetir: primero la seccion Fuentes, despues la prosa."""
    seen = {}
    for section in _SECTION.findall(markdown):
        for title, url in _LINK.findall(section):
            seen.setdefault(url, title.strip() or None)
    for url in _URL.findall(_CODE.sub(" ", _SECTION.sub("", markdown))):
        seen.setdefault(url.rstrip(".,;:*_"), None)
    return [SourceRef(url=u, title=t) for u, t in seen.items() if is_real_url(u)]
