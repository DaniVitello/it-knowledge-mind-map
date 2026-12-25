# -*- coding: utf-8 -*-
"""C4b — Enriquecimiento determinista de las conexiones.

Trabaja sobre los archivos de un release (recien construido o ya publicado) y
usa solo lo que las notas dicen: cada tipo y cada explicacion cita el chunk del
que sale. Sin modelo y sin red. Lo aprobado por una persona tiene prioridad:
revisado > prerequisito > tipado > sin tipo. Queda una relacion por par.

`A prerequisite B` se lee "A es prerequisito de B".
"""
from __future__ import annotations

import copy
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from ikm.content.derivados import calcular_posiciones_grafo
from ikm.content.gaps import cargar_faltantes, construir_knowledge
from ikm.content.graph_health import medir, tiene_explicacion
from ikm.content.relations import TIPOS_VALIDOS, aplicar_explicaciones_curadas
from ikm.content.release_files import agregar_vecinos, construir_graph_json
from ikm.content.sources import es_real, fuentes_de
from ikm.content.vocabulary import Vocabulario, clave_nombre, leer_yaml
from ikm.contracts.errors import AbortStage
from ikm.contracts.ids import uid_relacion
from ikm.contracts.release import Relation
from ikm.contracts.text import normalizar

CURATED_DIR = Path(__file__).resolve().parent / "curated"

_CONEXION = re.compile(r"^\s*[-*]\s+\*\*(.+?)\*\*\s*(.*)$")
_PREREQUISITO = re.compile(r"pre-?r+equisitos?\W*(.+)$", re.IGNORECASE)
_ENLACE = re.compile(r"\[\[([^\]|#]+)")

VERBOS = {
    "depends_on": r"dependen? de|se apoyan? en|se basan? en|se construyen? sobre|requieren?|necesitan?",
    "uses": r"usan?|utilizan?|emplean?",
    "implements": r"implementan?",
    "complements": r"complementan?",
    "communicates_with": r"se comunican? con",
    "specializes": r"es un tipo de|es una forma de|es un caso (?:particular|especial) de|especializan? (?:a )?",
    "applied_in": r"se aplican? (?:en|a)|se (?:usan?|utilizan?) en",
}

_VERBOS_RE = {t: re.compile(rf"(?<![a-z0-9])(?:{v})(?= )") for t, v in VERBOS.items()}


class Evidencia(NamedTuple):
    origen: str
    destino: str
    tipo: str
    texto: str
    chunk: Optional[str]


def _empieza_con(texto: str, nombres: List[str], saltos: int) -> bool:
    """`texto` nombra a uno de `nombres` tras `saltos` palabras como mucho."""
    for _ in range(saltos + 1):
        texto = texto.lstrip(" ,:`*\"(")
        for n in nombres:
            if texto.startswith(n) and not re.match(r"[a-z0-9]", texto[len(n):len(n) + 1]):
                return True
        m = re.match(r"[a-z0-9]+ ", texto)
        if not m:
            return False
        texto = texto[m.end():]
    return False


def _termina_con(texto: str, nombres: List[str], saltos: int) -> bool:
    for _ in range(saltos + 1):
        texto = texto.rstrip(" ,:`*\")")
        for n in nombres:
            if texto.endswith(n) and not re.search(r"[a-z0-9]$", texto[:-len(n)]):
                return True
        m = re.search(r" [a-z0-9]+$", texto)
        if not m or re.search(r" (?:no|nunca|sin|ni|se)$", texto):
            return False
        texto = texto[:m.start()]
    return False


def _tipo_explicito(frase: str, a: List[str], b: List[str], a_es_sujeto: bool) -> Optional[str]:
    """Tipo de `a -> b` si la frase dice "A <verbo> B"; nunca por aproximacion.

    `a_es_sujeto`: la frase habla de A, asi que puede empezar por el verbo.
    El impersonal ("se implementa como") invierte el sentido: no cuenta.
    """
    for tipo, verbos in _VERBOS_RE.items():
        for m in verbos.finditer(frase):
            antes = frase[:m.start()]
            if re.search(r"\b(?:no|nunca|sin|ni|se)\s*$", antes):
                continue
            sujeto = (a_es_sujeto and not antes.strip()) or _termina_con(antes, a, 1)
            if sujeto and _empieza_con(frase[m.end():], b, 3):
                return tipo
    return None


def _chunk_de(chunks: Dict[Tuple[str, str], List[Dict[str, Any]]], uid: str, seccion: str, linea: str) -> Optional[str]:
    lista = chunks.get((uid, seccion)) or []
    return next((c["chunk_id"] for c in lista if linea in c["text"]), lista[0]["chunk_id"] if lista else None)


