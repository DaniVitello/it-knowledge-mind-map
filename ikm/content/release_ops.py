# -*- coding: utf-8 -*-
"""Operations on releases: read, write, compare and publish.

A published release is the source when the vault is not at hand: it can be
enriched and republished without the notes. Publishing ALWAYS goes through the
health comparison: a worse map does not replace a better one without an explicit order.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ikm.content.gaps import compare_knowledge
from ikm.content.graph_health import compare, measure
from ikm.content.package import (
    HashMismatchError, compute_release_id, package_release, write_release_files, save_manifest,
)
from ikm.content.release_files import serialize_json
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import atomic_write, sha256_bytes, sha256_file

REPO = Path(__file__).resolve().parents[2]
PUBLISHED_DIR = REPO / "ikm" / "web" / "public" / "release"


class PublishBlockedError(AbortStage):
    pass


def read_release(directory: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(manifest, files) of a release, with every hash verified."""
    directory = Path(directory)
    path = directory / "manifest.json"
    if not path.is_file():
        raise AbortStage("release_not_found", stage="release", detail={"directorio": str(directory)})
    manifest = json.loads(path.read_text(encoding="utf-8"))
    payloads: Dict[str, Any] = {}
    for f in manifest["files"]:
        p = directory / f["path"]
        if not p.is_file() or sha256_file(p) != f["sha256"]:
            raise HashMismatchError("hash_mismatch", stage="release", detail={"archivo": f["path"]})
        payloads[f["path"]] = json.loads(p.read_text(encoding="utf-8"))
    return manifest, payloads


def write_release(payloads: Dict[str, Any], workdir: Path, vault_hash: str) -> Dict[str, Any]:
    """C9: writes `workdir/releases/<release_id>/` and verifies it against disk."""
    release_id = compute_release_id(
        [{"path": p, "sha256": sha256_bytes(serialize_json(o))} for p, o in payloads.items()])
    target = Path(workdir) / "releases" / release_id
    files = write_release_files(target, payloads)
    n = payloads["release.json"]["counts"]
    manifest = package_release(
        workdir=workdir, concepts=n["concepts"], areas=n["areas"], relations=n["relations"],
        journey_records=n.get("journey_records", 0), evidence_items=n.get("evidence", 0), chunks=n["chunks"],
        files=files, release_dir=target)
    if manifest["release_id"] != release_id:
        raise HashMismatchError("release_id_mismatch", stage="C9",
                                detail={"predicho": release_id, "real": manifest["release_id"]})
    manifest["vault_hash"] = vault_hash
    save_manifest(workdir, manifest)
    return manifest


def health(payloads: Dict[str, Any]) -> Dict[str, Any]:
    return measure([c["uid"] for c in payloads["release.json"]["concepts"]], payloads["relations.json"])


def differences(before: Dict[str, Any], now: Dict[str, Any]) -> Dict[str, Any]:
    def concepts(p: Dict[str, Any]) -> Dict[str, str]:
        return {c["uid"]: c["title"] for c in p["release.json"]["concepts"]}

    def pairs(p: Dict[str, Any]) -> Dict[frozenset, Dict[str, Any]]:
        return {frozenset((r["source_uid"], r["target_uid"])): r for r in p["relations.json"]}

    ca, cb, ra, rb = concepts(before), concepts(now), pairs(before), pairs(now)
    titles = {**ca, **cb}

    def name(pair: frozenset) -> str:
        return " — ".join(sorted(titles.get(u, u) for u in pair))

    def hash_of(p: Dict[str, Any], uid: str) -> Any:
        return (p.get(f"concepts/{uid}.json") or {}).get("content_hash")

    return {
        "conceptos_nuevos": sorted(cb[u] for u in cb.keys() - ca.keys()),
        "conceptos_quitados": sorted(ca[u] for u in ca.keys() - cb.keys()),
        "conceptos_cambiados": sorted(cb[u] for u in ca.keys() & cb.keys() if hash_of(before, u) != hash_of(now, u)),
        "relaciones_nuevas": sorted(map(name, rb.keys() - ra.keys())),
        "relaciones_quitadas": sorted(map(name, ra.keys() - rb.keys())),
        "relaciones_retipadas": sorted(name(p) for p in ra.keys() & rb.keys() if ra[p]["type"] != rb[p]["type"]),
        "salud_antes": health(before),
        "salud_ahora": health(now),
        "regresiones": compare(health(before), health(now)) + compare_knowledge(before, now),
    }


def publish(source: Path, target: Path = PUBLISHED_DIR, allow_regression: bool = False) -> Dict[str, Any]:
    """Makes the `source` release ready for the site to serve.

    The manifest is written last: if something fails halfway, the hashes do not
    match and nobody takes a half-written release as good.
    """
    manifest, new = read_release(source)
    previous: List[str] = []
    if (Path(target) / "manifest.json").is_file():
        previous = [f["path"] for f in json.loads(
            (Path(target) / "manifest.json").read_text(encoding="utf-8"))["files"]]
        try:
            regressions = differences(read_release(target)[1], new)["regresiones"]
        except AbortStage:
            regressions = []  # what is published is broken: replacing it is the repair
        if regressions and not allow_regression:
            raise PublishBlockedError("health_regression", stage="publish", detail={"motivos": regressions})
    for path in sorted(new):
        atomic_write(Path(target) / path, (Path(source) / path).read_bytes())
    atomic_write(Path(target) / "manifest.json", (Path(source) / "manifest.json").read_bytes())
    for path in set(previous) - set(new):
        (Path(target) / path).unlink(missing_ok=True)
    read_release(target)
    return manifest
