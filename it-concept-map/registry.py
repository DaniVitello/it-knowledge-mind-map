"""Registry: loads concepts from the vault (Layer 2).

Responsibilities:
- Discover .md notes according to the configured glob/exclude.
- Parse YAML frontmatter.
- Extract key_ideas (bullets of "Que abarca") and connections (wikilinks of "Relacionados").
- Compute id (slug of the path), hashes (outside/inside) and read metadata.
- Derive ConceptMeta from the note + config (overrides per concept/area).

Does not write to the vault.
"""

from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from pathlib import Path
from typing import Any

import yaml

import areas as areas_mod
from models import (
    ConceptMeta,
    Volatility,
    ConceptModelError,
    InvalidFrontmatterError,
    MissingRequiredFieldError,
)

MARKER_START_DEFAULT = "<!-- ai:start -->"
MARKER_END_DEFAULT = "<!-- ai:end -->"

DEFAULT_KEY_IDEA_HEADINGS = [
    "que abarca",
    "que cubre",
    "que incluye",
    "contenido",
    "key ideas",
    "ideas clave",
]

DEFAULT_CONNECTION_HEADINGS = [
    "relacionados",
    "conexiones",
    "connections",
    "relacionados y conexiones",
]

DEFAULT_EXCLUDE_GLOBS = ["**/00 - *", "**/_*", "**/README.md"]


# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------


def _cfg(config: Any, *keys: str, default: Any = None) -> Any:
    """Safe access to the config (dict or object), with a fallback."""
    cur = config
    if cur is None:
        return default
    for key in keys:
        if isinstance(cur, dict):
            if key in cur:
                cur = cur[key]
            else:
                return default
        elif hasattr(cur, key):
            cur = getattr(cur, key)
        else:
            return default
    return cur if cur is not None else default


def _markers(config: Any) -> tuple[str, str]:
    start = _cfg(config, "markers", "start", default=None)
    if start is None:
        start = _cfg(config, "marker_start", default=None)
    if start is None:
        start = MARKER_START_DEFAULT
    end = _cfg(config, "markers", "end", default=None)
    if end is None:
        end = _cfg(config, "marker_end", default=None)
    if end is None:
        end = MARKER_END_DEFAULT
    return str(start), str(end)


# ---------------------------------------------------------------------------
# Text normalization
# ---------------------------------------------------------------------------


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _norm_heading(text: str) -> str:
    return _strip_accents(text).strip().lower()


def slugify_path(rel_path: Path) -> str:
    """Slug of the path relative to the vault root (stable id)."""
    text = str(rel_path.with_suffix(""))
    # normalizar separadores
    text = text.replace("\\", "/")
    # collapse spaces and non-alphanumeric characters into a hyphen
    text = _strip_accents(text).lower()
    text = re.sub(r"[^a-z0-9/]+", "-", text)
    text = text.replace("/", "-")
    text = re.sub(r"-{2,}", "-", text)
    text = text.strip("-")
    return text or "concept"


# ---------------------------------------------------------------------------
# File reading
# ---------------------------------------------------------------------------


def detect_newline(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    return "\n"


def has_bom_bytes(raw: bytes) -> bool:
    return raw.startswith(b"\xef\xbb\xbf")


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str, bool]:
    """Returns (frontmatter_dict, body, has_frontmatter).

    Raises InvalidFrontmatterError if the YAML block is invalid.
    """
    stripped = text.lstrip("\ufeff")
    if not stripped.startswith("---"):
        return None, text, False
    # encontrar cierre
    lines = stripped.splitlines(keepends=True)
    # the first line must be --- (possibly with trailing characters)
    if not re.match(r"^---\s*$", lines[0].strip()):
        return None, text, False
    end_idx = None
    for i in range(1, len(lines)):
        if re.match(r"^---\s*$", lines[i].strip()):
            end_idx = i
            break
    if end_idx is None:
        # no valid closing -> no frontmatter
        return None, text, False
    fm_text = "".join(lines[1:end_idx])
    body = "".join(lines[end_idx + 1:])
    # preserve the BOM offset: body already without frontmatter
    try:
        data = yaml.safe_load(fm_text)
    except yaml.YAMLError as exc:
        raise InvalidFrontmatterError(f"YAML invalido en frontmatter: {exc}") from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise InvalidFrontmatterError("El frontmatter no es un mapping YAML")
    return data, body, True