def _minar(fichas: Dict[str, Dict[str, Any]], voc: Vocabulario, chunks: Any, informe: Dict[str, Any]) -> List[Evidencia]:
    evidencias: List[Evidencia] = []
    faltantes, ambiguos = defaultdict(set), defaultdict(set)
    for uid in sorted(fichas):
        secciones = fichas[uid].get("sections") or {}
        for linea in (secciones.get("conexiones") or "").splitlines():
            m = _CONEXION.match(linea)
            if not m:
                continue
            nombre = m.group(1).strip(" :")
            otro, ambiguo = voc.buscar(nombre, uid)
            if otro is None:
                (ambiguos if ambiguo else faltantes)[nombre].add(uid)
                continue
            if otro == uid:
                continue
            resto = re.sub(r"^[\s:–—-]+", "", m.group(2)).replace("**", "")
            sigue = bool(m.group(2)) and not re.match(r"[:–—-]", m.group(2)) and not m.group(1).rstrip().endswith(":")
            texto = (f"{nombre} {resto}" if sigue else f"{nombre}: {resto}").strip()
            frase = re.sub(r"\s*/\s*", "/", normalizar(resto))
            propios, ajenos = voc.nombres(uid), sorted({clave_nombre(nombre), *voc.nombres(otro)}, key=lambda n: (-len(n), n))
            chunk = _chunk_de(chunks, uid, "conexiones", linea.strip())
            tipo = _tipo_explicito(frase, propios, ajenos, False)
            if tipo:
                evidencias.append(Evidencia(uid, otro, tipo, texto, chunk))
                continue
            tipo = _tipo_explicito(frase, ajenos, propios, True)
            evidencias.append(Evidencia(otro, uid, tipo, texto, chunk) if tipo
                              else Evidencia(uid, otro, "untyped", texto, chunk))
        for linea in (secciones.get("ruta_estudio") or "").splitlines():
            m = _PREREQUISITO.search(linea.replace("**", ""))
            if not m:
                continue
            chunk = _chunk_de(chunks, uid, "ruta_estudio", linea.strip())
            for previo in voc.menciones(m.group(1), uid):
                evidencias.append(Evidencia(previo, uid, "prerequisite",
                                            f"Prerequisitos de {voc.titulo(uid)}: {m.group(1).strip()}", chunk))
            break
    informe["conceptos_faltantes"] = {k: sorted(v) for k, v in sorted(faltantes.items())}
    informe["ambiguos"] = {k: sorted(map(voc.titulo, v)) for k, v in sorted(ambiguos.items())}
    return evidencias


def _limpiar_fuentes(ficha: Dict[str, Any]) -> None:
    """Saca lo que un release viejo tomo por fuente y era un ejemplo de codigo."""
    citadas = {f.url for f in fuentes_de("\n".join(t for t in (ficha.get("sections") or {}).values() if t))}
    detalle = [f for f in ficha.get("sources_detail") or []
               if es_real(f["url"]) and (f.get("title") or f["url"] in citadas)]
    ficha["sources_detail"], ficha["sources"] = detalle, [f["url"] for f in detalle]


def _reparar(rel: Dict[str, Any], voc: Vocabulario, por_carpeta: Dict[Tuple[str, str], str]) -> Tuple[str, str]:
    """Extremos correctos de un enlace: la carpeta citada dice de que area es."""
    su, tu = rel["source_uid"], rel["target_uid"]
    m = _ENLACE.search((rel.get("explanation") or {}).get("text") or "")
    if not m or "/" not in m.group(1):
        return su, tu
    carpeta, nombre = m.group(1).split("/", 1)
    sin_numero = lambda s: re.sub(r"^\d+\s*-\s*", "", s.strip())  # noqa: E731
    clave = re.sub(r"[^a-z0-9]+", " ", normalizar(sin_numero(nombre))).strip()
    area = re.sub(r"[^a-z0-9]+", " ", normalizar(sin_numero(carpeta))).strip()
    correcto = por_carpeta.get((area, clave))
    if correcto is None or correcto in (su, tu):
        return su, tu
    mismo = lambda u: re.sub(r"[^a-z0-9]+", " ", normalizar(voc.titulo(u))).strip() == clave  # noqa: E731
    if mismo(tu):
        return su, correcto
    return (correcto, tu) if mismo(su) else (su, tu)


def _curadas(datos: Dict[str, Any], voc: Vocabulario) -> Dict[frozenset, Dict[str, Any]]:
    out: Dict[frozenset, Dict[str, Any]] = {}
    for e in datos.get("links") or []:
        if e.get("status") != "approved":
            continue
        a, b = (voc.uid_de_clave(e.get(k), "links.yml") for k in ("source", "target"))
        tipo = e.get("type") or "untyped"
        if tipo not in TIPOS_VALIDOS or not (e.get("text") or "").strip():
            raise AbortStage("curated_link_invalid", etapa="C4b", detalle={
                "enlace": f"{e.get('source')} -> {e.get('target')}", "motivo": "hace falta `text` y un `type` valido"})
        out[frozenset((a, b))] = {"source_uid": a, "target_uid": b, "type": tipo, "type_basis": "reviewed",
                                  "explanation": {"text": e["text"].strip(), "status": "authored", "evidence_chunk_ids": []}}
    return out


