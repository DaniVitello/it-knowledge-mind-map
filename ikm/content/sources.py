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

_CODIGO = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
_URL = re.compile(r"https?://[^\s\)\]\}>\"'`]+")
_SECCION = re.compile(r"^##\s+Fuentes\s*$(.*?)(?=^##\s|\Z)", re.S | re.M | re.I)
_ENLACE = re.compile(r"^\s*[-*]\s+\[(.*)\]\((https?://\S+)\)\s*$", re.M)
_DE_EJEMPLO = re.compile(r"(^|[.-])(example|ejemplo|test|invalid|localhost|jsonplaceholder)([.-]|$)")


def es_real(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host and not _DE_EJEMPLO.search(host)


def fuentes_de(markdown: str) -> List[SourceRef]:
    """Fuentes en orden, sin repetir: primero la seccion Fuentes, despues la prosa."""
    vistas = {}
    for seccion in _SECCION.findall(markdown):
        for titulo, url in _ENLACE.findall(seccion):
            vistas.setdefault(url, titulo.strip() or None)
    for url in _URL.findall(_CODIGO.sub(" ", _SECCION.sub("", markdown))):
        vistas.setdefault(url.rstrip(".,;:*_"), None)
    return [SourceRef(url=u, title=t) for u, t in vistas.items() if es_real(u)]
