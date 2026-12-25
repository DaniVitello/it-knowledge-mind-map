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
from ikm.contracts.text import normalize


def name_key(s: str) -> str:
    """'Subnetting / CIDR:' y 'subnetting/cidr' son el mismo nombre."""
    return re.sub(r"\s*/\s*", "/", normalize(s)).strip(" :.,;")


def read_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise AbortStage("curated_file_invalid", stage="C4b", detail={"archivo": path.name})
    return data


class Vocabulary:
    def __init__(self, concepts: Iterable[Dict[str, Any]], curated: Dict[str, Any]):
        self.concepts = {c["uid"]: c for c in concepts}
        self.by_key = {f"{c['area_uid']}/{c['title']}": u for u, c in self.concepts.items()}
        self._canonical = {normalize(t): a for t, a in (curated.get("canonical") or {}).items()}
        self._local_names = {name_key(n) for n in curated.get("local") or []}
        self.alias: Dict[str, List[str]] = {u: list(c.get("aliases") or []) for u, c in self.concepts.items()}
        for key, names in (curated.get("aliases") or {}).items():
            uid = self.uid_for_key(key, "aliases.yml")
            self.alias[uid] = list(dict.fromkeys(self.alias[uid] + [str(n) for n in names or []]))
        self._by_name: Dict[str, List[str]] = {}
        for uid, c in self.concepts.items():
            for name in {name_key(n) for n in [c["title"], *self.alias[uid]]}:
                if len(name) >= 2:
                    self._by_name.setdefault(name, []).append(uid)
        names = sorted(self._by_name, key=lambda n: (-len(n), n))
        self._regex = re.compile(
            r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, names)) + r")(?![a-z0-9])") if names else None

    def uid_for_key(self, key: str, file: str) -> str:
        uid = self.by_key.get(key)
        if uid is None:
            raise AbortStage("curated_concept_missing", stage="C4b", detail={"archivo": file, "clave": key})
        return uid

    def title(self, uid: str) -> str:
        return self.concepts[uid]["title"]

    def names(self, uid: str) -> List[str]:
        return sorted({name_key(n) for n in [self.title(uid), *self.alias[uid]]}, key=lambda n: (-len(n), n))

    def search(self, name: str, source: str) -> Tuple[Optional[str], bool]:
        """(uid, ambiguo). Titulo antes que alias; despues, la misma area que la
        nota de origen; despues, el canonico curado."""
        key = name_key(name)
        candidates = self._by_name.get(key) or self._by_name.get(
            name_key(re.sub(r"\([^)]*\)", "", key))) or []
        title_owners = [u for u in candidates if name_key(self.title(u)) == key]
        candidates = title_owners or candidates
        if len(candidates) <= 1:
            return (candidates[0] if candidates else None), False
        area = self.concepts.get(source, {}).get("area_uid")
        nearby = [u for u in candidates if self.concepts[u].get("area_uid") == area]
        if len(nearby) == 1:
            return nearby[0], False
        canonical = [u for u in candidates
                 if self._canonical.get(normalize(self.title(u))) == self.concepts[u].get("area_uid")]
        return (canonical[0], False) if len(canonical) == 1 else (None, True)

    def mentions(self, text: str, source: str) -> List[str]:
        """uids de los conceptos nombrados en un texto libre, sin el propio."""
        if self._regex is None:
            return []
        area = self.concepts.get(source, {}).get("area_uid")
        found = []
        for m in self._regex.finditer(re.sub(r"\s*/\s*", "/", normalize(text))):
            uid = self.search(m.group(0), source)[0]
            if uid and uid != source and not (
                    m.group(0) in self._local_names and self.concepts[uid].get("area_uid") != area):
                found.append(uid)
        return list(dict.fromkeys(found))
