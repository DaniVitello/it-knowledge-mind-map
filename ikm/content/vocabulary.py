# -*- coding: utf-8 -*-
"""Vocabulario del mapa: de un nombre escrito en una nota al uid del concepto.

Un nombre que puede ser dos conceptos no se adivina: se informa como ambiguo.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.text import normalizar


def clave_nombre(s: str) -> str:
    """'Subnetting / CIDR:' y 'subnetting/cidr' son el mismo nombre."""
    return re.sub(r"\s*/\s*", "/", normalizar(s)).strip(" :.,;")


def leer_yaml(ruta: Path) -> Dict[str, Any]:
    if not ruta.exists():
        return {}
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    if not isinstance(datos, dict):
        raise AbortStage("curated_file_invalid", etapa="C4b", detalle={"archivo": ruta.name})
    return datos


class Vocabulario:
    def __init__(self, conceptos: Iterable[Dict[str, Any]], curado: Dict[str, Any]):
        self.conceptos = {c["uid"]: c for c in conceptos}
        self.por_clave = {f"{c['area_uid']}/{c['title']}": u for u, c in self.conceptos.items()}
        self._canonico = {normalizar(t): a for t, a in (curado.get("canonical") or {}).items()}
        self._locales = {clave_nombre(n) for n in curado.get("local") or []}
        self.alias: Dict[str, List[str]] = {u: list(c.get("aliases") or []) for u, c in self.conceptos.items()}
        for clave, nombres in (curado.get("aliases") or {}).items():
            uid = self.uid_de_clave(clave, "aliases.yml")
            self.alias[uid] = list(dict.fromkeys(self.alias[uid] + [str(n) for n in nombres or []]))
        self._por_nombre: Dict[str, List[str]] = {}
        for uid, c in self.conceptos.items():
            for nombre in {clave_nombre(n) for n in [c["title"], *self.alias[uid]]}:
                if len(nombre) >= 2:
                    self._por_nombre.setdefault(nombre, []).append(uid)
        nombres = sorted(self._por_nombre, key=lambda n: (-len(n), n))
        self._regex = re.compile(
            r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, nombres)) + r")(?![a-z0-9])") if nombres else None

    def uid_de_clave(self, clave: str, archivo: str) -> str:
        uid = self.por_clave.get(clave)
        if uid is None:
            raise AbortStage("curated_concept_missing", etapa="C4b", detalle={"archivo": archivo, "clave": clave})
        return uid

    def titulo(self, uid: str) -> str:
        return self.conceptos[uid]["title"]

    def nombres(self, uid: str) -> List[str]:
        return sorted({clave_nombre(n) for n in [self.titulo(uid), *self.alias[uid]]}, key=lambda n: (-len(n), n))

    def buscar(self, nombre: str, origen: str) -> Tuple[Optional[str], bool]:
        """(uid, ambiguo). Titulo antes que alias; despues, la misma area que la
        nota de origen; despues, el canonico curado."""
        clave = clave_nombre(nombre)
        candidatos = self._por_nombre.get(clave) or self._por_nombre.get(
            clave_nombre(re.sub(r"\([^)]*\)", "", clave))) or []
        titulares = [u for u in candidatos if clave_nombre(self.titulo(u)) == clave]
        candidatos = titulares or candidatos
        if len(candidatos) <= 1:
            return (candidatos[0] if candidatos else None), False
        area = self.conceptos.get(origen, {}).get("area_uid")
        cerca = [u for u in candidatos if self.conceptos[u].get("area_uid") == area]
        if len(cerca) == 1:
            return cerca[0], False
        canon = [u for u in candidatos
                 if self._canonico.get(normalizar(self.titulo(u))) == self.conceptos[u].get("area_uid")]
        return (canon[0], False) if len(canon) == 1 else (None, True)

    def menciones(self, texto: str, origen: str) -> List[str]:
        """uids de los conceptos nombrados en un texto libre, sin el propio."""
        if self._regex is None:
            return []
        area = self.conceptos.get(origen, {}).get("area_uid")
        halladas = []
        for m in self._regex.finditer(re.sub(r"\s*/\s*", "/", normalizar(texto))):
            uid = self.buscar(m.group(0), origen)[0]
            if uid and uid != origen and not (
                    m.group(0) in self._locales and self.conceptos[uid].get("area_uid") != area):
                halladas.append(uid)
        return list(dict.fromkeys(halladas))
