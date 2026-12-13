# -*- coding: utf-8 -*-
"""Observabilidad de las conexiones: perfil de evidencia por par (autoria).

No corre dentro del build determinista ni escribe en el vault: lee el ultimo
release y resume, para cada conexion, que evidencia textual existe en cada
lado, que estructura comparte el par y que conviene revisar primero. Asi no
se revisan las 472 de a una a ciegas.

Salidas en workdir/relation-audit/:
  report.json  perfil completo por conexion (machine-readable)
  report.md    resumen + tablas legibles
  report.csv   una fila por conexion para filtrar
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from ikm.contracts.utils import escribir_json_atomico, escritura_atomica
from ikm.tools.explain_relations import WORKDIR, cargar_release, ultimo_release

SECCIONES = [
    "objetivo", "ideas_clave", "como_funciona", "detalles", "ejemplo_minimo",
    "errores_comunes", "estado_actual", "conexiones", "ruta_estudio", "preguntas_repaso",
]
SECCIONES_SALIENTES = ("objetivo", "ideas_clave", "como_funciona", "detalles")

STOPWORDS = set("""
a al algo algun alguna algunos ante antes aquel asi aun cada como con contra cual
cuando de del desde donde dos el ella ellas ellos en entre era es esa ese eso esta
estas este esto estos fue ha hasta hay la las le les lo los mas me mi mientras
mismo muy nada ni no nos o os otra otro para pero poco por porque que quien se
segun ser si sin sobre solo son su sus tal tambien tan tanto te tiene todo todos
tu tus un una uno unos y ya
the a an and or of to in on for with without is are was were be been this that
these those it its as at by from into over under between each other some any
""".split())


# --- texto -------------------------------------------------------------------

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def _patron(nombre: str) -> str:
    """Regex que tolera tilde compuesta, descompuesta o ausente, con limites de palabra."""
    partes = []
    for ch in (nombre or "").strip():
        if ch.isspace():
            partes.append(r"\s+")
            continue
        des = unicodedata.normalize("NFD", ch)
        base, marcas = des[0], des[1:]
        variantes = {ch, base, des}
        ordenadas = sorted((v for v in variantes if v), key=lambda v: (-len(v), v))
        partes.append("(?:" + "|".join(re.escape(v) for v in ordenadas) + ")")
    return r"(?<!\w)" + "".join(partes) + r"(?!\w)"


def _nombres(concepto: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    vistos: Set[str] = set()
    for n in [concepto.get("title") or ""] + list(concepto.get("aliases") or []):
        n = (n or "").strip()
        if n and _norm(n) not in vistos:
            vistos.add(_norm(n))
            out.append(n)
    return out


def _contenedores(nombres: Iterable[str]) -> Dict[str, List[str]]:
    """nombre normalizado -> nombres mas largos que lo contienen (para no contar 'HTTP' en 'HTTP Methods')."""
    norm = {_norm(n): n for n in nombres if _norm(n)}
    out: Dict[str, List[str]] = defaultdict(list)
    for n in norm:
        for m in norm:
            if m != n and n in m:
                out[n].append(m)
    return {k: sorted(v, key=len, reverse=True) for k, v in out.items()}


def _menciones(texto: str, nombres: List[str], contenedores: Dict[str, List[str]]) -> List[int]:
    offsets: List[int] = []
    for nombre in nombres:
        for m in re.finditer(_patron(nombre), texto, re.I):
            cubierto = False
            for cont in contenedores.get(_norm(nombre), []):
                ini = max(0, m.start() - len(cont) - 5)
                fin = min(len(texto), m.end() + len(cont) + 5)
                if re.search(_patron(cont), texto[ini:fin], re.I):
                    cubierto = True
                    break
            if not cubierto:
                offsets.append(m.start())
    return sorted(set(offsets))


def _oracion(texto: str, offset: int, max_len: int = 300) -> str:
    ini = texto.rfind("\n", 0, offset) + 1
    fin = texto.find("\n", offset)
    if fin == -1:
        fin = len(texto)
    return texto[ini:fin].strip()[:max_len]


# --- perfiles ----------------------------------------------------------------

def _menciones_por_seccion(ficha: Dict[str, Any], objetivo: Dict[str, Any],
                           contenedores: Dict[str, List[str]]) -> List[Dict[str, str]]:
    salida: List[Dict[str, str]] = []
    nombres = _nombres(objetivo)
    if not nombres:
        return salida
    secciones = ficha.get("sections") or {}
    vistos = set()
    for sec in SECCIONES:
        texto = secciones.get(sec) or ""
        if not texto:
            continue
        for offset in _menciones(texto, nombres, contenedores):
            oracion = _oracion(texto, offset)
            clave = (sec, oracion)
            if clave in vistos:
                continue
            vistos.add(clave)
            salida.append({"seccion": sec, "oracion": oracion})
    return salida


def _terminos(concepto: Dict[str, Any]) -> Dict[str, int]:
    conteo: Counter = Counter()
    secciones = concepto.get("sections") or {}
    for sec in SECCIONES_SALIENTES:
        for t in re.findall(r"[a-z][a-z0-9+#.-]{2,}", _norm(secciones.get(sec) or "")):
            if t not in STOPWORDS and not t.isdigit():
                conteo[t] += 1
    return dict(conteo)


def _terminos_compartidos(a: Dict[str, Any], b: Dict[str, Any],
                          excluidos: Iterable[str]) -> List[str]:
    ta, tb = _terminos(a), _terminos(b)
    excl = {_norm(x) for x in excluidos}
    comunes = {t: ta[t] + tb[t] for t in set(ta) & set(tb) if t not in excl}
    return [t for t, _ in sorted(comunes.items(), key=lambda kv: (-kv[1], kv[0]))][:8]


def _clase(m_a: List[Dict[str, str]], m_b: List[Dict[str, str]]) -> str:
    if m_a and m_b:
        return "ambas_partes"
    if m_a or m_b:
        return "una_parte"
    return "solo_estructura"


def _prioridad(clase: str, cross_area: bool, mismo_titulo: bool, grado_max: int) -> str:
    """Heuristica de orden para revisar primero; no es una decision."""
    score = {"solo_estructura": 3, "una_parte": 2}.get(clase, 0)
    score += 1 if cross_area else 0
    score += 2 if mismo_titulo else 0
    score += 1 if grado_max >= 8 else 0
    if score >= 4:
        return "alta"
    if score >= 2:
        return "media"
    return "baja"


def perfil_conexion(rel: Dict[str, Any], conceptos: Dict[str, Any], areas: Dict[str, str],
                    vecinos: Dict[str, Set[str]], contenedores: Dict[str, List[str]],
                    dirigidas: Optional[Set[Tuple[str, str]]]) -> Dict[str, Any]:
    a, b = rel["source_uid"], rel["target_uid"]
    fa, fb = conceptos.get(a) or {}, conceptos.get(b) or {}
    m_a = _menciones_por_seccion(fa, fb, contenedores)
    m_b = _menciones_por_seccion(fb, fa, contenedores)
    conex_a = [m["oracion"] for m in m_a if m["seccion"] == "conexiones"]
    conex_b = [m["oracion"] for m in m_b if m["seccion"] == "conexiones"]
    prereq_a = any(m["seccion"] == "ruta_estudio" for m in m_a)
    prereq_b = any(m["seccion"] == "ruta_estudio" for m in m_b)
    area_a, area_b = fa.get("area_uid") or "", fb.get("area_uid") or ""
    mismo_titulo = bool(_norm(fa.get("title")) and _norm(fa.get("title")) == _norm(fb.get("title")))
    secciones_identicas = sum(
        1 for sec in SECCIONES
        if (fa.get("sections") or {}).get(sec) and (fa.get("sections") or {}).get(sec) == (fb.get("sections") or {}).get(sec)
    )
    clase = _clase(m_a, m_b)
    grado_a, grado_b = len(vecinos.get(a, set())), len(vecinos.get(b, set()))
    diagnostico: List[str] = []
    if clase == "solo_estructura":
        diagnostico.append("sin_mencion_textual")
    if clase == "una_parte":
        diagnostico.append("una_sola_cara")
    if mismo_titulo:
        diagnostico.append("titulo_duplicado")
    if max(grado_a, grado_b) >= 8:
        diagnostico.append("hub")
    if secciones_identicas >= 5:
        diagnostico.append("contenido_identico")
    if area_a != area_b:
        diagnostico.append("areas_distintas")
    return {
        "uid": rel.get("uid"),
        "source_uid": a,
        "target_uid": b,
        "titulo_source": fa.get("title") or a,
        "titulo_target": fb.get("title") or b,
        "area_source": areas.get(area_a, area_a),
        "area_target": areas.get(area_b, area_b),
        "misma_area": area_a == area_b,
        "mismo_titulo": mismo_titulo,
        "grado_source": grado_a,
        "grado_target": grado_b,
        "dirigida_source_target": (a, b) in dirigidas if dirigidas is not None else None,
        "dirigida_target_source": (b, a) in dirigidas if dirigidas is not None else None,
        "conexiones_source": conex_a,
        "conexiones_target": conex_b,
        "menciones_source": m_a,
        "menciones_target": m_b,
        "mencion_ruta_source": prereq_a,
        "mencion_ruta_target": prereq_b,
        "terminos_compartidos": _terminos_compartidos(fa, fb, _nombres(fa) + _nombres(fb)),
        "vecinos_compartidos": len(vecinos.get(a, set()) & vecinos.get(b, set())),
        "secciones_identicas": secciones_identicas,
        "explicacion_actual_chars": len(str((rel.get("explanation") or {}).get("text") or "")),
        "clase": clase,
        "diagnostico": diagnostico,
        "prioridad": _prioridad(clase, area_a != area_b, mismo_titulo, max(grado_a, grado_b)),
    }


# --- resumen y reportes -------------------------------------------------------

def resumir(perfiles: List[Dict[str, Any]], release_id: str = "") -> Dict[str, Any]:
    menciones_seccion: Counter = Counter()
    for p in perfiles:
        for m in p["menciones_source"] + p["menciones_target"]:
            menciones_seccion[m["seccion"]] += 1
    duplicados: Dict[str, List[str]] = defaultdict(list)
    for p in perfiles:
        if p["mismo_titulo"]:
            duplicados[p["titulo_source"]].append(p["uid"])
    pares_area: Dict[Tuple[str, str], Dict[str, int]] = defaultdict(
        lambda: {"conexiones": 0, "sin_mencion": 0})
    internas: Counter = Counter()
    for p in perfiles:
        if p["misma_area"]:
            internas[p["area_source"]] += 1
            continue
        clave = tuple(sorted((p["area_source"], p["area_target"])))
        pares_area[clave]["conexiones"] += 1
        if p["clase"] == "solo_estructura":
            pares_area[clave]["sin_mencion"] += 1
    return {
        "release_id": release_id,
        "total": len(perfiles),
        "por_clase": dict(sorted(Counter(p["clase"] for p in perfiles).items())),
        "por_prioridad": dict(sorted(Counter(p["prioridad"] for p in perfiles).items())),
        "misma_area": sum(1 for p in perfiles if p["misma_area"]),
        "cross_area": sum(1 for p in perfiles if not p["misma_area"]),
        "sin_mencion": [
            {"uid": p["uid"], "a": p["titulo_source"], "b": p["titulo_target"],
             "area_a": p["area_source"], "area_b": p["area_target"]}
            for p in perfiles if p["clase"] == "solo_estructura"
        ],
        "una_parte": [
            {"uid": p["uid"], "a": p["titulo_source"], "b": p["titulo_target"],
             "habla": "source" if p["menciones_source"] else "target"}
            for p in perfiles if p["clase"] == "una_parte"
        ],
        "titulos_duplicados": {t: sorted(u) for t, u in sorted(duplicados.items())},
        "contenido_identico": [
            {"uid": p["uid"], "a": p["titulo_source"], "b": p["titulo_target"],
             "secciones_iguales": p["secciones_identicas"]}
            for p in perfiles if p["secciones_identicas"] >= 5
        ],
        "menciones_por_seccion": dict(menciones_seccion.most_common()),
        "conexiones_internas_por_area": dict(sorted(internas.items())),
        "pares_de_area": [
            {"area_a": k[0], "area_b": k[1], **v}
            for k, v in sorted(pares_area.items(), key=lambda kv: (-kv[1]["conexiones"], kv[0]))
        ],
        "hubs": sorted(
            {(p["source_uid"], p["titulo_source"], p["grado_source"]) for p in perfiles}
            | {(p["target_uid"], p["titulo_target"], p["grado_target"]) for p in perfiles},
            key=lambda x: (-x[2], x[1]),
        )[:10],
    }


def _tabla(cabeceras: List[str], filas: List[List[Any]]) -> List[str]:
    lineas = ["| " + " | ".join(cabeceras) + " |",
              "|" + "|".join("---" for _ in cabeceras) + "|"]
    for f in filas:
        lineas.append("| " + " | ".join(str(c) for c in f) + " |")
    return lineas


def render_markdown(perfiles: List[Dict[str, Any]], resumen: Dict[str, Any],
                    max_prioridad_alta: int = 40) -> str:
    L: List[str] = [f"# Reporte de conexiones{(' — ' + resumen['release_id']) if resumen.get('release_id') else ''}", ""]
    L += [f"Conexiones: **{resumen['total']}** · misma area: {resumen['misma_area']} · "
          f"cross-area: {resumen['cross_area']}", ""]
    L += ["## Resumen", ""]
    L += _tabla(["metrica", "valor"], [
        ["Por clase", json.dumps(resumen["por_clase"], ensure_ascii=False)],
        ["Por prioridad", json.dumps(resumen["por_prioridad"], ensure_ascii=False)],
        ["Sin mencion textual", len(resumen["sin_mencion"])],
        ["Una sola cara", len(resumen["una_parte"])],
        ["Titulos duplicados", len(resumen["titulos_duplicados"])],
        ["Pares con contenido identico", len(resumen["contenido_identico"])],
    ])
    L += ["", "## Conexiones internas por area", ""]
    L += _tabla(["area", "conexiones"], list(resumen["conexiones_internas_por_area"].items()))
    L += ["", "## Conexiones entre areas (cross-area)", ""]
    L += _tabla(["area A", "area B", "conexiones", "sin mencion"], [
        [x["area_a"], x["area_b"], x["conexiones"], x["sin_mencion"]]
        for x in resumen["pares_de_area"]
    ]) if resumen["pares_de_area"] else ["(ninguna)", ""]
    L += ["", "## Conexiones sin mencion textual (revisar primero)", ""]
    L += _tabla(["A (area)", "B (area)", "uid"], [
        [f"{x['a']} ({x['area_a']})", f"{x['b']} ({x['area_b']})", x["uid"][:16] + "…"]
        for x in resumen["sin_mencion"]
    ]) if resumen["sin_mencion"] else ["(ninguna)", ""]
    L += ["", "## Titulos duplicados (misma conexion, dos areas)", ""]
    L += _tabla(["titulo", "conexiones"], [[t, len(u)] for t, u in resumen["titulos_duplicados"].items()]) \
        if resumen["titulos_duplicados"] else ["(ninguno)", ""]
    L += ["", "## Pares con contenido identico entre notas", ""]
    L += _tabla(["A", "B", "secciones iguales"], [
        [x["a"], x["b"], x["secciones_iguales"]] for x in resumen["contenido_identico"]
    ]) if resumen["contenido_identico"] else ["(ninguno)", ""]
    L += ["", "## Hubs (top 10 por grado)", ""]
    L += _tabla(["concepto", "grado"], [[h[1], h[2]] for h in resumen["hubs"]])
    L += ["", "## Menciones por seccion", ""]
    L += _tabla(["seccion", "menciones"], list(resumen["menciones_por_seccion"].items()))
    altas = [p for p in perfiles if p["prioridad"] == "alta"][:max_prioridad_alta]
    L += ["", f"## Prioridad alta (primeras {len(altas)})", ""]
    L += _tabla(["A", "B", "clase", "diagnostico"], [
        [p["titulo_source"], p["titulo_target"], p["clase"], ", ".join(p["diagnostico"])]
        for p in altas
    ]) if altas else ["(ninguna)", ""]
    L.append("")
    return "\n".join(L)


CAMPOS_CSV = [
    "uid", "titulo_source", "area_source", "titulo_target", "area_target",
    "par_de_areas", "cross_area", "misma_area", "mismo_titulo", "clase", "prioridad",
    "grado_source", "grado_target",
    "dirigida_source_target", "dirigida_target_source",
    "mencion_ruta_source", "mencion_ruta_target",
    "vecinos_compartidos", "secciones_identicas", "explicacion_actual_chars",
]


def render_csv(perfiles: List[Dict[str, Any]]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CAMPOS_CSV, extrasaction="ignore")
    w.writeheader()
    for p in perfiles:
        fila = dict(p)
        fila["par_de_areas"] = "|".join(sorted([p["area_source"], p["area_target"]]))
        fila["cross_area"] = not p["misma_area"]
        fila["menciones_source"] = len(p["menciones_source"])
        fila["menciones_target"] = len(p["menciones_target"])
        fila["terminos_compartidos"] = " ".join(p["terminos_compartidos"])
        w.writerow(fila)
    return buf.getvalue()


def escribir_reportes(perfiles: List[Dict[str, Any]], resumen: Dict[str, Any],
                      out_dir: Path) -> Dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rutas = {
        "json": out_dir / "report.json",
        "md": out_dir / "report.md",
        "csv": out_dir / "report.csv",
    }
    escribir_json_atomico(rutas["json"], {"resumen": resumen, "conexiones": perfiles})
    escritura_atomica(rutas["md"], render_markdown(perfiles, resumen).encode("utf-8"))
    escritura_atomica(rutas["csv"], render_csv(perfiles).encode("utf-8"))
    return rutas


# --- orquestacion ------------------------------------------------------------

def _dirigidas(workdir: Path) -> Optional[Set[Tuple[str, str]]]:
    """Aristas dirigidas pre-dedup si el workdir conserva graph.json (pista, no fuente)."""
    p = Path(workdir) / "graph.json"
    if not p.exists():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    rels = data.get("relations", []) if isinstance(data, dict) else data
    return {(r.get("source_uid"), r.get("target_uid")) for r in rels if isinstance(r, dict)}


def auditar(release_dir: Optional[Path] = None, workdir: Path = WORKDIR) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Path]:
    base = Path(release_dir) if release_dir else ultimo_release(workdir)
    relaciones, conceptos, areas = cargar_release(workdir, base)
    graph_path = base / "graph.json"
    graph = json.loads(graph_path.read_text(encoding="utf-8")) if graph_path.exists() else {"nodes": [], "edges": []}
    vecinos: Dict[str, Set[str]] = defaultdict(set)
    for e in graph.get("edges", []):
        s, t = e.get("source"), e.get("target")
        if s and t:
            vecinos[s].add(t)
            vecinos[t].add(s)
    contenedores = _contenedores([n for c in conceptos.values() for n in _nombres(c)])
    dirigidas = _dirigidas(workdir)
    perfiles = [perfil_conexion(r, conceptos, areas, vecinos, contenedores, dirigidas)
                for r in relaciones]
    return perfiles, resumir(perfiles, base.name), base


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Auditoria de observabilidad de las conexiones (autoria)")
    parser.add_argument("--release-dir", default=None, help="release a leer (default: el ultimo)")
    parser.add_argument("--out", default=None, help="directorio de salida (default: workdir/relation-audit)")
    args = parser.parse_args(argv)
    perfiles, resumen, base = auditar(
        Path(args.release_dir) if args.release_dir else None,
        WORKDIR,
    )
    out = Path(args.out) if args.out else WORKDIR / "relation-audit"
    rutas = escribir_reportes(perfiles, resumen, out)
    print(f"audit: release={base.name} conexiones={resumen['total']} "
          f"clases={resumen['por_clase']} prioridades={resumen['por_prioridad']}")
    print(f"  sin mencion textual={len(resumen['sin_mencion'])} "
          f"una sola cara={len(resumen['una_parte'])} "
          f"titulos duplicados={len(resumen['titulos_duplicados'])} "
          f"contenido identico={len(resumen['contenido_identico'])}")
    print(f"  escrito: {rutas['md']} | {rutas['json']} | {rutas['csv']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
