# -*- coding: utf-8 -*-
"""C4b - Explicaciones de conexiones desde la evidencia de las notas.

Determinista, sin modelo: para cada conexion extrae la evidencia disponible en
cada lado (seccion Conexiones, menciones en otras secciones, ruta de estudio,
titulos gemelos, terminos compartidos) y compone un nucleo comun + una vista por
perspectiva. Nunca agrega hechos ausentes de las notas.

La prosa final puede mejorarla el modelo en la herramienta de autoria
(explain_relations.py); lo curado por un humano gana siempre en C4.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from ikm.content.textmatch import (
    contenedores_de,
    menciones_en,
    nombres_de,
    normalizar,
    oracion_en,
)

SECCIONES = [
    "objetivo", "ideas_clave", "como_funciona", "detalles", "ejemplo_minimo",
    "errores_comunes", "estado_actual", "conexiones", "ruta_estudio", "preguntas_repaso",
]
# Prioridad de menciones para armar una vista (Conexiones manda: es la seccion
# pensada para explicar relaciones).
PRIORIDAD_SECCIONES = [
    "conexiones", "objetivo", "ideas_clave", "como_funciona", "detalles",
    "ruta_estudio", "estado_actual", "errores_comunes", "ejemplo_minimo",
]
SECCIONES_SALIENTES = ("objetivo", "ideas_clave", "como_funciona", "detalles")
MAX_TEXTO = 240
MAX_CORE = 200

STOPWORDS = set("""
a al algo algun alguna algunos ante antes aquel asi aun cada como con contra cual estan
cuando de del desde donde dos el ella ellas ellos en entre era es esa ese eso esta
estas este esto estos fue ha hasta hay la las le les lo los mas me mi mientras
mismo muy nada ni no nos o os otra otro para pero poco por porque que quien se
segun ser si sin sobre solo son su sus tal tambien tan tanto te tiene todo todos
tu tus un una uno unos y ya
the a an and or of to in on for with without is are was were be been this that
these those it its as at by from into over under between each other some any
""".split())


# --- evidencia ---------------------------------------------------------------

def _menciones_por_seccion(ficha: Dict[str, Any], vecino: Dict[str, Any],
                           contenedores: Dict[str, List[str]]) -> List[Dict[str, str]]:
    salida: List[Dict[str, str]] = []
    nombres = nombres_de(vecino)
    if not nombres:
        return salida
    secciones = ficha.get("sections") or {}
    for sec in SECCIONES:
        texto = secciones.get(sec) or ""
        if not texto:
            continue
        vistos: Set[str] = set()
        for offset in menciones_en(texto, nombres, contenedores):
            oracion = oracion_en(texto, offset)
            if not oracion or oracion in vistos:
                continue
            vistos.add(oracion)
            salida.append({"seccion": sec, "oracion": oracion})
    return salida


def _limpiar_oracion(oracion: str) -> str:
    s = (oracion or "").strip()
    s = re.sub(r"^[-*+]\s+", "", s)
    s = re.sub(r"^\*\*[^*]{1,60}\*\*\s*[:：-]\s*", "", s)
    return s.strip()


def _terminos(concepto: Dict[str, Any]) -> Dict[str, int]:
    conteo: Dict[str, int] = {}
    secciones = concepto.get("sections") or {}
    for sec in SECCIONES_SALIENTES:
        for t in re.findall(r"[a-z][a-z0-9+#.-]{2,}", normalizar(secciones.get(sec) or "")):
            if t not in STOPWORDS and not t.isdigit():
                conteo[t] = conteo.get(t, 0) + 1
    return conteo


def terminos_compartidos(a: Dict[str, Any], b: Dict[str, Any],
                         excluidos: Iterable[str] = ()) -> List[str]:
    ta, tb = _terminos(a), _terminos(b)
    excl = {normalizar(x) for x in excluidos}
    comunes = {t: ta[t] + tb[t] for t in set(ta) & set(tb) if t not in excl}
    return [t for t, _ in sorted(comunes.items(), key=lambda kv: (-kv[1], kv[0]))][:6]


def _cortar(texto: str, maximo: int) -> str:
    """Trunca en limite de palabra (nunca a mitad de token)."""
    if len(texto) <= maximo:
        return texto
    corte = texto[:maximo]
    if " " in corte:
        corte = corte.rsplit(" ", 1)[0]
    return corte.strip()


def _lista(terminos: List[str]) -> str:
    if len(terminos) <= 1:
        return "".join(terminos)
    return ", ".join(terminos[:-1]) + " y " + terminos[-1]


def _es_gemelo(fa: Dict[str, Any], fb: Dict[str, Any]) -> bool:
    ta, tb = normalizar(fa.get("title") or ""), normalizar(fb.get("title") or "")
    return bool(ta) and ta == tb


# --- composicion -------------------------------------------------------------

def _vista(ficha: Dict[str, Any], vecino: Dict[str, Any],
           contenedores: Dict[str, List[str]], area_propia: str, area_vecina: str,
           gemelo: bool, compartidos: List[str]) -> Dict[str, Any]:
    """Una perspectiva: habla SOLO por `ficha`, sobre `vecino`."""
    titulo_vecino = vecino.get("title") or "el otro concepto"
    menciones = _menciones_por_seccion(ficha, vecino, contenedores)
    por_prioridad = sorted(
        menciones,
        key=lambda m: PRIORIDAD_SECCIONES.index(m["seccion"])
        if m["seccion"] in PRIORIDAD_SECCIONES else len(PRIORIDAD_SECCIONES),
    )
    conexiones = [m for m in por_prioridad if m["seccion"] == "conexiones"]

    if gemelo:
        texto = (f"Mismo nombre que su par de {area_vecina}: esta nota encara "
                 f"{ficha.get('title') or 'el concepto'} desde {area_propia}.")
        estado = "derived"
    elif conexiones:
        texto = _limpiar_oracion(conexiones[0]["oracion"])
        estado = "quoted"
    elif por_prioridad:
        m = por_prioridad[0]
        texto = f"[{m['seccion']}] {_limpiar_oracion(m['oracion'])}"
        estado = "quoted"
    elif compartidos:
        texto = f"Comparte con {titulo_vecino}: {_lista(compartidos[:4])}."
        estado = "derived"
    else:
        texto = f"No menciona a {titulo_vecino}; la conexion esta registrada en la otra nota."
        estado = "derived"

    return {
        "text": _cortar(texto, MAX_TEXTO),
        "evidence": [f"{m['seccion']}: {_cortar(m['oracion'], 160)}" for m in (conexiones or por_prioridad)[:3]],
        "status": estado,
    }


def _core(fa: Dict[str, Any], fb: Dict[str, Any], va: Dict[str, Any], vb: Dict[str, Any],
          area_a: str, area_b: str, compartidos: List[str], gemelo: bool) -> str:
    if gemelo:
        return f"Mismo concepto, dos areas: {area_a} y {area_b}."
    if compartidos:
        return f"Comparten {_lista(compartidos[:3])}."
    if va["status"] == "quoted" and vb["status"] == "quoted":
        return "Ambas notas se referencian mutuamente."
    if va["status"] == "quoted" or vb["status"] == "quoted":
        return "Solo una nota menciona el vinculo; la otra lo registra en sus relacionados."
    return f"Sin texto compartido; la relacion es estructural entre {area_a} y {area_b}."


def explicar_relacion(rel: Dict[str, Any], conceptos: Dict[str, Any],
                      areas: Optional[Dict[str, str]] = None,
                      contenedores: Optional[Dict[str, List[str]]] = None) -> Dict[str, Any]:
    a, b = rel["source_uid"], rel["target_uid"]
    fa, fb = conceptos.get(a) or {}, conceptos.get(b) or {}
    areas = areas or {}
    area_a = areas.get(fa.get("area_uid") or "", fa.get("area_uid") or "")
    area_b = areas.get(fb.get("area_uid") or "", fb.get("area_uid") or "")
    if contenedores is None:
        contenedores = contenedores_de(n for c in conceptos.values() for n in nombres_de(c))
    gemelo = _es_gemelo(fa, fb)
    compartidos = terminos_compartidos(fa, fb, nombres_de(fa) + nombres_de(fb))
    va = _vista(fa, fb, contenedores, area_a, area_b, gemelo, compartidos)
    vb = _vista(fb, fa, contenedores, area_b, area_a, gemelo, compartidos)
    return {
        "uid": rel.get("uid"),
        "source_uid": a,
        "target_uid": b,
        "core": _cortar(_core(fa, fb, va, vb, area_a, area_b, compartidos, gemelo), MAX_CORE),
        "views": {"source": va, "target": vb},
        "status": "quoted" if va["status"] == vb["status"] == "quoted" else "derived",
        "terminos": compartidos,
    }


def explicar_relaciones(relaciones: List[Dict[str, Any]],
                        conceptos: Dict[str, Any],
                        areas: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    cont = contenedores_de(n for c in conceptos.values() for n in nombres_de(c))
    return [explicar_relacion(r, conceptos, areas, cont) for r in relaciones]


# --- validacion de borrador P-E (C4b, V1-V9) -----------------------------------

# Marcadores de mecanismo concreto (V6): verbo de transferencia/orden/capa.
_MARCADORES_MECANISMO = (
    "envia", "envie", "recibe", "transmite", "entrega", "devuelve", "responde",
    "solicita", "consulta", "guarda", "almacena", "escribe", "ejecuta", "llama",
    "fluye", "circula", "se apoya", "se basa", "funciona sobre", "corre sobre",
    "opera sobre", "a traves de", "mediante", "capa", "interfaz", "protocolo",
    "secuencia", "primero", "despues", "luego", "antes de", "peticion",
    "respuesta", "depende de", "handshake", "request", "response", "transferencia",
    "instala", "configura", "convierte", "transforma", "procesa", "genera",
    "consume", "expone", "registra", "verifica", "valida", "autentica",
    # Verbos de accion concreta observados en el piloto (definir/crear/estructurar
    # el mecanismo meritua V6; "se complementan" sigue sin pasar).
    "define", "definen", "establece", "establecen", "crea", "crean", "organiza",
    "estructura", "estructuran", "traduce", "traducen", "alimenta", "alimentan",
    "integra", "integran", "agrupa", "compone", "produce", "producen", "mide",
    "miden", "se convierte en", "contiene", "representa", "delega", "delega",
    "programados", "gestionados", "dictan", "calcula", "calcular", "calculan",
    "especifica", "especifican", "aplica", "aplican", "materializa",
)
# Marcadores de escenario/decisión (V7).
_MARCADORES_ESCENARIO = (
    "cuando", "durante", "antes de", "despues de", "en produccion",
    "en tiempo real", "al desarrollar", "al disenar", "al disenar", "al implementar",
    "al construir", "al aprender", "al estudiar", "al trabajar", "al crear",
    "al usar", "por ejemplo", "ejemplo", "escenario", "en la practica",
    "en una aplicacion", "en un sistema", "en el momento",
)
_DECLARA_SIN_EVIDENCIA = (
    "no menciona", "no documenta", "sin evidencia", "no consta",
    "no hay evidencia", "no se menciona", "no aparece", "silencio",
    "no esta documentado", "no se documenta",
)
_CAPS_BORRADOR = {"summary": 30, "why": 70, "how": 70, "when": 70,
                  "from_source": 40, "from_target": 40}
# Meta-texto de las plantillas de reglas (`_core`/`_vista`): si un borrador
# P-E abre con una de estas formulas, esta describiendo la plantilla en vez
# de explicar la conexion (T-004 minor). Se comparan en minusculas.
PREFIJOS_META_TEXTO = ("comparten ", "mismo nombre", "comparte con ",
                      "no menciona a ", "mismo concepto")


def _palabras(texto: str) -> int:
    return len(re.findall(r"\S+", texto or ""))


def _terminos_contenido(texto: str, excluidos: Set[str]) -> Set[str]:
    tokens = {t.rstrip(".") for t in re.findall(r"[a-z][a-z0-9+#.-]{2,}", normalizar(texto or ""))}
    return {t for t in tokens if t not in STOPWORDS and t not in excluidos and len(t) >= 4}


def _sospechosos_en(texto: str, vocab: Set[str], lado: str,
                    problemas: List[str]) -> None:
    for tok in _sospechosos(texto):
        if normalizar(tok) not in vocab:
            problemas.append(f"V2 anclaje: {lado}: termino no presente en las notas: {tok}")


def validar_borrador(borrador: Dict[str, Any], fa: Dict[str, Any], fb: Dict[str, Any],
                     areas: Optional[Dict[str, str]] = None,
                     con_evidencia: bool = True) -> List[str]:
    """Valida un borrador P-E (summary/why/how/when/from_*) contra ambas notas.

    Determinista. V1 forma, V2 anclaje, V3 perspectiva (terminos propios de
    cada lado), V4 no circularidad, V5 especificidad, V6 mecanismo, V7 cuando,
    V8 limites, V9 capsulas. V10/V11 son del build completo, no de este par.
    """
    problemas: List[str] = []
    campos = ("summary", "why", "how", "when", "from_source", "from_target")
    textos = {c: str(borrador.get(c) or "").strip() for c in campos}

    # V1 forma + V9 capsulas
    for c in campos:
        if not textos[c]:
            problemas.append(f"V1 forma: falta {c}")
        elif _palabras(textos[c]) > _CAPS_BORRADOR[c]:
            problemas.append(f"V9 capsula: {c} supera {_CAPS_BORRADOR[c]} palabras "
                             f"({_palabras(textos[c])})")
    # Meta-texto (T-004 minor): prefijos prohibidos en el nucleo (`why`/`core`),
    # el `summary` y cada vista (`from_*`/`views`), sin distinguir mayusculas.
    # Se reporta como V1 (forma) para que sea bloqueante en autoria y merge.
    textos_meta = [(c, textos[c]) for c in campos]
    if borrador.get("core"):
        textos_meta.append(("core", str(borrador["core"])))
    vistas_meta = borrador.get("views")
    if isinstance(vistas_meta, dict):
        for lado, vista in vistas_meta.items():
            texto_vista = vista.get("text") if isinstance(vista, dict) else vista
            if texto_vista:
                textos_meta.append((f"views.{lado}", str(texto_vista)))
    for campo_meta, texto_meta in textos_meta:
        normalizado = texto_meta.strip().lower()
        for prefijo in PREFIJOS_META_TEXTO:
            if normalizado.startswith(prefijo):
                problemas.append(f"V1 forma: meta-texto prohibido en {campo_meta}: "
                                 f"prefijo {prefijo.strip()!r}")
                break

    confianza = borrador.get("confidence")
    if confianza is not None:
        try:
            if not (0.0 <= float(confianza) <= 1.0):
                problemas.append("V1 forma: confidence fuera de [0,1]")
        except (TypeError, ValueError):
            problemas.append("V1 forma: confidence no numerica")
    tipo = str(borrador.get("type_proposal") or "untyped")
    if tipo not in ("depends_on", "uses", "implements", "communicates_with",
                    "complements", "prerequisite", "specializes", "applied_in",
                    "untyped"):
        problemas.append(f"V1 forma: type_proposal invalido: {tipo}")

    tokens_titulos: Set[str] = set()
    for f in (fa, fb):
        for nombre in nombres_de(f):
            tokens_titulos.update(re.findall(r"[a-z0-9][a-z0-9+#.-]*", normalizar(nombre)))

    # V5 especificidad: >=3 terminos de contenido fuera de los titulos
    contenido: Set[str] = set()
    for c in ("summary", "why", "how", "when"):
        contenido |= _terminos_contenido(textos[c], tokens_titulos)
    if textos["summary"] and len(contenido) < 3:
        problemas.append(f"V5 especificidad: solo {len(contenido)} terminos de "
                         "contenido fuera de los titulos (minimo 3)")

    # V4 no circularidad: eco de titulos o espejo "A usa B porque B es usado por A"
    for c in ("summary", "why"):
        t = normalizar(textos[c])
        if not t:
            continue
        if re.search(r"\busad[oa]s?\b.*\bpor\b", t) and re.search(r"\bporque\b", t):
            espejo = [n for n in nombres_de(fa) + nombres_de(fb)
                      if normalizar(n) and normalizar(n) in t]
            if len(espejo) >= 2:
                problemas.append(f"V4 circularidad: {c} espeja la relacion sin explicarla")
                break
        if re.search(r"\brelacionad[oa]s?\b|\bvinculad[oa]s?\b|\bconectad[oa]s?\b", t):
            if len(_terminos_contenido(textos[c], tokens_titulos)) <= 1:
                problemas.append(f"V4 circularidad: {c} solo repite los titulos")
                break

    # V2 anclaje + V3 perspectiva
    vocab = _vocabulario(fa, fb, areas)
    for c in campos:
        _sospechosos_en(textos[c], vocab, c, problemas)
    vocab_a = _vocabulario(fa, {}, areas)
    vocab_b = _vocabulario(fb, {}, areas)
    # Mencionar al vecino por su titulo es el punto de la vista: exento de V3.
    if textos["from_source"]:
        for tok in _sospechosos(textos["from_source"]):
            if normalizar(tok) not in vocab_a and normalizar(tok) not in tokens_titulos:
                problemas.append(f"V3 perspectiva: termino ajeno a la nota A: {tok}")
    if textos["from_target"]:
        for tok in _sospechosos(textos["from_target"]):
            if normalizar(tok) not in vocab_b and normalizar(tok) not in tokens_titulos:
                problemas.append(f"V3 perspectiva: termino ajeno a la nota B: {tok}")

    # V6 mecanismo
    how_n = normalizar(textos["how"])
    if textos["how"] and not any(m in how_n for m in _MARCADORES_MECANISMO):
        problemas.append("V6 mecanismo: `how` no nombra una interaccion concreta")

    # V7 cuando
    when_n = normalizar(textos["when"])
    if textos["when"]:
        tiene_escenario = (any(m in when_n for m in _MARCADORES_ESCENARIO)
                           or re.search(r"\bpara\b", when_n))
        if not tiene_escenario or _palabras(textos["when"]) < 5:
            problemas.append("V7 cuando: `when` no da un escenario o criterio concreto")

    # V8 limites
    if not con_evidencia:
        todo = normalizar(textos["summary"] + " " + textos["why"])
        if not any(d in todo for d in _DECLARA_SIN_EVIDENCIA):
            problemas.append("V8 limites: sin evidencia, el texto no lo declara")

    if re.search(r"https?://", " ".join(textos.values())):
        problemas.append("V2 anclaje: contiene URL")
    return problemas


def problemas_bloqueantes(problemas: List[str]) -> List[str]:
    """Severidad C4b (decision del autor): bloquean solo los chequeos de
    integridad — V1 forma, V2 anclaje (inventos), V8 limites, V9 capsulas.
    V3-V7 son advertencias de calidad registradas: ya no descartan un
    borrador bueno (piloto: el V6 de Prioritization bloqueo prosa valida)."""
    return [p for p in problemas if p[:2] in ("V1", "V2", "V8", "V9")]


# --- validacion ---------------------------------------------------------------

def _tokens_vocab(texto: str) -> Set[str]:
    # Sin punto final: "RESTful." en una oracion es el token "restful".
    return {t.rstrip(".") for t in re.findall(r"[a-z0-9][a-z0-9+#.-]*", normalizar(texto or ""))}


def _vocabulario(fa: Dict[str, Any], fb: Dict[str, Any],
                 areas: Optional[Dict[str, str]] = None) -> Set[str]:
    vocab: Set[str] = set()
    for f in (fa, fb):
        for nombre in nombres_de(f):
            vocab.update(_tokens_vocab(nombre))
        for sec in SECCIONES:
            texto = (f.get("sections") or {}).get(sec) or ""
            vocab.update(_tokens_vocab(texto))
    for nombre in (areas or {}).values():
        vocab.update(_tokens_vocab(nombre))
    return vocab


def _sospechosos(texto: str) -> List[str]:
    """Nombres propios o numeros fuera del inicio de oracion (posibles invenciones)."""
    out: List[str] = []
    for oracion in re.split(r"(?<=[.!?])\s+", texto or ""):
        tokens = oracion.split()
        for tok in tokens[1:]:
            limpio = tok.strip("()[]{};,:\"'.,!?")
            if re.match(r"^[A-Z][A-Za-z0-9+#.-]{1,}$", limpio) or re.match(r"^\d+(?:\.\d+)?$", limpio):
                out.append(limpio)
    return out


def validar_explicacion(exp: Dict[str, Any], fa: Dict[str, Any], fb: Dict[str, Any],
                        areas: Optional[Dict[str, str]] = None) -> List[str]:
    problemas: List[str] = []
    if not exp.get("core"):
        problemas.append("core vacio")
    vistas = exp.get("views") or {}
    for lado in ("source", "target"):
        v = vistas.get(lado) or {}
        texto = v.get("text") or ""
        if not texto:
            problemas.append(f"{lado}: vista vacia")
            continue
        if len(texto) > MAX_TEXTO:
            problemas.append(f"{lado}: texto demasiado largo ({len(texto)})")
        if re.search(r"https?://", texto):
            problemas.append(f"{lado}: contiene URL")
        if v.get("status") == "quoted":
            # Aislamiento de perspectiva: lo citado debe existir en SU nota.
            ficha = fa if lado == "source" else fb
            corpus = normalizar(" ".join(str((ficha.get("sections") or {}).get(s) or "") for s in SECCIONES))
            cita = normalizar(re.sub(r"^\[[^\]]+\]\s*", "", texto))
            if cita and cita not in corpus:
                problemas.append(f"{lado}: cita no encontrada en su propia nota")
        else:
            vocab = _vocabulario(fa, fb, areas)
            for tok in _sospechosos(texto):
                if normalizar(tok) not in vocab:
                    problemas.append(f"{lado}: termino no presente en las notas: {tok}")
    return problemas