def _elegir(previa: Optional[Dict[str, Any]], evs: List[Evidencia], par: Tuple[str, str]) -> Dict[str, Any]:
    """Una relacion a partir de todo lo que se sabe del par."""
    if previa and (previa.get("type_basis") == "reviewed"
                   or (previa.get("explanation") or {}).get("status") in ("reviewed", "authored")):
        return previa
    pre = [e for e in evs if e.tipo == "prerequisite"]
    if len({e.origen for e in pre}) > 1:
        evs = [e for e in evs if e.tipo != "prerequisite"] or [pre[0]._replace(tipo="untyped")]
        pre = []
    tipadas = [e for e in evs if e.tipo not in ("prerequisite", "untyped")]
    principal = (pre or tipadas or evs or [None])[0]
    if principal is None:
        # Solo figura en 'Relacionados': el enlace existe, la explicacion no.
        exp = previa.get("explanation") if tiene_explicacion(previa) else None
        return {"source_uid": par[0], "target_uid": par[1], "type": "untyped", "type_basis": "none", "explanation": exp}
    chunks = [e.chunk for e in [principal, *evs] if e.chunk]
    return {
        "source_uid": principal.origen, "target_uid": principal.destino, "type": principal.tipo,
        "type_basis": "none" if principal.tipo == "untyped" else "explicit",
        "explanation": {"text": principal.texto, "status": "quoted", "evidence_chunk_ids": list(dict.fromkeys(chunks))},
    }


def enriquecer(payloads: Dict[str, Any], curado_dir: Path = CURATED_DIR) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """(archivos nuevos del release, informe). No modifica la entrada."""
    out = copy.deepcopy(payloads)
    curado_dir = Path(curado_dir)
    indice = out["release.json"]["concepts"]
    fichas = {p[len("concepts/"):-len(".json")]: f for p, f in out.items() if p.startswith("concepts/")}
    voc = Vocabulario(indice, leer_yaml(curado_dir / "aliases.yml"))
    areas = {a["uid"]: re.sub(r"[^a-z0-9]+", " ", normalizar(a["name"])).strip() for a in out["areas.json"]}
    por_carpeta = {(areas.get(c["area_uid"], ""), re.sub(r"[^a-z0-9]+", " ", normalizar(c["title"])).strip()): c["uid"]
                   for c in indice}
    chunks: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for ch in out["chunks.json"]:
        chunks[(ch["entity_uid"], ch["section"])].append(ch)

    informe: Dict[str, Any] = {"antes": medir([c["uid"] for c in indice], out["relations.json"])}
    por_par: Dict[Tuple[str, str], List[Evidencia]] = defaultdict(list)
    previas: Dict[Tuple[str, str], Dict[str, Any]] = {}
    reparados = 0
    for rel in out["relations.json"]:
        su, tu = _reparar(rel, voc, por_carpeta)
        reparados += (su, tu) != (rel["source_uid"], rel["target_uid"])
        if su != tu:
            previas.setdefault(tuple(sorted((su, tu))), {**rel, "source_uid": su, "target_uid": tu})
    for ev in _minar(fichas, voc, chunks, informe):
        por_par[tuple(sorted((ev.origen, ev.destino)))].append(ev)
    aprobados = _curadas(leer_yaml(curado_dir / "links.yml"), voc)

    relaciones: List[Relation] = []
    area_de = {c["uid"]: c.get("area_uid") for c in indice}
    for par in sorted({*previas, *por_par, *(tuple(sorted(p)) for p in aprobados)}):
        d = aprobados.get(frozenset(par)) or _elegir(previas.get(par), por_par.get(par, []), par)
        su, tu = d["source_uid"], d["target_uid"]
        relaciones.append(Relation(
            uid=uid_relacion(su, tu), source_uid=su, target_uid=tu, type=d["type"], type_basis=d["type_basis"],
            explanation=d.get("explanation"), cross_area=area_de.get(su) != area_de.get(tu)))
    aplicar_explicaciones_curadas(relaciones, curado_dir / "relation-explanations.yml")
    relaciones.sort(key=lambda r: r.uid)

    for c in indice:
        c["aliases"] = voc.alias[c["uid"]]
        if c["uid"] in fichas:
            fichas[c["uid"]]["aliases"] = c["aliases"]
            _limpiar_fuentes(fichas[c["uid"]])
    agregar_vecinos(fichas, relaciones)
    posiciones = calcular_posiciones_grafo(relaciones, indice)
    out["relations.json"] = [r.model_dump(mode="json") for r in relaciones]
    out["graph-positions.json"] = posiciones
    out["graph.json"] = construir_graph_json(posiciones, relaciones)
    out["release.json"]["counts"]["relations"] = len(relaciones)

    out["knowledge.json"] = construir_knowledge(out, voc, informe["conceptos_faltantes"], cargar_faltantes(curado_dir))
    informe["conceptos_faltantes"] = {k: sorted(map(voc.titulo, v)) for k, v in informe["conceptos_faltantes"].items()}

    informe["enlaces_reparados"] = reparados
    informe["prerequisitos_contradictorios"] = sorted(
        sorted(map(voc.titulo, par)) for par, evs in por_par.items()
        if len({e.origen for e in evs if e.tipo == "prerequisite"}) > 1)
    informe["ahora"] = medir([c["uid"] for c in indice], out["relations.json"])
    return out, informe
