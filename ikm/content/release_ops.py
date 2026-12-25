# -*- coding: utf-8 -*-
"""Operaciones sobre releases: leer, escribir, comparar y publicar.

Un release publicado es la fuente cuando el vault no esta a mano: se puede
enriquecer y volver a publicar sin las notas. Publicar pasa SIEMPRE por la
comparacion de salud: un mapa peor no reemplaza a uno mejor sin orden expresa.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from ikm.content.gaps import comparar_conocimiento
from ikm.content.graph_health import comparar, medir
from ikm.content.package import (
    HashMismatchError, calcular_release_id, empaquetar, escribir_archivos_release, guardar_manifest,
)
from ikm.content.release_files import serializar_json
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import escritura_atomica, sha256_bytes, sha256_file

REPO = Path(__file__).resolve().parents[2]
PUBLICADO = REPO / "ikm" / "web" / "public" / "release"


class PublishBlockedError(AbortStage):
    pass


def leer_release(directorio: Path) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(manifest, archivos) de un release, con cada hash verificado."""
    directorio = Path(directorio)
    ruta = directorio / "manifest.json"
    if not ruta.is_file():
        raise AbortStage("release_not_found", etapa="release", detalle={"directorio": str(directorio)})
    manifest = json.loads(ruta.read_text(encoding="utf-8"))
    payloads: Dict[str, Any] = {}
    for f in manifest["files"]:
        p = directorio / f["path"]
        if not p.is_file() or sha256_file(p) != f["sha256"]:
            raise HashMismatchError("hash_mismatch", etapa="release", detalle={"archivo": f["path"]})
        payloads[f["path"]] = json.loads(p.read_text(encoding="utf-8"))
    return manifest, payloads


def escribir_release(payloads: Dict[str, Any], workdir: Path, vault_hash: str) -> Dict[str, Any]:
    """C9: escribe `workdir/releases/<release_id>/` y verifica contra disco."""
    release_id = calcular_release_id(
        [{"path": p, "sha256": sha256_bytes(serializar_json(o))} for p, o in payloads.items()])
    destino = Path(workdir) / "releases" / release_id
    archivos = escribir_archivos_release(destino, payloads)
    n = payloads["release.json"]["counts"]
    manifest = empaquetar(
        workdir=workdir, conceptos=n["concepts"], areas=n["areas"], relaciones=n["relations"],
        journey_records=n.get("journey_records", 0), evidencias=n.get("evidence", 0), chunks=n["chunks"],
        archivos=archivos, release_dir=destino)
    if manifest["release_id"] != release_id:
        raise HashMismatchError("release_id_mismatch", etapa="C9",
                                detalle={"predicho": release_id, "real": manifest["release_id"]})
    manifest["vault_hash"] = vault_hash
    guardar_manifest(workdir, manifest)
    return manifest


def salud(payloads: Dict[str, Any]) -> Dict[str, Any]:
    return medir([c["uid"] for c in payloads["release.json"]["concepts"]], payloads["relations.json"])


def diferencias(antes: Dict[str, Any], ahora: Dict[str, Any]) -> Dict[str, Any]:
    def conceptos(p: Dict[str, Any]) -> Dict[str, str]:
        return {c["uid"]: c["title"] for c in p["release.json"]["concepts"]}

    def pares(p: Dict[str, Any]) -> Dict[frozenset, Dict[str, Any]]:
        return {frozenset((r["source_uid"], r["target_uid"])): r for r in p["relations.json"]}

    ca, cb, ra, rb = conceptos(antes), conceptos(ahora), pares(antes), pares(ahora)
    titulos = {**ca, **cb}

    def nombre(par: frozenset) -> str:
        return " — ".join(sorted(titulos.get(u, u) for u in par))

    def hash_de(p: Dict[str, Any], uid: str) -> Any:
        return (p.get(f"concepts/{uid}.json") or {}).get("content_hash")

    return {
        "conceptos_nuevos": sorted(cb[u] for u in cb.keys() - ca.keys()),
        "conceptos_quitados": sorted(ca[u] for u in ca.keys() - cb.keys()),
        "conceptos_cambiados": sorted(cb[u] for u in ca.keys() & cb.keys() if hash_de(antes, u) != hash_de(ahora, u)),
        "relaciones_nuevas": sorted(map(nombre, rb.keys() - ra.keys())),
        "relaciones_quitadas": sorted(map(nombre, ra.keys() - rb.keys())),
        "relaciones_retipadas": sorted(nombre(p) for p in ra.keys() & rb.keys() if ra[p]["type"] != rb[p]["type"]),
        "salud_antes": salud(antes),
        "salud_ahora": salud(ahora),
        "regresiones": comparar(salud(antes), salud(ahora)) + comparar_conocimiento(antes, ahora),
    }


def publicar(origen: Path, destino: Path = PUBLICADO, permitir_regresion: bool = False) -> Dict[str, Any]:
    """Deja el release `origen` listo para que lo sirva el sitio.

    El manifest se escribe al final: si algo falla a mitad de camino los hashes
    no coinciden y nadie toma por bueno un release a medias.
    """
    manifest, nuevo = leer_release(origen)
    previos: List[str] = []
    if (Path(destino) / "manifest.json").is_file():
        previos = [f["path"] for f in json.loads(
            (Path(destino) / "manifest.json").read_text(encoding="utf-8"))["files"]]
        try:
            regresiones = diferencias(leer_release(destino)[1], nuevo)["regresiones"]
        except AbortStage:
            regresiones = []  # lo publicado esta roto: reemplazarlo es la reparacion
        if regresiones and not permitir_regresion:
            raise PublishBlockedError("health_regression", etapa="publish", detalle={"motivos": regresiones})
    for path in sorted(nuevo):
        escritura_atomica(Path(destino) / path, (Path(origen) / path).read_bytes())
    escritura_atomica(Path(destino) / "manifest.json", (Path(origen) / "manifest.json").read_bytes())
    for path in set(previos) - set(nuevo):
        (Path(destino) / path).unlink(missing_ok=True)
    leer_release(destino)
    return manifest
