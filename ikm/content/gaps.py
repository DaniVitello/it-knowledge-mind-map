# -*- coding: utf-8 -*-
"""Que le falta al mapa: huecos por nota, conceptos por crear y plan de trabajo.

`knowledge.json` viaja en el release, asi que el sitio le muestra al lector lo
mismo que usa el orquestador para decidir que completar.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from ikm.content.vocabulary import Vocabulario, clave_nombre, leer_yaml
from ikm.contracts.errors import AbortStage
from ikm.contracts.utils import escritura_atomica

# De mas a menos grave. `conexiones` lo resuelve una persona (`links`), no la investigacion.
PESO = {"secciones": 4, "sin_verificar": 2, "fuentes": 1}
MIN_VECINOS = 2
ENCABEZADO = ("# Conceptos que faltan en el mapa. status: approved | rejected.\n"
              "# Solo `approved` se investiga y se crea.\n"
              "# Gestionado con: py -m ikm.content.cli knowledge <status|add|reject>\n")


def cargar_faltantes(curado_dir: Path) -> List[Dict[str, Any]]:
    return list(leer_yaml(Path(curado_dir) / "missing.yml").get("concepts") or [])


def decidir_faltante(curado_dir: Path, titulo: str, status: str, area_uid: str = "",
                     ideas: Optional[List[str]] = None) -> None:
    entradas = [e for e in cargar_faltantes(curado_dir) if clave_nombre(e["title"]) != clave_nombre(titulo)]
    nueva: Dict[str, Any] = {"title": titulo, "status": status}
    if status == "approved":
        nueva.update({"area": area_uid, "ideas": list(ideas or [])})
    cuerpo = yaml.safe_dump({"version": 1, "concepts": entradas + [nueva]}, allow_unicode=True, sort_keys=False)
    escritura_atomica(Path(curado_dir) / "missing.yml", (ENCABEZADO + cuerpo).encode("utf-8"))


def _huecos(ficha: Dict[str, Any]) -> List[str]:
    pruebas = (("secciones", ficha.get("sections_missing")),
               ("sin_verificar", ficha.get("verification_marks")),
               ("fuentes", not ficha.get("sources")),
               ("conexiones", len(ficha.get("related_uids") or []) < MIN_VECINOS))
    return [nombre for nombre, falta in pruebas if falta]


def construir_knowledge(payloads: Dict[str, Any], voc: Vocabulario, mencionados: Dict[str, List[str]],
                        curados: List[Dict[str, Any]]) -> Dict[str, Any]:
    """`mencionados`: nombre que las notas citan y no existe -> uids que lo citan."""
    indice = payloads["release.json"]["concepts"]
    areas = {a["uid"] for a in payloads["areas.json"]}
    huecos, total, con_fuentes, completos = {}, Counter(), Counter(), Counter()
    for c in indice:
        ficha = payloads.get(f"concepts/{c['uid']}.json") or {}
        faltan = _huecos(ficha)
        total[c["area_uid"]] += 1
        con_fuentes[c["area_uid"]] += "fuentes" not in faltan
        completos[c["area_uid"]] += not faltan
        if faltan:
            huecos[c["uid"]] = faltan
    por_clave: Dict[str, set] = {}
    for nombre, uids in mencionados.items():
        por_clave.setdefault(clave_nombre(nombre), set()).update(uids)
    faltantes = []
    for e in curados:
        if e["status"] != "approved" or any(voc.buscar(e["title"], "")):
            continue
        if e.get("area") not in areas:
            raise AbortStage("curated_missing_invalid", etapa="knowledge", detalle={"concepto": e["title"], "area": e.get("area")})
        faltantes.append({"title": e["title"], "area_uid": e["area"], "ideas": list(e.get("ideas") or []),
                          "mentioned_by": sorted(por_clave.get(clave_nombre(e["title"]), ()))})
    return {
        "schema_version": 1,
        "gaps": huecos,
        "missing": faltantes,
        "by_area": [{"uid": a["uid"], "concepts": total[a["uid"]], "with_sources": con_fuentes[a["uid"]],
                     "complete": completos[a["uid"]]} for a in payloads["areas.json"] if total[a["uid"]]],
    }


def planear(payloads: Dict[str, Any], area: Optional[str] = None) -> List[Dict[str, Any]]:
    """Trabajos en orden: primero crear lo aprobado; despues lo mas grave y, a
    igual gravedad, lo que mas conceptos necesitan para poder estudiarse."""
    k = payloads["knowledge.json"]
    nombre_area = {a["uid"]: a["name"] for a in payloads["areas.json"]}
    conceptos = {c["uid"]: c for c in payloads["release.json"]["concepts"]}
    habilita = Counter(r["source_uid"] for r in payloads["relations.json"] if r["type"] == "prerequisite")
    grado = Counter(u for r in payloads["relations.json"] for u in (r["source_uid"], r["target_uid"]))
    crear = [{"action": "create", "title": m["title"], "area": nombre_area[m["area_uid"]], "area_uid": m["area_uid"],
              "reasons": ["falta"], "ideas": m["ideas"]} for m in k["missing"]]
    completar = []
    for uid, faltan in k["gaps"].items():
        motivos = [f for f in faltan if f in PESO]
        if motivos:
            c = conceptos[uid]
            orden = (-sum(PESO[m] for m in motivos), -habilita[uid], -grado[uid], uid)
            completar.append((orden, {"action": "complete", "title": c["title"], "area": nombre_area[c["area_uid"]],
                                      "area_uid": c["area_uid"], "uid": uid, "reasons": motivos}))
    trabajos = crear + [t for _, t in sorted(completar, key=lambda x: x[0])]
    return [t for t in trabajos if area in (None, t["area_uid"])]


def comparar_conocimiento(antes: Dict[str, Any], ahora: Dict[str, Any]) -> List[str]:
    """Notas que perdieron fuentes o secciones respecto de lo publicado."""
    if "knowledge.json" not in antes or "knowledge.json" not in ahora:
        return []
    a, b = antes["knowledge.json"]["gaps"], ahora["knowledge.json"]["gaps"]
    comunes = {c["uid"] for c in antes["release.json"]["concepts"]} & {c["uid"] for c in ahora["release.json"]["concepts"]}
    motivos = []
    for hueco, texto in (("fuentes", "perdieron sus fuentes"), ("secciones", "perdieron secciones")):
        n = sum(1 for u in comunes if hueco in b.get(u, []) and hueco not in a.get(u, []))
        if n:
            motivos.append(f"{n} notas {texto}")
    return motivos
