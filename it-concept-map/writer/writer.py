"""Safe writing to the vault (implementation Layer 3 / design Layer 5).

Responsibilities:
- ``SafeWriter``: the ONLY piece that modifies the vault. It writes atomically
  (temp + ``os.replace``), makes a backup first and restores byte by byte if any
  verification fails.
- Replacement of the inside of the ``ai:start``/``ai:end`` block (only that
  zone: ``find_markers``, ``count_markers``, ``replace_inside``).
- Integrity of the "outside" (everything except the inside of the block):
  ``extract_outside``, ``sha256``, ``verify_outside_integrity``.
- Byte-by-byte preservation of the YAML frontmatter (``parse_frontmatter``,
  ``verify_frontmatter_preserved``). The writer NEVER rewrites the frontmatter.
- Respects the newlines of the original file (``detect_newline``,
  ``normalize_newlines``).
- Typed exceptions of the writer.
- Integration with ``state.py``: transitions
  ``validated -> written -> completed`` (and ``failed`` on any error).

Business rules (from the spec):
- Only the inside of the block is modified. Everything else is verified.
- If markers are missing, they are NOT inserted automatically: the concept ends
  up ``failed`` (unless explicitly configured, not implemented here by default).
- Backup BEFORE writing, in ``workdir/backups/<concept_id>/``.
- SHA-256 hash of the outside before and after; verified by re-reading from disk.
- Atomic write: tmp in ``workdir/tmp`` (same filesystem as the vault; the workdir
  lives next to the vault in the same tree) + ``os.replace``.
- Frontmatter/title/area/key_ideas/connections are never touched.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from models import ConceptMeta, Synthesis, WriteResult, now_iso
from state import (
    ConceptState,
    ConceptStatus,
    InvalidTransitionError,
    load_state,
    save_state,
)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

WRITER_VERSION = "1.0.0"

MARKER_START_DEFAULT = "<!-- ai:start -->"
MARKER_END_DEFAULT = "<!-- ai:end -->"

# Headings of the "author's voice" that must still be present after writing.
REQUIRED_HEADINGS: tuple[str, ...] = ("Que abarca", "Relacionados", "Mis notas")


def _cfg(config: Any, *keys: str, default: Any = None) -> Any:
    """Reads a path of keys from a config (mapping or object). Local helper."""
    cur: Any = config
    if cur is None:
        return default
    for key in keys:
        if isinstance(cur, Mapping):
            if key in cur:
                cur = cur[key]
            else:
                return default
        elif hasattr(cur, key):
            cur = getattr(cur, key)
        else:
            return default
    return cur if cur is not None else default


def now_iso_compact() -> str:
    """Compact timestamp for file names: 20261023T101500Z-a1b2c3."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{ts}-{uuid.uuid4().hex[:6]}"


# ---------------------------------------------------------------------------
# Writer exceptions
# ---------------------------------------------------------------------------


class WriterError(Exception):
    """Base error of the writer."""


class VerificationError(WriterError):
    """Family of post-write verification errors."""


class MissingMarkersError(WriterError):
    """There is no ``ai:start`` or ``ai:end`` in one of the two forms."""


class DuplicateMarkersError(WriterError):
    """More than one marker (start or end) in the note."""


class MarkerOrderError(WriterError):
    """The markers are in the wrong order (start after end)."""


class ConcurrentEditError(WriterError):
    """The file changed between reading (scan) and writing."""


class OutsideIntegrityError(VerificationError):
    """The SHA-256 hash of the outside differs before/after writing."""

    def __init__(self, expected: str, actual: str) -> None:
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"Hash del afuera difiere: expected={expected} actual={actual}"
        )


class OutsideByteMismatchError(VerificationError):
    """The outside differs byte by byte (even if the hashes matched)."""


class FrontmatterChangedError(VerificationError):
    """The ---...--- frontmatter block differs byte by byte."""


class FrontmatterSemanticMismatchError(VerificationError):
    """The frontmatter differs semantically (different YAML dict)."""


class InsideMismatchError(VerificationError):
    """The written inside does not match the validated synthesis."""


class MarkerCountError(VerificationError):
    """After writing, the markers are not exactly one of each."""


class HeadingsChangedError(VerificationError):
    """A required heading disappeared after writing."""


class WikilinksChangedError(VerificationError):
    """The outside wikilinks changed after writing."""


