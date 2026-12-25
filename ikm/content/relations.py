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
from ikm.contracts.ids import relation_uid
from ikm.contracts.text import normalize, phrase_position

# Tipos validos (seccion 6.3 de la spec)
VALID_TYPES = {
    "depends_on", "uses", "implements", "communicates_with",
    "complements", "prerequisite", "specializes", "applied_in", "untyped",
}

# Marcas explicitas en el vault que indican tipo de relacion
TYPE_MARKERS = {
    "depends_on": ["depende de", "depends on", "depende"],
    "uses": ["usa", "uses", "utiliza"],
    "implements": ["implementa", "implements"],
    "communicates_with": ["se comunica con", "communicates with", "comunica"],
    "complements": ["complementa", "complements"],
    "prerequisite": ["prerequisito", "prerequisite", "requiere"],
    "specializes": ["especializa", "specializes", "es un tipo de"],
    "applied_in": ["se aplica en", "applied in", "aplicado en"],
}


def _detect_explicit_type(sentence: str) -> Optional[str]:
    """Detecta tipo de relacion desde marca explicita en la oracion del link.

    Nunca infiere sin revision: solo asigna tipo si hay marca explicita.
    """
    normalized_sentence = normalize(sentence)
    for relation_type, markers in TYPE_MARKERS.items():
        for marker in markers:
            if phrase_position(normalized_sentence, marker) >= 0:
                return relation_type
    return None


def _extract_quoted_sentences(sentence: str, section: str) -> str:
    """Captura la oracion y seccion donde aparece el link como explicacion quoted."""
    text = (sentence or "").strip()
    if section:
        return f"[{section}] {text}"
    return text


def assign_type(rel: Relation, sentence: str) -> Relation:
    """Asigna tipo desde marca explicita o 'untyped'. Nunca infiere sin revision."""
    relation_type = _detect_explicit_type(sentence)
    if relation_type:
        rel.type = RelationType(relation_type)
        rel.type_basis = TypeBasis.explicit
    else:
        rel.type = RelationType.untyped
        rel.type_basis = TypeBasis.none
    return rel


def extract_quoted(rel: Relation, sentence: str, section: str) -> Relation:
    """Asigna explicacion quoted desde la oracion del link."""
    text = _extract_quoted_sentences(sentence, section)
    if text:
        rel.explanation = Explanation(
            text=text,
            status=ExplanationStatus.quoted,
            evidence_chunk_ids=[],
        )
    return rel


def generate_draft(rel: Relation, concepts: dict) -> Relation:
    """Diferido/priorizado: borrador con modelo (P2). Stub por ahora."""
    # Se implementara cuando haya presupuesto de revision humana.
    return rel


def enrich_relations(relations: List[Relation],
                          wikilinks_info: List[dict]) -> List[Relation]:
    """Enriquece cada relacion con tipo y explicacion quoted.

    wikilinks_info: lista de dicts con keys: source_uid, target_uid, oracion, seccion.
    """
    # Indexar info de wikilinks por par (source, target)
    info_index: Dict[Tuple[str, str], dict] = {}
    for info in wikilinks_info:
        key = (info.get("source_uid", ""), info.get("target_uid", ""))
        if key not in info_index:
            info_index[key] = info

    for rel in relations:
        key = (rel.source_uid, rel.target_uid)
        info = info_index.get(key, {})
        sentence = info.get("oracion", "")
        section = info.get("seccion", "")
        assign_type(rel, sentence)
        extract_quoted(rel, sentence, section)

    return relations


