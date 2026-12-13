# -*- coding: utf-8 -*-
"""Matching de nombres entre notas (compartido por auditoria y explicaciones).

Normaliza tildes y mayusculas, tolera tilde compuesta/descompuesta/ausente y
evita contar un titulo corto dentro de uno mas largo ('HTTP' en 'HTTP Methods').
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Iterable, List, Set


def normalizar(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def patron_nombre(nombre: str) -> str:
    """Regex que tolera tilde compuesta, descompuesta o ausente, con limites de palabra."""
    partes = []
    for ch in (nombre or "").strip():
        if ch.isspace():
            partes.append(r"\s+")
            continue
        des = unicodedata.normalize("NFD", ch)
        base, marcas = des[0], des[1:]
        variantes = {ch, base, des}
        ordenadas = sorted((v for v in variantes if v), key=lambda v: (-len(v), v))
        partes.append("(?:" + "|".join(re.escape(v) for v in ordenadas) + ")")
    return r"(?<!\w)" + "".join(partes) + r"(?!\w)"


def nombres_de(concepto: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    vistos: Set[str] = set()
    for n in [concepto.get("title") or ""] + list(concepto.get("aliases") or []):
        n = (n or "").strip()
        if n and normalizar(n) not in vistos:
            vistos.add(normalizar(n))
            out.append(n)
    return out


def contenedores_de(nombres: Iterable[str]) -> Dict[str, List[str]]:
    """nombre normalizado -> nombres mas largos que lo contienen."""
    norm = {normalizar(n): n for n in nombres if normalizar(n)}
    out: Dict[str, List[str]] = {}
    for n in norm:
        mas_largos = [m for m in norm if m != n and n in m]
        if mas_largos:
            out[n] = sorted(mas_largos, key=len, reverse=True)
    return out


def menciones_en(texto: str, nombres: List[str], contenedores: Dict[str, List[str]]) -> List[int]:
    offsets: List[int] = []
    for nombre in nombres:
        for m in re.finditer(patron_nombre(nombre), texto, re.I):
            cubierto = False
            for cont in contenedores.get(normalizar(nombre), []):
                ini = max(0, m.start() - len(cont) - 5)
                fin = min(len(texto), m.end() + len(cont) + 5)
                if re.search(patron_nombre(cont), texto[ini:fin], re.I):
                    cubierto = True
                    break
            if not cubierto:
                offsets.append(m.start())
    return sorted(set(offsets))


def oracion_en(texto: str, offset: int, max_len: int = 300) -> str:
    ini = texto.rfind("\n", 0, offset) + 1
    fin = texto.find("\n", offset)
    if fin == -1:
        fin = len(texto)
    return texto[ini:fin].strip()[:max_len]