class WriteFailedError(WriterError):
    """Generic write failure (after a restore attempt or IO)."""

    def __init__(self, path: Path, reason: Any = None) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Escritura fallida en {path}: {reason!r}")


# ---------------------------------------------------------------------------
# Newlines
# ---------------------------------------------------------------------------


def detect_newline(text: str) -> str:
    """Detects the dominant line ending of the file: ``\\r\\n`` or ``\\n``."""
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def normalize_newlines(text: str, target: str) -> str:
    """Unifies everything to ``\\n`` and then converts to the ``target`` style."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if target == "\r\n":
        text = text.replace("\n", "\r\n")
    return text


# ---------------------------------------------------------------------------
# Markers and block
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MarkerSpan:
    """Position of the ``ai:start``/``ai:end`` block in the note."""

    start_line: int      # line index of the start marker
    end_line: int        # line index of the end marker
    inside_start: int    # first line of the inside (excluding the start)
    inside_end: int      # last line of the inside (excluding the end)
    raw_inside: str      # current text of the inside (with original newlines)


def find_markers(
    text: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> MarkerSpan | None:
    """Looks for exactly one start and one end, in that order. None if invalid."""
    lines = text.splitlines(keepends=True)
    starts = [i for i, ln in enumerate(lines) if marker_start in ln]
    ends = [i for i, ln in enumerate(lines) if marker_end in ln]
    if len(starts) != 1 or len(ends) != 1:
        return None
    if starts[0] >= ends[0]:
        return None
    s, e = starts[0], ends[0]
    return MarkerSpan(
        start_line=s,
        end_line=e,
        inside_start=s + 1,
        inside_end=e,
        raw_inside="".join(lines[s + 1 : e]),
    )


def count_markers(
    text: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> tuple[int, int]:
    """Number of start/end markers in the note (substring search)."""
    return (text.count(marker_start), text.count(marker_end))


def replace_inside(
    text: str,
    span: MarkerSpan,
    new_inside: str,
    newline: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> str:
    """Replaces ONLY the inside of the block; the markers stay verbatim.

    - The new inside is normalized to the file's newline.
    - If the inside is left empty, an empty line stays between the markers.
    """
    del marker_start, marker_end  # they respect the design's signature
    lines = text.splitlines(keepends=True)
    before = "".join(lines[: span.start_line + 1])   # includes the start line
    after = "".join(lines[span.end_line :])          # from the end line on
    inside = normalize_newlines(new_inside, newline) if new_inside else ""
    if inside and not inside.endswith(newline):
        inside += newline
    if not inside:
        inside = newline  # leaves an empty line between markers
    return before + inside + after


# ---------------------------------------------------------------------------
# Hash of the outside (integrity)
# ---------------------------------------------------------------------------


def sha256(text: str) -> str:
    """SHA-256 hex of a UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def extract_outside(
    text: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> str:
    """ALL the text EXCEPT the inside of the block (the markers are included).

    Raises ``MissingMarkersError`` if the note has no valid block.
    """
    span = find_markers(text, marker_start, marker_end)
    if span is None:
        raise MissingMarkersError(
            "extract_outside requiere un bloque ai:start/ai:end valido"
        )
    lines = text.splitlines(keepends=True)
    before = "".join(lines[: span.inside_start])  # incluye marcador start
    after = "".join(lines[span.inside_end :])     # includes the end marker onwards
    return before + after


def content_hash_outside(
    text: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> str | None:
    """SHA-256 of the outside; None if the note has no valid block."""
    span = find_markers(text, marker_start, marker_end)
    if span is None:
        return None
    return sha256(extract_outside(text, marker_start, marker_end))


def content_hash_inside(
    text: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> str | None:
    """SHA-256 of the current inside of the block; None if there is no block."""
    span = find_markers(text, marker_start, marker_end)
    if span is None:
        return None
    normalized = span.raw_inside.replace("\r\n", "\n").replace("\r", "\n")
    return sha256(normalized)


def verify_outside_integrity(
    original_text: str,
    written_text: str,
    outside_hash_before: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> str:
    """Verifies that the outside did not change: hash before/after + byte by byte.

    Returns the hash of the outside observed in ``written_text``.
    """
    outside_after = extract_outside(written_text, marker_start, marker_end)
    outside_hash_after = sha256(outside_after)
    if outside_hash_after != outside_hash_before:
        raise OutsideIntegrityError(
            expected=outside_hash_before, actual=outside_hash_after
        )
    # Additional byte-by-byte verification (not only the hash).
    if extract_outside(original_text, marker_start, marker_end) != outside_after:
        raise OutsideByteMismatchError(
            "El afuera difiere byte a byte entre el original y lo escrito"
        )
    return outside_hash_after


# ---------------------------------------------------------------------------
# Frontmatter (verification only; it is never rewritten)
# ---------------------------------------------------------------------------

_FM_DELIM = re.compile(r"^---\s*$")


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Returns ``(frontmatter_dict, body_without_frontmatter)``.

    ``(None, text)`` if there is no frontmatter. Raises
    ``models.InvalidFrontmatterError`` if the YAML is invalid.
    """
    stripped = text.lstrip("\ufeff")
    lines = stripped.splitlines(keepends=True)
    if not lines or not _FM_DELIM.match(lines[0].rstrip("\r\n")):
        return None, text
    end_idx: int | None = None
    for i in range(1, len(lines)):
        if _FM_DELIM.match(lines[i].rstrip("\r\n")):
            end_idx = i
            break
    if end_idx is None:
        return None, text
    fm_text = "".join(lines[1:end_idx])
    body = "".join(lines[end_idx + 1 :])
    data = yaml.safe_load(fm_text)
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("El frontmatter no es un mapping YAML")
    return data, body


def extract_frontmatter_block(text: str) -> str | None:
    """Text of the ---...--- block inclusive, or None if there is no frontmatter."""
    stripped = text.lstrip("\ufeff")
    lines = stripped.splitlines(keepends=True)
    if not lines or not _FM_DELIM.match(lines[0].rstrip("\r\n")):
        return None
    for i in range(1, len(lines)):
        if _FM_DELIM.match(lines[i].rstrip("\r\n")):
            return "".join(lines[: i + 1])
    return None


def verify_frontmatter_preserved(original: str, written: str) -> None:
    """Frontmatter byte by byte + semantic comparison as a safety net.

    If the note had no frontmatter, none is added and there is nothing to
    verify (the outside was already verified byte by byte).
    """
    block_before = extract_frontmatter_block(original)
    if block_before is None:
        return
    block_after = extract_frontmatter_block(written)
    if block_before != block_after:
        raise FrontmatterChangedError(
            "El frontmatter difiere byte a byte entre el original y lo escrito"
        )
    # Safety net: semantic comparison of the YAML dict.
    try:
        fm_before, _ = parse_frontmatter(original)
        fm_after, _ = parse_frontmatter(written)
    except (ValueError, yaml.YAMLError):
        return  # invalid YAML is already covered by the byte-by-byte comparison
    if fm_before != fm_after:
        raise FrontmatterSemanticMismatchError(
            "El frontmatter difiere semanticamente (dict YAML distinto)"
        )


# ---------------------------------------------------------------------------
# Defense in depth: headings and wikilinks of the outside
# ---------------------------------------------------------------------------


def _accent_less(text: str) -> str:
    """Normalizes simple accents (enough for the vault's headings)."""
    replacements = str.maketrans(
        "áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN"
    )
    return text.translate(replacements)


def _norm_heading(text: str) -> str:
    return _accent_less(text).casefold().strip().strip("?¿!:")


def _heading_texts(text: str) -> list[str]:
    out = []
    for ln in text.splitlines():
        match = re.match(r"^#{1,6}\s+(.*)$", ln.rstrip("\r\n"))
        if match:
            out.append(_norm_heading(match.group(1)))
    return out


def verify_headings_preserved(
    original: str,
    written: str,
    required: Sequence[str] = REQUIRED_HEADINGS,
) -> None:
    """Verifies that the required headings of the original are still present."""
    original_headings = _heading_texts(original)
    written_headings = set(_heading_texts(written))
    for req in required:
        req_norm = _norm_heading(req)
        if not any(req_norm in h for h in original_headings):
            continue  # the original note never had it: nothing to preserve
        if not any(req_norm in h for h in written_headings):
            raise HeadingsChangedError(
                f"Heading obligatorio desaparecio tras escribir: {req!r}"
            )


_WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


def _wikilink_set(text: str) -> set[str]:
    links: set[str] = set()
    for group in _WIKILINK_RE.findall(text):
        target = group.split("|")[0].split("#")[0]
        target = target.strip()
        if target:
            links.add(target)
    return links


def verify_wikilinks_preserved(
    original: str,
    written: str,
    marker_start: str = MARKER_START_DEFAULT,
    marker_end: str = MARKER_END_DEFAULT,
) -> None:
    """The outside wikilinks (manual Relacionados section) do not change.

    Only the zone outside the ai:start/ai:end block is compared: the inside
    generated by AI may freely add/remove wikilinks (validated against
    concept.connections in the validation layer).
    """
    outside_before = extract_outside(original, marker_start, marker_end)
    outside_after = extract_outside(written, marker_start, marker_end)
    if _wikilink_set(outside_before) != _wikilink_set(outside_after):
        raise WikilinksChangedError(
            "Los wikilinks del afuera cambiaron tras escribir"
        )


# ---------------------------------------------------------------------------
# Rendering of the inside
# ---------------------------------------------------------------------------


def render_inside(synthesis: Synthesis, target_newline: str = "\n", run_id: str | None = None, concept_id: str | None = None) -> str:
    """Markdown of the validated synthesis, normalized to be inserted in the block.

    The synthesis arrives ALREADY validated (validation layer); the writer does not
    validate it again, it only normalizes it to the target file's newline style.
    If run_id is given, a traceability footer is added at the end of the block.
    """
    md = synthesis.markdown or ""
    out = normalize_newlines(md, target_newline).strip("\n")
    if run_id:
        from datetime import datetime, timezone
        pv = getattr(synthesis, "prompt_version", "") or ""
        footer = "\n\n<!-- trazabilidad: run_id=%s concept=%s written_at=%s prompt_version=%s -->" % (
            run_id, concept_id or getattr(synthesis, "concept_id", ""), datetime.now(timezone.utc).isoformat(), pv,
        )
        out = out + footer
    return out


# ---------------------------------------------------------------------------
# SafeWriter
# ---------------------------------------------------------------------------


@dataclass
class DiffResult:
    """Result of the dry-run mode: proposed diff without writing anything."""

    path: Path
    original: str
    proposed: str
    inside_before: str
    inside_after: str
    newline: str
    outside_hash: str  # sha of the outside before and after (dry-run invariant)

    def unified_diff(self, context: int = 2) -> str:
        return "\n".join(
            difflib.unified_diff(
                self.original.splitlines(),
                self.proposed.splitlines(),
                fromfile=f"{self.path} (original)",
                tofile=f"{self.path} (propuesto)",
                lineterm="",
                n=context,
            )
        )


class SafeWriter:
    """Atomic write + backup + verification. The only piece that touches the vault."""

    def __init__(
        self,
        config: Any = None,
        vault_root: Path | str | None = None,
        workdir: Path | str | None = None,
        run_id: str | None = None,
    ) -> None:
        self.config = config
        self.vault_root = Path(vault_root) if vault_root is not None else None
        self.run_id = run_id
        wd = (
            workdir
            or _cfg(config, "workdir", default=None)
            or Path.cwd() / "workdir"
        )
        self.workdir = Path(wd)
        self.backup_root = self.workdir / "backups"
        self.tmp_root = self.workdir / "tmp"  # same filesystem as the vault
        self.marker_start = str(
            _cfg(config, "markers", "start", default=MARKER_START_DEFAULT)
        )
        self.marker_end = str(
            _cfg(config, "markers", "end", default=MARKER_END_DEFAULT)
        )

    # -- API principal ------------------------------------------------------

    def write_concept(
        self,
        concept: ConceptMeta,
        synthesis: Synthesis,
        dry_run: bool = False,
    ) -> WriteResult | DiffResult:
        """Writes the validated synthesis inside the ai:start/ai:end block.

        Flow: read bytes -> validate markers -> hash of the outside before ->
        detect a concurrent edit -> build the new text ->
        (dry-run: return the diff) -> backup -> atomic write ->
        verification re-reading from disk (on failure: restore + error).
        """
        path = Path(concept.note_path)

        # 1. Read the whole note as bytes and decode UTF-8 (the BOM is preserved).
        raw_bytes = path.read_bytes()
        original_text = raw_bytes.decode("utf-8")
        newline = detect_newline(original_text)

        # 2. Validate markers (they fail with a typed and precise error).
        span = find_markers(original_text, self.marker_start, self.marker_end)
        if span is None:
            self._raise_marker_error(original_text)

        # 3. Hash of the outside BEFORE.
        outside_hash_before = sha256(
            extract_outside(original_text, self.marker_start, self.marker_end)
        )

        # 4. Detect a concurrent edit (mtime/hash between the scan and now).
        if self.concurrent_edit_detected(
            path,
            mtime_at_read=concept.mtime_at_read,
            outside_hash_at_read=(
                concept.outside_hash_at_read or concept.content_hash_outside
            ),
        ):
            raise ConcurrentEditError(
                f"La nota {path} cambio entre la lectura y la escritura"
            )

        # 5. Build the new text ONLY inside the block.
        new_inside = render_inside(synthesis, target_newline=newline, run_id=self.run_id, concept_id=concept.id)
        new_text = replace_inside(
            original_text, span, new_inside, newline,
            self.marker_start, self.marker_end,
        )
        # In-memory pre-check before touching the disk.
        verify_outside_integrity(
            original_text, new_text, outside_hash_before,
            self.marker_start, self.marker_end,
        )

        # 6. Dry-run: proposed diff, without backup or write.
        if dry_run:
            return DiffResult(
                path=path,
                original=original_text,
                proposed=new_text,
                inside_before=span.raw_inside,
                inside_after=new_inside,
                newline=newline,
                outside_hash=outside_hash_before,
            )

        # 7. Backup BEFORE writing.
        backup_path = self.backup(path, concept.id)

        # 8. Atomic write (temp on the same filesystem + os.replace).
        try:
            tmp_path = self._atomic_write(path, new_text)
        except OSError as exc:
            # The replace failed before touching the target: the original note
            # stayed intact (os.replace is atomic); no restore is needed.
            raise WriteFailedError(path, reason=exc) from exc

        # 9. Verify by RE-READING from disk (do not trust the buffer).
        try:
            self._verify(
                path, original_text, new_text,
                outside_hash_before, new_inside, concept,
            )
        except VerificationError as exc:
            # Restore the backup byte by byte (preserves mtime) and fail.
            self.restore(path, backup_path)
            tmp_path.unlink(missing_ok=True)
            raise WriteFailedError(path, reason=exc) from exc

        return WriteResult(
            path=path,
            backup_path=backup_path,
            outside_hash=outside_hash_before,
            inside_hash=content_hash_inside(new_text),
            written_at=now_iso(),
            success=True,
            concept_id=getattr(concept, "id", None),
            ai_block_hash=sha256(new_inside),
            outside_block_hash_before=outside_hash_before,
            outside_block_hash_after=outside_hash_before,
            verified=True,
        )

    # -- Backup / restore ---------------------------------------------------

    def backup(self, path: Path, concept_id: str) -> Path:
        """Byte-by-byte copy with preserved mtime in workdir/backups/<id>/."""
        dest_dir = self.backup_root / concept_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{path.name}.{now_iso_compact()}.bak"
        shutil.copy2(path, dest)  # copy2 preserva mtime
        return dest

    def restore(self, path: Path, backup_path: Path) -> None:
        """Restores byte by byte from the backup (preserves mtime)."""
        shutil.copy2(backup_path, path)

    # Alias with the design's signature.
    _backup = backup
    _restore = restore

    # -- Escritura atomica ---------------------------------------------------

    def _atomic_write(self, path: Path, text: str) -> Path:
        """Writes to a tmp in the workdir and does ``os.replace`` to the target.

        Returns the path of the tmp (already renamed by ``os.replace``; the path
        itself no longer exists: it is only used for best-effort cleanup).
        """
        self.tmp_root.mkdir(parents=True, exist_ok=True)
        tmp = self.tmp_root / f"{path.name}.{uuid.uuid4().hex}.tmp"
        tmp.write_bytes(text.encode("utf-8"))  # bytes: control exacto
        os.replace(tmp, path)  # renombre atomico (mismo filesystem)
        return tmp

    # -- Detection of concurrent edits ---------------------------------------

    def concurrent_edit_detected(
        self,
        path: Path,
        mtime_at_read: float | None = None,
        outside_hash_at_read: str | None = None,
        mtime_epsilon: float = 0.001,
    ) -> bool:
        """True if the file changed between reading (scan) and now.

        - If the scan has a hash of the outside, it is the authoritative reference:
          a different hash (or a lost marker block) -> edit.
        - Without a hash, it falls back to the mtime with an epsilon (Obsidian
          sometimes touches the file without changing its content; ``shutil.copy2``
          preserves the mtime so that backups do not trigger false positives).
        """
        if outside_hash_at_read:
            # Bytes -> decode: without universal newline translation.
            text = self._read_text(path)
            current = content_hash_outside(
                text, self.marker_start, self.marker_end
            )
            if current != outside_hash_at_read:
                return True
            # Identical hash: the content of the outside did not change.
            return False
        if mtime_at_read is not None:
            return abs(path.stat().st_mtime - mtime_at_read) > mtime_epsilon
        return False

    # -- Faithful reading (bytes; without universal newline translation) -------

    @staticmethod
    def _read_text(path: Path) -> str:
        """Reads the file as bytes and decodes UTF-8.

        ``read_text`` uses universal newlines and translates ``\\r\\n`` -> ``\\n``;
        that would invalidate the hashes of the outside in CRLF notes. The rule of
        the layer is to hash \"what is on disk\".
        """
        return path.read_bytes().decode("utf-8")

    # -- Verificacion post-escritura ------------------------------------------

    def _verify(
        self,
        path: Path,
        original_text: str,
        new_text: str,
        outside_hash_before: str,
        new_inside: str,
        concept: ConceptMeta,
    ) -> None:
        """Verifies what was written by re-reading from disk; raises VerificationError."""
        del new_text, concept  # reserved for the design's contract
        written = self._read_text(path)

        # a) hash of the outside before/after + byte by byte.
        verify_outside_integrity(
            original_text, written, outside_hash_before,
            self.marker_start, self.marker_end,
        )

        # b) there is still exactly one marker of each.
        span = find_markers(written, self.marker_start, self.marker_end)
        if span is None or count_markers(
            written, self.marker_start, self.marker_end
        ) != (1, 1):
            raise MarkerCountError(
                f"Tras escribir, los marcadores no son 1/1 en {path}"
            )

        # c) the inside matches the validated synthesis.
        expected_inside = normalize_newlines(new_inside, "\n").strip("\n")
        actual_inside = normalize_newlines(span.raw_inside, "\n").strip("\n")
        if actual_inside != expected_inside:
            raise InsideMismatchError(
                "El interior escrito no coincide con la sintesis validada"
            )

        # d) frontmatter byte by byte (+ semantic comparison as a safety net).
        verify_frontmatter_preserved(original_text, written)

        # e) defense in depth: headings and wikilinks of the outside.
        verify_headings_preserved(original_text, written)
        verify_wikilinks_preserved(original_text, written, self.marker_start, self.marker_end)

    # -- Marker diagnosis ----------------------------------------------------

    def _raise_marker_error(self, text: str) -> None:
        """Turns ``find_markers -> None`` into the precise typed error."""
        n_start, n_end = count_markers(text, self.marker_start, self.marker_end)
        if n_start > 1 or n_end > 1:
            raise DuplicateMarkersError(
                f"Marcadores duplicados: start={n_start} end={n_end}"
            )
        if n_start >= 1 and n_end >= 1:
            raise MarkerOrderError(
                "Los marcadores estan en orden incorrecto (start tras end)"
            )
        raise MissingMarkersError(
            f"La nota no tiene el bloque: start={n_start} end={n_end}"
        )


# ---------------------------------------------------------------------------
# Integration with state.py (Layer 2): written/completed transitions
# ---------------------------------------------------------------------------


def record_write_result(state: ConceptState, result: WriteResult) -> None:
    """Saves the write result in the ``phase_data`` of the state."""
    state.phase_data["write_result"] = {
        "backup_path": str(result.backup_path) if result.backup_path else None,
        "outside_hash": result.outside_hash,
        "inside_hash": result.inside_hash,
        "written_at": result.written_at,
        "writer_version": WRITER_VERSION,
    }


def mark_written(
    state: ConceptState,
    result: WriteResult,
    workdir: Any = None,
    config: Any = None,
) -> ConceptState:
    """Transition ``validated -> written`` (idempotent if it is already written).

    Persists with ``save_state`` (atomic: temp + replace, done by state.py).
    """
    if state.status not in (ConceptStatus.WRITTEN, ConceptStatus.COMPLETED):
        state.transition_to(ConceptStatus.WRITTEN, checkpoint="writing")
    record_write_result(state, result)
    save_state(state, workdir=workdir, config=config)
    return state


def mark_completed(
    state: ConceptState,
    workdir: Any = None,
    config: Any = None,
) -> ConceptState:
    """Transition ``written -> completed`` (idempotent if it is already completed)."""
    if state.status == ConceptStatus.COMPLETED:
        return state
    state.transition_to(ConceptStatus.COMPLETED, checkpoint="writing")
    save_state(state, workdir=workdir, config=config)
    return state


def mark_writing_failed(
    state: ConceptState,
    error: BaseException,
    workdir: Any = None,
    config: Any = None,
) -> ConceptState:
    """Marks ``failed`` in the writing phase (the writer already restored the backup)."""
    msg = f"{type(error).__name__}: {error}"
    if state.status == ConceptStatus.FAILED:
        state.error = msg
        state.checkpoint = "writing"
        save_state(state, workdir=workdir, config=config)
        return state
    try:
        state.transition_to(
            ConceptStatus.FAILED, checkpoint="writing", error=msg, clear_error=False,
        )
    except InvalidTransitionError:
        # E.g. from needs_review there is no direct exit to failed: it is not silenced.
        raise
    save_state(state, workdir=workdir, config=config)
    return state


def writing_phase(
    concept: ConceptMeta,
    synthesis: Synthesis,
    state: ConceptState | None = None,
    config: Any = None,
    workdir: Any = None,
    dry_run: bool = False,
    writer: SafeWriter | None = None,
    run_id: str | None = None,
) -> ConceptState:
    """Writing phase: writer + state transitions (written/completed).

    - With ``dry_run``: generates the diff without writing or changing the state.
    - If the write is OK: ``validated -> written -> completed``, persisting at
      each transition, with ``phase_data["write_result"]``.
    - If it fails: the writer already restored the backup; state -> ``failed`` and
      the error propagates (the orchestrator decides on the retry).
    """
    concept_id = concept.id
    if state is None:
        state = (
            load_state(concept_id, workdir=workdir, config=config)
            or ConceptState(concept_id=concept_id)
        )
    # Idempotency: a completed concept is not written again (hash of the outside).
    if state.status == ConceptStatus.COMPLETED and not dry_run:
        return state

    if writer is None:
        writer = SafeWriter(config=config, workdir=workdir, run_id=run_id)

    try:
        result = writer.write_concept(concept, synthesis, dry_run=dry_run)
    except Exception as exc:  # noqa: BLE001 - toda falla de la fase -> failed
        if not dry_run:  # the state does not change in dry-run
            mark_writing_failed(state, exc, workdir=workdir, config=config)
        raise

    # Dry-run returns a diff (DiffResult) and does not touch the state.
    if dry_run or isinstance(result, DiffResult):
        return state

    state = mark_written(state, result, workdir=workdir, config=config)
    # Layer I: the step to completed is decided in the runner after checking the DoD.
    # Here it is only marked written; mark_completed is called conditionally.
    return state


__all__ = [
    "WRITER_VERSION",
    "MARKER_START_DEFAULT",
    "MARKER_END_DEFAULT",
    "REQUIRED_HEADINGS",
    "MarkerSpan",
    "DiffResult",
    "SafeWriter",
    "find_markers",
    "count_markers",
    "replace_inside",
    "extract_outside",
    "content_hash_outside",
    "content_hash_inside",
    "sha256",
    "detect_newline",
    "normalize_newlines",
    "parse_frontmatter",
    "extract_frontmatter_block",
    "verify_frontmatter_preserved",
    "verify_headings_preserved",
    "verify_wikilinks_preserved",
    "verify_outside_integrity",
    "render_inside",
    "writing_phase",
    "mark_written",
    "mark_completed",
    "mark_writing_failed",
    "record_write_result",
    "WriterError",
    "VerificationError",
    "MissingMarkersError",
    "DuplicateMarkersError",
    "MarkerOrderError",
    "ConcurrentEditError",
    "OutsideIntegrityError",
    "OutsideByteMismatchError",
    "FrontmatterChangedError",
    "FrontmatterSemanticMismatchError",
    "InsideMismatchError",
    "MarkerCountError",
    "HeadingsChangedError",
    "WikilinksChangedError",
    "WriteFailedError",
]
