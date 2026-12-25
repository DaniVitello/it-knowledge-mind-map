# -*- coding: utf-8 -*-
"""C0 — Inventario y clasificacion (capa L1).

Entrada: rutas del vault y del material crudo del Journey; publish.config.
Salida: inventory.json. Todo elemento nace `private`. Los escaneos producen
SENALES, nunca decisiones. No parsea contenido ni decide publicacion.

Aborta: configuracion invalida; archivo ilegible; hash que cambia durante la corrida.
Reporta: cobertura por origen; senales halladas; elementos sin clasificar.
"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import List

from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import vault_tree_hash, sha256_bytes, sha256_text

from .publish_config import PublishConfig
from .schemas import Inventory, InventoryItem, InventorySummary, ScanSignal

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?<!\d)(\+?\d[\d\s().-]{7,}\d)(?!\d)")
ABS_PATH_RE = re.compile(r"(?<![\w])/(?:home|Users|root|var|etc|opt|mnt)/[^\s\)\]\}]+")
WINDOWS_PATH_RE = re.compile(r"[A-Za-z]:\\(?:Users|Windows|Program Files)[^\s\)\]\}]*")
URL_RE = re.compile(r"https?://[^\s\)\]\}>\"']+")
PRIVATE_URL_RE = re.compile(r"(localhost|127\.0\.0\.1|192\.168\.|10\.|172\.(?:1[6-9]|2\d|3[01])\.)")


def _text_signals(text: str, config: PublishConfig) -> List[ScanSignal]:
    """Escaneos que producen senales, no decisiones."""
    out: List[ScanSignal] = []
    for pattern in config.scan_patterns:
        for m in re.finditer(pattern, text):
            out.append(ScanSignal(kind="secret_pattern", excerpt=text[max(0, m.start() - 20):m.end() + 20]))
    for m in EMAIL_RE.finditer(text):
        out.append(ScanSignal(kind="email", excerpt=m.group(0)))
    for m in PHONE_RE.finditer(text):
        out.append(ScanSignal(kind="phone", excerpt=m.group(0)))
    for m in ABS_PATH_RE.finditer(text):
        out.append(ScanSignal(kind="absolute_path", excerpt=m.group(0)))
    for m in WINDOWS_PATH_RE.finditer(text):
        out.append(ScanSignal(kind="system_path", excerpt=m.group(0)))
    for m in URL_RE.finditer(text):
        url = m.group(0).rstrip(".,);")
        if PRIVATE_URL_RE.search(url):
            out.append(ScanSignal(kind="private_url", excerpt=url))
    return out


def _file_type(path: Path) -> str:
    if path.suffix.lower() in (".md", ".markdown"):
        return "markdown"
    if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"):
        return "image"
    return "otro"


def _iter_files(roots: List[str], config: PublishConfig) -> List[Path]:
    seen = set()
    out: List[Path] = []
    for root in roots:
        base = Path(root)
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            rel = p.relative_to(base).as_posix()
            if any(Path(rel).match(pat) for pat in config.exclude):
                continue
            # include: si no coincide con ninguno, se excluye
            if config.include and not any(Path(rel).match(pat) for pat in config.include):
                continue
            key = str(p.resolve())
            if key in seen:
                continue
            seen.add(key)
            out.append(p)
    return sorted(out, key=lambda p: str(p))


def build_inventory(config: PublishConfig) -> Inventory:
    """Inventaria y clasifica. Todo nace private. Solo lectura."""
    if not config.vault_root:
        raise AbortStage("invalid_config", stage="C0", detail={"motivo": "vault_root vacio"})

    roots = [config.vault_root] + list(config.journey_raw_roots)
    hash_before = vault_tree_hash(config.vault_root)
    files = _iter_files(roots, config)

    items: List[InventoryItem] = []
    for p in files:
        try:
            raw = p.read_bytes()
        except OSError as exc:
            raise AbortStage("unreadable_file", stage="C0",
                             detail={"archivo": str(p), "motivo": str(exc)}) from exc
        relation_type = _file_type(p)
        signals: List[ScanSignal] = []
        if relation_type == "markdown":
            try:
                signals = _text_signals(raw.decode("utf-8", errors="replace"), config)
            except Exception:
                signals = []
        items.append(InventoryItem(
            id_temporal=sha256_text(str(p))[:16],
            hash_de_ruta=sha256_text(str(p.relative_to(Path(config.vault_root).parent))
                                     if str(p).startswith(config.vault_root) else str(p)),
            tipo=relation_type,
            sha256=sha256_bytes(raw),
            clasificacion="private",
            signals=signals,
        ))

    hash_after = vault_tree_hash(config.vault_root)
    if hash_after != hash_before:
        raise AbortStage("vault_modified", stage="C0",
                         detail={"hash_antes": hash_before, "hash_despues": hash_after})

    by_type = Counter(i.tipo for i in items)
    by_classification = Counter(i.clasificacion for i in items)
    by_origin = Counter()
    for p in files:
        base = Path(config.vault_root)
        try:
            rel = p.relative_to(base)
            by_origin[rel.parts[0] if len(rel.parts) > 1 else "(raiz)"] += 1
        except ValueError:
            by_origin["(journey)"] += 1

    summary = InventorySummary(
        total=len(items),
        por_tipo=dict(sorted(by_type.items())),
        por_clasificacion=dict(sorted(by_classification.items())),
        con_senales=sum(1 for i in items if i.signals),
        por_origen=dict(sorted(by_origin.items())),
    )
    return Inventory(items=items, summary=summary, vault_hash=hash_before)
