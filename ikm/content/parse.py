# -*- coding: utf-8 -*-
"""C1 — Parseo de la Knowledge Base (capa L1).

Entrada: notas de la lista de inclusion. Salida: parsed/concepts/*.json
(frontmatter, zonas, secciones, WikiLinks con posicion y oracion, marcas de
verificacion, fuentes). No resuelve links ni asigna identidades (C2/C3).

Aborta: frontmatter invalido; titulo no resoluble.
Reporta: secciones del contrato ausentes; marcas de verificacion.
No hace: decidir publicacion, resolver destinos, tocar el vault.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import sha256_text

from .publish_config import CONTRACT_SECTIONS, PublishConfig
from .schemas import ConceptSections, ParsedConcept, VerificationMark, WikiLink, Zone, ZoneKind
from .sources import extract_sources

AI_START = re.compile(r"<!--\s*ai:start\s*-->", re.I)
AI_END = re.compile(r"<!--\s*ai:end\s*-->", re.I)
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.M)
H2 = re.compile(r"^##\s+(.+?)\s*$", re.M)
WIKILINK = re.compile(r"\[\[([^\]]+)\]\]")
CODE_BLOCK = re.compile(r"```.*?```", re.S | re.I)
UNVERIFIED = re.compile(r"\(?\s*s[íi]n\s+verificar\s*\)?", re.I)
TO_VERIFY = re.compile(r"⚠️?\s*\(?\s*verificar\s*\)?", re.I)

HEADING_TO_ZONE = {
    "qué abarca": ZoneKind.scope,
    "que abarca": ZoneKind.scope,
    "mis notas": ZoneKind.my_notes,
    "relacionados": ZoneKind.related,
}

# Prioridad al decidir a que zona pertenece un offset (la mas especifica gana).
PRIORITY = {
    ZoneKind.related: 0,
    ZoneKind.scope: 1,
    ZoneKind.ai_block: 2,
    ZoneKind.my_notes: 3,
    ZoneKind.other: 4,
    ZoneKind.navigation: 5,
    ZoneKind.footer: 6,
    ZoneKind.note_title: 7,
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().strip()


def _canonical_section(title: str) -> Optional[str]:
    """Mapea variantes reales ('Esqueleto (el 20% esencial)') a la seccion canonica."""
    n = _norm(re.sub(r"\s*\(.*?\)\s*", "", title))
    for canonical, variants in CONTRACT_SECTIONS.items():
        for v in variants:
            if n == _norm(v) or n.startswith(_norm(v)):
                return canonical
    return None


def _extract_frontmatter(text: str) -> Tuple[Dict, str, int]:
    """Devuelve (frontmatter, cuerpo, offset del cuerpo)."""
    if not text.startswith("---"):
        return {}, text, 0
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text, 0
    block = text[3:end].strip("\n")
    try:
        data = yaml.safe_load(block) or {}
    except yaml.YAMLError as exc:
        raise AbortStage("invalid_frontmatter", stage="C1",
                         detail={"motivo": str(exc)}) from exc
    if not isinstance(data, dict):
        raise AbortStage("invalid_frontmatter", stage="C1",
                         detail={"motivo": "frontmatter no es un mapa"})
    body = text[end + 4:]
    return data, body, end + 4


def _extract_title(frontmatter: Dict, body: str) -> str:
    t = str(frontmatter.get("title") or "").strip()
    if t:
        return t
    m = re.search(r"^#\s+(.+?)\s*$", body, re.M)
    if m:
        return m.group(1).strip()
    return ""


def _find_zones(body: str, config: PublishConfig) -> List[Zone]:
    """Clasifica la nota en zonas. Fuente de verdad para C3 (que links cuentan).

    El bloque AI es una zona unica y publicable; los encabezados `##` que caen
    dentro de el NO generan zonas propias (se resuelven por seccion en el link).
    """
    zones: List[Zone] = []

    block_start = block_end = None
    m_start = AI_START.search(body)
    if m_start:
        m_end = AI_END.search(body, m_start.end())
        block_end = m_end.start() if m_end else len(body)
        block_start = m_start.start()
        zones.append(Zone(kind=ZoneKind.ai_block, name="ai", start=block_start, end=block_end,
                          publicable=config.is_zone_publishable("bloque_ai"),
                          text=body[m_start.end():block_end]))

    h1 = re.search(r"^#\s+(.+?)\s*$", body, re.M)
    if h1:
        zones.append(Zone(kind=ZoneKind.note_title, name=h1.group(1), start=h1.start(), end=h1.end(),
                          publicable=False, text=h1.group(1)))

    bq = re.search(r"^>\s*\*\*[ÁA]rea:\*\*.*$", body, re.M)
    if bq:
        zones.append(Zone(kind=ZoneKind.navigation, name="area", start=bq.start(), end=bq.end(),
                          publicable=config.is_zone_publishable("navegacion"), text=bq.group(0)))

    heads = list(H2.finditer(body))
    for i, m in enumerate(heads):
        start = m.start()
        if block_start is not None and block_start <= start < block_end:
            continue
        end = len(body)
        for j in range(i + 1, len(heads)):
            hs = heads[j].start()
            if block_start is not None and block_start <= hs < block_end:
                continue
            end = hs
            break
        if block_start is not None and start < block_start < end:
            end = block_start
        if _norm(m.group(1)) == "relacionados":
            footer = re.search(r"^---\s*$", body[start:end], re.M)
            if footer:
                end = start + footer.start()
        kind = HEADING_TO_ZONE.get(_norm(m.group(1)), ZoneKind.other)
        publishable = config.is_zone_publishable(kind.value) if kind != ZoneKind.other else False
        zones.append(Zone(kind=kind, name=m.group(1), start=start, end=end,
                          publicable=publishable, text=body[start:end]))

    footer = re.search(r"^(?:←\s*)?\[\[.*→\s*$", body, re.M)
    if footer:
        zones.append(Zone(kind=ZoneKind.footer, name="prevnext", start=footer.start(), end=footer.end(),
                          publicable=False, text=footer.group(0)))

    return zones


def _zone_at_offset(zones: List[Zone], offset: int) -> Optional[Zone]:
    candidates = [z for z in zones if z.start <= offset < z.end]
    if not candidates:
        return None
    return min(candidates, key=lambda z: PRIORITY.get(z.kind, 99))


def _section_at_offset(body: str, offset: int) -> str:
    """Nombre del `##` que contiene el offset (seccion semantica del link/marca)."""
    best = ""
    for m in H2.finditer(body):
        if m.end() <= offset:
            best = m.group(1)
        else:
            break
    return best


def _sentence_at_offset(text: str, offset: int) -> str:
    """La oracion (o linea) que contiene el offset."""
    line_start = text.rfind("\n", 0, offset) + 1
    line_end = text.find("\n", offset)
    if line_end == -1:
        line_end = len(text)
    line = text[line_start:line_end].strip()
    if len(line) <= 200:
        return line
    pos = offset - line_start
    starts = [x for x in (line.rfind(". ", 0, pos), line.rfind("! ", 0, pos),
                           line.rfind("? ", 0, pos)) if x != -1]
    start = (max(starts) + 1) if starts else 0
    ends = [x for x in (line.find(". ", pos), line.find("! ", pos), line.find("? ", pos)) if x != -1]
    end = (min(ends) + 1) if ends else len(line)
    return line[start:end].strip()[:400]


def _find_wikilinks(text: str, zones: List[Zone], config: PublishConfig) -> List[WikiLink]:
    """Solo zonas publicables; ignora bloques de codigo."""
    out: List[WikiLink] = []
    exit_code = [(m.start(), m.end()) for m in CODE_BLOCK.finditer(text)]
    for m in WIKILINK.finditer(text):
        if any(a <= m.start() < b for a, b in exit_code):
            continue
        zone = _zone_at_offset(zones, m.start())
        if zone is None or not zone.publicable:
            continue
        inner = m.group(1)
        target, alias = inner, None
        if "|" in inner:
            target, alias = inner.split("|", 1)
        heading = None
        if "#" in target:
            target, heading = target.split("#", 1)
        out.append(WikiLink(
            destino_textual=target.strip(),
            alias=alias.strip() if alias else None,
            heading=heading.strip() if heading else None,
            seccion=_section_at_offset(text, m.start()) or zone.name or zone.kind.value,
            oracion=_sentence_at_offset(text, m.start()),
            offset=m.start(),
            zona=zone.kind.value,
        ))
    return out


def _find_marks(body: str, zones: List[Zone], config: PublishConfig) -> List[VerificationMark]:
    """Registra 'sin verificar' y '⚠️ verificar' por seccion. Nunca los stripea."""
    out: List[VerificationMark] = []
    for m in UNVERIFIED.finditer(body):
        zone = _zone_at_offset(zones, m.start())
        section = _section_at_offset(body, m.start()) or (zone.name if zone else "") or "desconocida"
        out.append(VerificationMark(section=section, kind="sin_verificar"))
    for m in TO_VERIFY.finditer(body):
        zone = _zone_at_offset(zones, m.start())
        section = _section_at_offset(body, m.start()) or (zone.name if zone else "") or "desconocida"
        out.append(VerificationMark(section=section, kind="verificar"))
    return out


def _extract_sections(ai_block: str) -> Tuple[ConceptSections, List[str]]:
    """Extrae las 10 secciones del contrato del bloque AI. Reporta ausentes.

    Solo los encabezados que mapean a una seccion canonica ABREN una seccion.
    Los subtitulos `##` internos (ej. "Uso", "Metricas", ejemplos de codigo)
    quedan dentro del texto de la seccion vigente: no la truncan.
    """
    heads = [(m.start(), m.end(), _canonical_section(m.group(1))) for m in H2.finditer(ai_block)]
    sources = [m.start() for m in H2.finditer(ai_block) if _norm(m.group(1)) == "fuentes"]
    if sources:  # va al final y no es una seccion del contrato: no debe sumarse a la ultima
        ai_block = ai_block[:sources[0]]
    canonical = [(s, e, c) for s, e, c in heads if c and s < len(ai_block)]
    by_canonical: Dict[str, str] = {}
    for i, (s, e, c) in enumerate(canonical):
        end = canonical[i + 1][0] if i + 1 < len(canonical) else len(ai_block)
        if c not in by_canonical:
            by_canonical[c] = ai_block[e:end].strip()
    data = {k: v for k, v in by_canonical.items() if v}
    missing = [c for c in CONTRACT_SECTIONS if c not in by_canonical or not by_canonical[c]]
    return ConceptSections(**data), missing


def parse_note(path: Path, config: PublishConfig, temporary_id: str) -> ParsedConcept:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise AbortStage("unreadable_file", stage="C1",
                         detail={"archivo": str(path), "motivo": str(exc)}) from exc
    text = raw.decode("utf-8", errors="replace")

    if not text.startswith("---"):
        raise AbortStage("invalid_frontmatter", stage="C1", detail={"archivo": str(path)})
    frontmatter, body, _ = _extract_frontmatter(text)
    title = _extract_title(frontmatter, body)
    if not title:
        raise AbortStage("unresolvable_title", stage="C1", detail={"archivo": str(path)})

    zones = _find_zones(body, config)
    block = next((z for z in zones if z.kind == ZoneKind.ai_block), None)
    sections, missing = _extract_sections(block.text) if block else (ConceptSections(), list(CONTRACT_SECTIONS))

    return ParsedConcept(
        note_id=temporary_id,
        ruta=str(path),
        titulo=title,
        frontmatter=frontmatter,
        zones=zones,
        sections=sections,
        sections_missing=missing,
        wikilinks=_find_wikilinks(body, zones, config),
        marks=_find_marks(body, zones, config),
        sources=extract_sources(body),
        content_hash=sha256_text(text),
    )


def parse_vault(notes: List[Tuple[Path, str]], config: PublishConfig) -> List[ParsedConcept]:
    """Parsea cada nota de la lista de inclusion. No resuelve links ni asigna uids."""
    return [parse_note(path, config, temporary_id) for path, temporary_id in notes]
