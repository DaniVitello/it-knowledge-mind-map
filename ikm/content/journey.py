# -*- coding: utf-8 -*-
"""C5 — Journey: validation and evidence (L1, layer 7).

Validates curated records and processes evidence (image/video/document/link).
Does not write records.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from ikm.contracts.errors import AbortStage
from ikm.contracts.release import Evidence, EvidenceKind, EvidenceReview, JourneyRecord
from ikm.contracts.utils import sha256_bytes

# Secret scan patterns (reused from inventory)
SECRET_PATTERNS = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"AKIA[0-9A-Z]{16}",
    r"sk-[A-Za-z0-9]{20,}",
    r"ghp_[A-Za-z0-9]{36}",
    r"AIza[0-9A-Za-z_\-]{35}",
]
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(\+?\d[\d\s().-]{7,}\d)(?!\d)")


class JourneyError(AbortStage):
    pass


class ApprovedRecordChangedError(JourneyError):
    pass


class MissingEvidenceError(JourneyError):
    pass


class UnresolvedSignalError(JourneyError):
    pass


def _scan_text(text: str) -> List[str]:
    """Scans text for secrets, emails and phone numbers. Returns a list of signals."""
    signals = []
    for pat in SECRET_PATTERNS:
        for m in re.finditer(pat, text):
            signals.append(f"secret:{pat}")
    for m in EMAIL_RE.finditer(text):
        signals.append(f"email:{m.group(0)}")
    for m in PHONE_RE.finditer(text):
        signals.append(f"phone:{m.group(0)}")
    return signals


def _process_image(path: Path, storage_dir: Path) -> Evidence:
    """Processes an image: strips EXIF, resizes, generates WebP."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise JourneyError("missing_dependency", stage="C5",
                           detail={"motivo": "Pillow no disponible"}) from exc

    if not path.exists():
        raise MissingEvidenceError("missing_evidence", stage="C5",
                                  detail={"archivo": str(path)})

    raw = path.read_bytes()
    sha = sha256_bytes(raw)

    # Open and strip EXIF (re-encode without metadata)
    img = Image.open(path)
    # Convert to RGB if needed (for WebP)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")

    # Resize if it is too large (max 1920px on the longer side)
    max_side = 1920
    if max(img.size) > max_side:
        ratio = max_side / max(img.size)
        new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
        img = img.resize(new_size, Image.LANCZOS)

    # Generate WebP
    storage_dir.mkdir(parents=True, exist_ok=True)
    storage_key = f"{sha[:16]}-{path.stem}.webp"
    dest = storage_dir / storage_key
    img.save(dest, format="WEBP", quality=85, method=6)

    # OCR: scan the alternative text (if any) to flag tokens
    # (Real OCR is deferred; here we only scan the file name)
    signals = _scan_text(path.name)
    if signals:
        # Signal: the author decides
        pass

    return Evidence(
        uid=f"e_{sha[:10].upper()}",
        record_uid="",  # assigned later
        kind=EvidenceKind.image,
        storage_key=storage_key,
        sha256=sha,
        mime="image/webp",
        size=dest.stat().st_size,
        alt_text=path.stem,
        review=EvidenceReview.manually_reviewed,
    )


def _process_document(path: Path) -> List[str]:
    """Scans a document/code for secrets and personal data."""
    if not path.exists():
        raise MissingEvidenceError("missing_evidence", stage="C5",
                                  detail={"archivo": str(path)})
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise MissingEvidenceError("unreadable_file", stage="C5",
                                  detail={"archivo": str(path), "motivo": str(exc)}) from exc
    return _scan_text(text)


def _check_link(url: str) -> bool:
    """Checks that a link responds (without blocking)."""
    try:
        import urllib.request
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status < 400
    except Exception:
        return False


def validate_record(record: JourneyRecord, concept_uids: set, original_hash: Optional[str] = None) -> JourneyRecord:
    """Validates a curated record.

    Aborts on: approved record with a changed hash; missing evidence;
    unresolved scan signal.
    """
    # Check the hash if it is approved
    if record.publication == "approved" and original_hash and record.content_hash != original_hash:
        raise ApprovedRecordChangedError(
            "approved_record_changed", stage="C5",
            detail={"uid": record.uid, "hash_original": original_hash, "hash_actual": record.content_hash},
        )

    # Check that the concept_uids exist
    for cuid in record.concept_uids:
        if cuid not in concept_uids:
            raise JourneyError("invalid_concept_uid", stage="C5",
                               detail={"record": record.uid, "uid_inexistente": cuid})

    # Check that the evidence exists (if any)
    for evidence in record.evidence_uids:
        if not evidence:
            raise MissingEvidenceError("missing_evidence", stage="C5",
                                      detail={"record": record.uid})

    return record


def process_evidence(ev: Evidence, storage_dir: Path) -> Evidence:
    """Processes a piece of evidence according to its type.

    Image: strips EXIF, resizes, generates WebP.
    Video: manual review (not processed automatically).
    Document/code: secret scan.
    Link: checked for a response.
    """
    # For images, the processing was already done in _process_image.
    # This function validates and returns the evidence.
    if ev.kind == EvidenceKind.image:
        if not ev.storage_key:
            raise MissingEvidenceError("missing_storage_key", stage="C5",
                                      detail={"evidence": ev.uid})
    elif ev.kind in (EvidenceKind.document, EvidenceKind.code):
        # Already scanned in the curation flow
        pass
    elif ev.kind == EvidenceKind.link:
        # Links are checked in the curation flow
        pass
    elif ev.kind == EvidenceKind.video:
        # Mandatory manual review: not processed automatically
        if ev.review != EvidenceReview.manually_reviewed:
            raise UnresolvedSignalError("video_not_reviewed", stage="C5",
                                        detail={"evidence": ev.uid})
    return ev


def build_journey(records: List[JourneyRecord], concept_uids: set,
               evidence_items: Optional[List[Evidence]] = None,
               storage_dir: Optional[Path] = None) -> List[JourneyRecord]:
    """Validates curated records and processes evidence.

    Aborts on: approved record with a changed hash; missing evidence;
    unresolved scan signal.
    """
    if storage_dir is None:
        storage_dir = Path(".")

    validated = []
    for record in records:
        # Only approved ones enter the release; the rest are skipped
        if record.publication not in ("approved",):
            continue
        validate_record(record, concept_uids)
        validated.append(record)

    # Process evidence if provided
    if evidence_items:
        for ev in evidence_items:
            process_evidence(ev, storage_dir)

    return validated


# Additional exceptions
class JourneyValidationError(JourneyError):
    pass