def find_markers(text: str, marker_start: str = MARKER_START_DEFAULT,
                 marker_end: str = MARKER_END_DEFAULT) -> dict[str, Any] | None:
    """Looks for exactly one start and one end, in that order. None if invalid."""
    lines = text.splitlines(keepends=True)
    starts = [i for i, ln in enumerate(lines) if marker_start in ln]
    ends = [i for i, ln in enumerate(lines) if marker_end in ln]
    if len(starts) != 1 or len(ends) != 1:
        return None
    if starts[0] >= ends[0]:
        return None
    s, e = starts[0], ends[0]
    inside_lines = lines[s + 1:e]
    raw_inside = "".join(inside_lines)
    return {
        "start_line": s,
        "end_line": e,
        "inside_start": s + 1,
        "inside_end": e,
        "raw_inside": raw_inside,
    }


def extract_outside(text: str, marker_start: str = MARKER_START_DEFAULT,
                    marker_end: str = MARKER_END_DEFAULT) -> str | None:
    span = find_markers(text, marker_start, marker_end)
    if span is None:
        return None
    lines = text.splitlines(keepends=True)
    outside_lines = lines[:span["start_line"] + 1] + lines[span["end_line"]:]
    return "".join(outside_lines)


def content_hash_outside(text: str, marker_start: str = MARKER_START_DEFAULT,
                        marker_end: str = MARKER_END_DEFAULT) -> str | None:
    outside = extract_outside(text, marker_start, marker_end)
    if outside is None:
        return None
    return hashlib.sha256(outside.encode("utf-8")).hexdigest()