def collapse_reciprocal(relations: List[Relation]) -> List[Relation]:
    """Colapsa pares reciprocos (A->B y B->A) en una conexion unica.

    Los links de 'Relacionados' son simetricos: si A lista B y B lista A, es una
    sola conexion mutua, no dos. Un tipo tiene direccion ("A usa B"), asi que se
    conserva la de la relacion tipada; sin tipo, uid menor -> uid mayor.
    Reduce el grafo a conexiones unicas sin perder provenance: la explicacion
    quoted se mantiene.
    """
    by_pair: Dict[Tuple[str, str], List[Relation]] = {}
    for r in relations:
        if r.source_uid == r.target_uid:
            continue  # self-loop defensivo
        key = tuple(sorted((r.source_uid, r.target_uid)))
        by_pair.setdefault(key, []).append(r)

    out: List[Relation] = []
    for key in sorted(by_pair):
        group = by_pair[key]
        a, b = key
        base = next((r for r in group if r.source_uid == a), group[0])
        other = next((r for r in group if r is not base), None)
        # tipo: preferir tipado sobre untyped
        relation_type = base
        if base.type == RelationType.untyped and other is not None and other.type != RelationType.untyped:
            relation_type = other
        # explicacion: preferir la que tiene texto (base primero)
        explanation = base.explanation
        if (explanation is None or not explanation.text) and other is not None and other.explanation is not None:
            explanation = other.explanation
        source, target = (a, b) if relation_type.type == RelationType.untyped \
            else (relation_type.source_uid, relation_type.target_uid)
        out.append(Relation(
            uid=relation_uid(source, target),
            source_uid=source,
            target_uid=target,
            type=relation_type.type,
            type_basis=relation_type.type_basis,
            explanation=explanation,
            cross_area=base.cross_area,
        ))
    return out


def apply_curated_explanations(relations: List[Relation],
                                  curated_path) -> List[Relation]:
    """Aplica el archivo curado de explicaciones revisadas por humanos.

    Se llama DESPUES de `colapsar_reciprocas`: solo entonces los uid son
    canonicos. Si el archivo no existe, no-op (el build sigue determinista).
    Un uid curado que ya no existe es un bug de curaduria: aborta la etapa,
    no se ignora en silencio.
    """
    path = Path(curated_path)
    if not path.exists():
        return relations
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    curated = data.get("explanations") or {}
    if not isinstance(curated, dict):
        raise AbortStage("curated_explanations_invalid", stage="C4",
                         detail={"motivo": "`explanations` debe ser un mapa uid -> entrada"})

    # La direccion puede cambiar al enriquecer; el par es el mismo.
    by_uid = {relation_uid(r.target_uid, r.source_uid): r for r in relations}
    by_uid.update({r.uid: r for r in relations})
    for uid in sorted(curated):
        entry = curated[uid] or {}
        rel = by_uid.get(uid)
        if rel is None:
            raise AbortStage("curated_relation_missing", stage="C4",
                             detail={"uid": uid,
                                      "motivo": "explicacion curada para una relacion inexistente"})
        text = (entry.get("text") or "").strip()
        if not text:
            raise AbortStage("curated_explanation_invalid", stage="C4",
                             detail={"uid": uid, "motivo": "falta `text`"})
        raw_state = str(entry.get("status") or "reviewed")
        try:
            state = ExplanationStatus(raw_state)
        except ValueError:
            raise AbortStage("curated_explanation_invalid", stage="C4",
                             detail={"uid": uid, "motivo": f"status invalido: {raw_state}"}) from None
        previous_evidence = list(rel.explanation.evidence_chunk_ids) if rel.explanation else []
        rel.explanation = Explanation(
            text=text,
            status=state,
            evidence_chunk_ids=previous_evidence,
        )
        relation_type = entry.get("type")
        if relation_type:
            if relation_type not in VALID_TYPES:
                raise AbortStage("curated_explanation_invalid", stage="C4",
                                 detail={"uid": uid, "motivo": f"tipo invalido: {relation_type}"})
            rel.type = RelationType(relation_type)
            rel.type_basis = TypeBasis.reviewed
    return relations


# Excepciones
class RelationError(AbortStage):
    pass


class ReviewNotFoundError(RelationError):
    pass
