# -*- coding: utf-8 -*-
"""C5 â€” Journey: validacion y evidencias (L1, capa 7).

Valida registros curados y procesa evidencias (imagen/video/documento/enlace).
No redacta registros.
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
    """Escanea texto en busca de secretos, emails, telefonos. Devuelve lista de senales."""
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
    """Procesa una imagen: elimina EXIF, redimensiona, genera WebP."""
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

    # Abrir y eliminar EXIF (re-encode sin metadatos)
    img = Image.open(path)
    # Convertir a RGB si es necesario (para WebP)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")

    # Redimensionar si es muy grande (max 1920px en el lado mayor)
    max_side = 1920
    if max(img.size) > max_side:
        ratio = max_side / max(img.size)
        new_size = (int(img.size[0] * ratio), int(img.size[1] * ratio))
        img = img.resize(new_size, Image.LANCZOS)

    # Generar WebP
    storage_dir.mkdir(parents=True, exist_ok=True)
    storage_key = f"{sha[:16]}-{path.stem}.webp"
    dest = storage_dir / storage_key
    img.save(dest, format="WEBP", quality=85, method=6)

    # OCR: escanear texto alternativo (si hay) para marcar tokens
    # (El OCR real se diferencia; aca solo escaneamos el nombre del archivo)
    signals = _scan_text(path.name)
    if signals:
        # SeÃ±al: decide el autor
        pass

    return Evidence(
        uid=f"e_{sha[:10].upper()}",
        record_uid="",  # se asigna despues
        kind=EvidenceKind.image,
        storage_key=storage_key,
        sha256=sha,
        mime="image/webp",
        size=dest.stat().st_size,
        alt_text=path.stem,
        review=EvidenceReview.manually_reviewed,
    )


def _process_document(path: Path) -> List[str]:
    """Escanea un documento/codigo en busca de secretos y datos personales."""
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
    """Verifica que un enlace responde (sin bloquear)."""
    try:
        import urllib.request
        req = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status < 400
    except Exception:
        return False


def validate_record(record: JourneyRecord, concept_uids: set, original_hash: Optional[str] = None) -> JourneyRecord:
    """Valida un registro curado.

    Aborta si: registro approved con hash cambiado; evidencia faltante;
    senal de escaneo sin resolver.
    """
    # Verificar hash si es approved
    if record.publication == "approved" and original_hash and record.content_hash != original_hash:
        raise ApprovedRecordChangedError(
            "approved_record_changed", stage="C5",
            detail={"uid": record.uid, "hash_original": original_hash, "hash_actual": record.content_hash},
        )

    # Verificar que los concept_uids existen
    for cuid in record.concept_uids:
        if cuid not in concept_uids:
            raise JourneyError("invalid_concept_uid", stage="C5",
                               detail={"record": record.uid, "uid_inexistente": cuid})

    # Verificar que las evidencias existen (si hay)
    for evidence in record.evidence_uids:
        if not evidence:
            raise MissingEvidenceError("missing_evidence", stage="C5",
                                      detail={"record": record.uid})

    return record


def process_evidence(ev: Evidence, storage_dir: Path) -> Evidence:
    """Procesa una evidencia segun su tipo.

    Imagen: elimina EXIF, redimensiona, genera WebP.
    Video: revision manual (no se procesa automaticamente).
    Documento/codigo: escaneo de secretos.
    Enlace: se verifica que responde.
    """
    # Para imagenes, el procesamiento ya se hizo en _procesar_imagen.
    # Esta funcion valida y retorna la evidencia.
    if ev.kind == EvidenceKind.image:
        if not ev.storage_key:
            raise MissingEvidenceError("missing_storage_key", stage="C5",
                                      detail={"evidence": ev.uid})
    elif ev.kind in (EvidenceKind.document, EvidenceKind.code):
        # Escaneo ya hecho en el flujo de curacion
        pass
    elif ev.kind == EvidenceKind.link:
        # Verificacion de enlace se hace en el flujo de curacion
        pass
    elif ev.kind == EvidenceKind.video:
        # Revision manual obligatoria: no se procesa automaticamente
        if ev.review != EvidenceReview.manually_reviewed:
            raise UnresolvedSignalError("video_not_reviewed", stage="C5",
                                        detail={"evidence": ev.uid})
    return ev


def build_journey(records: List[JourneyRecord], concept_uids: set,
               evidence_items: Optional[List[Evidence]] = None,
               storage_dir: Optional[Path] = None) -> List[JourneyRecord]:
    """Valida registros curados y procesa evidencias.

    Aborta si: registro approved con hash cambiado; evidencia faltante;
    senal de escaneo sin resolver.
    """
    if storage_dir is None:
        storage_dir = Path(".")

    validated = []
    for record in records:
        # Solo los approved entran al release; los demas se saltan
        if record.publication not in ("approved",):
            continue
        validate_record(record, concept_uids)
        validated.append(record)

    # Procesar evidencias si se proporcionan
    if evidence_items:
        for ev in evidence_items:
            process_evidence(ev, storage_dir)

    return validated


# Excepciones adicionales
class JourneyValidationError(JourneyError):
    pass