def content_hash_inside(text: str, marker_start: str = MARKER_START_DEFAULT,
                       marker_end: str = MARKER_END_DEFAULT) -> str | None:
    span = find_markers(text, marker_start, marker_end)
    if span is None:
        return None
    return hashlib.sha256(span["raw_inside"].encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Extraction of structured content
# ---------------------------------------------------------------------------


def _section_lines(body: str, headings: list[str]) -> list[str]:
    """Returns the body lines that belong to a section whose normalized heading is
    in ``headings``. The section ends at the next heading of level <= 2 (## or #).
    """
    lines = body.splitlines()
    target = {_norm_heading(h) for h in headings}
    out: list[str] = []
    in_section = False
    section_level = None
    for ln in lines:
        m = re.match(r"^(#{1,6})\s+(.*)$", ln.strip())
        if m:
            level = len(m.group(1))
            title = _norm_heading(m.group(2))
            if in_section:
                if level <= (section_level or 2):
                    break
                # sub-heading inside the section: include it
                out.append(ln)
                continue
            if title in target:
                in_section = True
                section_level = level
                continue
            continue
        if in_section:
            out.append(ln)
    return out


def extract_key_ideas(body: str, headings: list[str] | None = None) -> list[str]:
    hs = headings or DEFAULT_KEY_IDEA_HEADINGS
    lines = _section_lines(body, hs)
    ideas: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        # bullets
        m = re.match(r"^[-*+]\s+(.*)$", s)
        if m:
            ideas.append(m.group(1).strip())
            continue
        # secondary headings are ignored; loose text is not taken as an idea
    # dedup preservando orden
    seen: set[str] = set()
    out: list[str] = []
    for idea in ideas:
        key = idea.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(idea)
    return out


def _extract_wikilinks(text: str) -> list[str]:
    found = re.findall(r"\[\[([^\]]+)\]\]", text)
    out: list[str] = []
    seen: set[str] = set()
    for raw in found:
        # display title if it exists
        target = raw.split("|", 1)[0].strip()
        display = raw.split("|", 1)[1].strip() if "|" in raw else target
        # choose the display title if it is readable, otherwise the basename of the target
        value = display or target
        if "/" in value and "|" not in raw:
            value = value.split("/")[-1].strip()
        # limpiar extension
        value = re.sub(r"\.md$", "", value).strip()
        if not value:
            continue
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(value)
    return out


def extract_connections(body: str, headings: list[str] | None = None,
                       own_title: str | None = None) -> list[str]:
    hs = headings or DEFAULT_CONNECTION_HEADINGS
    section = _section_lines(body, hs)
    if section:
        trimmed = []
        for ln in section:
            if ln.strip().startswith("---"):
                break
            trimmed.append(ln)
        bullet_links = []
        for ln in trimmed:
            st = ln.strip()
            if __import__("re").match(r"^[-*+]\s+", st):
                bullet_links.extend(_extract_wikilinks(st))
        if bullet_links:
            links = bullet_links
        else:
            links = _extract_wikilinks("\n".join(trimmed))
    else:
        # fallback: every wikilink of the body except indexes and the note itself
        links = _extract_wikilinks(body)
        filtered: list[str] = []
        for lk in links:
            low = lk.lower()
            if low.startswith("_") or "indice" in low or "índice" in low:
                continue
            if own_title and low == own_title.lower():
                continue
            filtered.append(lk)
        links = filtered
    # filter out indexes and duplicates
    filtered: list[str] = []
    seen: set[str] = set()
    for lk in links:
        low = _strip_accents(lk).lower()
        if low.startswith("_") or "indice" in low:
            continue
        if low.startswith("00 "):
            continue
        key = lk.lower()
        if key in seen:
            continue
        seen.add(key)
        filtered.append(lk)
    return filtered


# ---------------------------------------------------------------------------
# Derivation of ConceptMeta
# ---------------------------------------------------------------------------


def _first_h1(body: str) -> str | None:
    for ln in body.splitlines():
        m = re.match(r"^#\s+(.+)$", ln.strip())
        if m:
            return m.group(1).strip()
    return None


def _title_from_filename(path: Path) -> str:
    name = path.stem
    # quitar prefijo numerico "01 - " o "01. "
    name = re.sub(r"^\d+\s*[-._]\s*", "", name)
    return name.strip() or path.stem


def _area_from_path(path: Path, vault_root: Path) -> str:
    try:
        rel = path.relative_to(vault_root)
    except ValueError:
        rel = path
    parts = rel.parts
    if len(parts) > 1:
        folder = parts[0]
        # limpiar prefijo numerico
        folder = re.sub(r"^\d+\s*[-._]\s*", "", folder).strip()
        return folder or parts[0]
    return ""


def _default_volatility(area: str, tags: list[str], config: Any) -> Volatility:
    """Volatility without an area yaml (unknown areas): config/concept overrides and tags."""
    co = _cfg(config, "concepts", area, default=None)
    if co is None:
        co = _cfg(config, "concept_overrides", area, default=None)
    if isinstance(co, dict):
        v = co.get("volatility")
        if v is not None:
            try:
                return Volatility(str(v).lower())
            except ValueError:
                pass
    # tags
    low_tags = [t.lower() for t in tags]
    if "dynamic" in low_tags:
        return Volatility.DYNAMIC
    if "stable" in low_tags:
        return Volatility.STABLE
    return Volatility.SEMI_STABLE


def read_concept(path: Path, vault_root: Path, config: Any = None) -> ConceptMeta:
    """Reads a vault note and derives a ConceptMeta."""
    raw_bytes = path.read_bytes()
    bom = has_bom_bytes(raw_bytes)
    text = raw_bytes.decode("utf-8")
    if bom:
        text = text.lstrip("\ufeff")
    newline = detect_newline(text)
    m_start, m_end = _markers(config)

    # frontmatter
    fm, body, has_fm = parse_frontmatter(text)
    # if there was a BOM, has_fm was already computed on the stripped text; the original text had its BOM removed above
    # recompute with BOM handling: re-parsing the preserved original is ok

    # titulo
    title = None
    if isinstance(fm, dict):
        title = fm.get("title")
    if not title:
        title = _first_h1(body)
    if not title:
        title = _title_from_filename(path)
    if not title:
        raise MissingRequiredFieldError(f"No se pudo derivar title para {path}")

    # area
    area = None
    if isinstance(fm, dict):
        area = fm.get("area")
    if not area:
        area = _area_from_path(path, vault_root)
    if not area:
        raise MissingRequiredFieldError(f"No se pudo derivar area para {path}")

    # tags/aliases/number
    aliases = []
    tags = []
    number = None
    if isinstance(fm, dict):
        aliases = fm.get("aliases") or []
        tags = fm.get("tags") or []
        number = fm.get("numero")
    aliases = [str(a) for a in aliases]
    tags = [str(t).lstrip("#").lower() for t in tags]
    if number is not None:
        try:
            number = int(number)
        except (TypeError, ValueError):
            number = None

    # key_ideas headings configurables
    ki_headings = _cfg(config, "key_ideas_headings", default=None)
    if not isinstance(ki_headings, list):
        ki_headings = _cfg(config, "headings", "key_ideas", default=None)
    if not isinstance(ki_headings, list):
        ki_headings = DEFAULT_KEY_IDEA_HEADINGS
    conn_headings = _cfg(config, "connections_headings", default=None)
    if not isinstance(conn_headings, list):
        conn_headings = _cfg(config, "headings", "connections", default=None)
    if not isinstance(conn_headings, list):
        conn_headings = DEFAULT_CONNECTION_HEADINGS

    key_ideas = extract_key_ideas(body, ki_headings)
    connections = extract_connections(body, conn_headings, own_title=title)

    # markers / hashes
    span = find_markers(text, m_start, m_end)
    has_block = span is not None
    outside_hash = content_hash_outside(text, m_start, m_end) if has_block else None
    inside_hash = content_hash_inside(text, m_start, m_end) if has_block else None

    # concept id
    try:
        rel = path.relative_to(vault_root)
    except ValueError:
        rel = path
    concept_id = slugify_path(rel)

    # overrides — Layer D: areas/<area>.yaml is the source of truth.
    # Merge: concept override > area yaml > frontmatter > defaults (areas.py).
    area_res = areas_mod.resolve_for_concept(concept_id, str(area), config=config, frontmatter=fm)
    volatility = area_res["volatility"]
    roles = area_res["professional_roles"]
    domains = area_res["preferred_domains"]
    seeds = area_res["seed_urls"]
    if not roles:
        # legacy fallback ONLY for areas without a yaml (the 10 defined areas have one).
        roles = [f"{str(area).lower().replace(' ', '-')}-dev"]

    # concept_dir
    workdir = _cfg(config, "workdir", default=None)
    if workdir is None:
        workdir = _cfg(config, "workdir_path", default=None)
    concept_dir = None
    if workdir:
        concept_dir = Path(workdir) / "concepts" / concept_id

    mtime = None
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = None

    return ConceptMeta(
        id=concept_id,
        concept_id=concept_id,
        title=str(title),
        area=str(area),
        note_path=path.resolve(),
        path=str(path.resolve()),
        slug=concept_id,
        number=number,
        aliases=aliases,
        tags=tags,
        key_ideas=key_ideas,
        connections=connections,
        frontmatter=fm,
        volatility=volatility,
        professional_roles=roles,
        preferred_domains=domains,
        seed_urls=seeds,
        has_ai_block=has_block,
        content_hash_outside=outside_hash,
        content_hash_inside=inside_hash,
        content_hash_outside_ai=outside_hash,
        outside_hash_at_read=outside_hash,
        mtime_at_read=mtime,
        newline=newline,
        has_frontmatter=has_fm,
        has_bom=bom,
        concept_dir=concept_dir,
    )


def scan_vault(vault_root: Path, config: Any = None,
               glob_pattern: str = "**/*.md") -> tuple[list[ConceptMeta], list[Path]]:
    """Discovers the concepts of the vault.

    Returns (concepts, notes_without_block). Excludes files according to exclude_globs.
    """
    vault_root = Path(vault_root).resolve()
    exclude_globs = _cfg(config, "exclude_globs", default=None)
    if not isinstance(exclude_globs, list):
        exclude_globs = DEFAULT_EXCLUDE_GLOBS
    include_glob = _cfg(config, "include_glob", default=None) or _cfg(config, "glob", default=None)
    if isinstance(include_glob, str):
        glob_pattern = include_glob

    candidates: list[Path] = []
    for p in vault_root.glob(glob_pattern):
        if not p.is_file():
            continue
        # exclude
        rel = p.relative_to(vault_root).as_posix()
        skip = False
        for eg in exclude_globs:
            if Path(rel).match(eg) or _glob_match(rel, eg):
                skip = True
                break
        if skip:
            continue
        candidates.append(p)

    concepts: list[ConceptMeta] = []
    without_block: list[Path] = []
    seen_ids: set[str] = set()
    for p in sorted(candidates):
        # read to detect the block
        try:
            raw = p.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        m_start, m_end = _markers(config)
        span = find_markers(text, m_start, m_end)
        if span is None:
            without_block.append(p)
            continue
        try:
            concept = read_concept(p, vault_root, config)
        except (ConceptModelError, OSError, UnicodeDecodeError, ValueError):
            without_block.append(p)
            continue
        if concept.id in seen_ids:
            raise ConceptModelError(f"Colision de concept_id: {concept.id} ({p})")
        seen_ids.add(concept.id)
        concepts.append(concept)

    return concepts, without_block


def _glob_match(rel: str, pattern: str) -> bool:
    """Simple glob match against a relative path (supports **)."""
    import fnmatch
    # convert ** to * for fnmatch (approximate)
    pat = pattern.replace("**/", "*")
    return fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(Path(rel).name, pattern)


def load_concepts(vault_path: str | Path, config: Any = None) -> list[ConceptMeta]:
    """Convenience API: returns only the list of concepts."""
    concepts, _ = scan_vault(Path(vault_path), config)
    return concepts
