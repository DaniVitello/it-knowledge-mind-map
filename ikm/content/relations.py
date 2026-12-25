# -*- coding: utf-8 -*-
"""C4 — Relaciones: tipo y explicacion (L1, capa 6).

Asigna tipo (8 + untyped) y explicacion (quoted/authored/derived/reviewed/stale).
El tipo nunca se infiere sin revision.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.release import Explanation, ExplanationStatus, Relation, RelationType, TypeBasis
from ikm.contracts.ids import uid_relacion
from ikm.contracts.text import normalizar, posicion_de_frase

# Tipos validos (seccion 6.3 de la spec)
TIPOS_VALIDOS = {
    "depends_on", "uses", "implements", "communicates_with",
    "complements", "prerequisite", "specializes", "applied_in", "untyped",
}

# Marcas explicitas en el vault que indican tipo de relacion
MARCAS_TIPO = {
    "depends_on": ["depende de", "depends on", "depende"],
    "uses": ["usa", "uses", "utiliza"],
    "implements": ["implementa", "implements"],
    "communicates_with": ["se comunica con", "communicates with", "comunica"],
    "complements": ["complementa", "complements"],
    "prerequisite": ["prerequisito", "prerequisite", "requiere"],
    "specializes": ["especializa", "specializes", "es un tipo de"],
    "applied_in": ["se aplica en", "applied in", "aplicado en"],
}


def _detectar_tipo_explicito(oracion: str) -> Optional[str]:
    """Detecta tipo de relacion desde marca explicita en la oracion del link.

    Nunca infiere sin revision: solo asigna tipo si hay marca explicita.
    """
    oracion_n = normalizar(oracion)
    for tipo, marcas in MARCAS_TIPO.items():
        for marca in marcas:
            if posicion_de_frase(oracion_n, marca) >= 0:
                return tipo
    return None


def _extraer_quoted(oracion: str, seccion: str) -> str:
    """Captura la oracion y seccion donde aparece el link como explicacion quoted."""
    texto = (oracion or "").strip()
    if seccion:
        return f"[{seccion}] {texto}"
    return texto


def asignar_tipo(rel: Relation, oracion: str) -> Relation:
    """Asigna tipo desde marca explicita o 'untyped'. Nunca infiere sin revision."""
    tipo = _detectar_tipo_explicito(oracion)
    if tipo:
        rel.type = RelationType(tipo)
        rel.type_basis = TypeBasis.explicit
    else:
        rel.type = RelationType.untyped
        rel.type_basis = TypeBasis.none
    return rel


def extraer_quoted(rel: Relation, oracion: str, seccion: str) -> Relation:
    """Asigna explicacion quoted desde la oracion del link."""
    texto = _extraer_quoted(oracion, seccion)
    if texto:
        rel.explanation = Explanation(
            text=texto,
            status=ExplanationStatus.quoted,
            evidence_chunk_ids=[],
        )
    return rel


def generar_borrador(rel: Relation, conceptos: dict) -> Relation:
    """Diferido/priorizado: borrador con modelo (P2). Stub por ahora."""
    # Se implementara cuando haya presupuesto de revision humana.
    return rel


def enriquecer_relaciones(relaciones: List[Relation],
                          wikilinks_info: List[dict]) -> List[Relation]:
    """Enriquece cada relacion con tipo y explicacion quoted.

    wikilinks_info: lista de dicts con keys: source_uid, target_uid, oracion, seccion.
    """
    # Indexar info de wikilinks por par (source, target)
    info_index: Dict[Tuple[str, str], dict] = {}
    for info in wikilinks_info:
        clave = (info.get("source_uid", ""), info.get("target_uid", ""))
        if clave not in info_index:
            info_index[clave] = info

    for rel in relaciones:
        clave = (rel.source_uid, rel.target_uid)
        info = info_index.get(clave, {})
        oracion = info.get("oracion", "")
        seccion = info.get("seccion", "")
        asignar_tipo(rel, oracion)
        extraer_quoted(rel, oracion, seccion)

    return relaciones


def colapsar_reciprocas(relaciones: List[Relation]) -> List[Relation]:
    """Colapsa pares reciprocos (A->B y B->A) en una conexion unica.

    Los links de 'Relacionados' son simetricos: si A lista B y B lista A, es una
    sola conexion mutua, no dos. Un tipo tiene direccion ("A usa B"), asi que se
    conserva la de la relacion tipada; sin tipo, uid menor -> uid mayor.
    Reduce el grafo a conexiones unicas sin perder provenance: la explicacion
    quoted se mantiene.
    """
    por_par: Dict[Tuple[str, str], List[Relation]] = {}
    for r in relaciones:
        if r.source_uid == r.target_uid:
            continue  # self-loop defensivo
        clave = tuple(sorted((r.source_uid, r.target_uid)))
        por_par.setdefault(clave, []).append(r)

    out: List[Relation] = []
    for clave in sorted(por_par):
        grupo = por_par[clave]
        a, b = clave
        base = next((r for r in grupo if r.source_uid == a), grupo[0])
        otro = next((r for r in grupo if r is not base), None)
        # tipo: preferir tipado sobre untyped
        tipo_rel = base
        if base.type == RelationType.untyped and otro is not None and otro.type != RelationType.untyped:
            tipo_rel = otro
        # explicacion: preferir la que tiene texto (base primero)
        expl = base.explanation
        if (expl is None or not expl.text) and otro is not None and otro.explanation is not None:
            expl = otro.explanation
        origen, destino = (a, b) if tipo_rel.type == RelationType.untyped \
            else (tipo_rel.source_uid, tipo_rel.target_uid)
        out.append(Relation(
            uid=uid_relacion(origen, destino),
            source_uid=origen,
            target_uid=destino,
            type=tipo_rel.type,
            type_basis=tipo_rel.type_basis,
            explanation=expl,
            cross_area=base.cross_area,
        ))
    return out


def aplicar_explicaciones_curadas(relaciones: List[Relation],
                                  curated_path) -> List[Relation]:
    """Aplica el archivo curado de explicaciones revisadas por humanos.

    Se llama DESPUES de `colapsar_reciprocas`: solo entonces los uid son
    canonicos. Si el archivo no existe, no-op (el build sigue determinista).
    Un uid curado que ya no existe es un bug de curaduria: aborta la etapa,
    no se ignora en silencio.
    """
    path = Path(curated_path)
    if not path.exists():
        return relaciones
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    curadas = data.get("explanations") or {}
    if not isinstance(curadas, dict):
        raise AbortStage("curated_explanations_invalid", etapa="C4",
                         detalle={"motivo": "`explanations` debe ser un mapa uid -> entrada"})

    # La direccion puede cambiar al enriquecer; el par es el mismo.
    por_uid = {uid_relacion(r.target_uid, r.source_uid): r for r in relaciones}
    por_uid.update({r.uid: r for r in relaciones})
    for uid in sorted(curadas):
        entrada = curadas[uid] or {}
        rel = por_uid.get(uid)
        if rel is None:
            raise AbortStage("curated_relation_missing", etapa="C4",
                             detalle={"uid": uid,
                                      "motivo": "explicacion curada para una relacion inexistente"})
        texto = (entrada.get("text") or "").strip()
        if not texto:
            raise AbortStage("curated_explanation_invalid", etapa="C4",
                             detalle={"uid": uid, "motivo": "falta `text`"})
        estado_raw = str(entrada.get("status") or "reviewed")
        try:
            estado = ExplanationStatus(estado_raw)
        except ValueError:
            raise AbortStage("curated_explanation_invalid", etapa="C4",
                             detalle={"uid": uid, "motivo": f"status invalido: {estado_raw}"}) from None
        evidencia_previa = list(rel.explanation.evidence_chunk_ids) if rel.explanation else []
        rel.explanation = Explanation(
            text=texto,
            status=estado,
            evidence_chunk_ids=evidencia_previa,
        )
        tipo = entrada.get("type")
        if tipo:
            if tipo not in TIPOS_VALIDOS:
                raise AbortStage("curated_explanation_invalid", etapa="C4",
                                 detalle={"uid": uid, "motivo": f"tipo invalido: {tipo}"})
            rel.type = RelationType(tipo)
            rel.type_basis = TypeBasis.reviewed
    return relaciones


# Excepciones
class RelationError(AbortStage):
    pass


class ReviewNotFoundError(RelationError):
    pass
