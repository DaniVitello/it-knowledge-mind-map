# -*- coding: utf-8 -*-
"""C4 — Relaciones: tipo y explicacion (L1, capa 6).

Asigna tipo (8 + untyped) y explicacion (quoted/authored/derived/reviewed/stale).
El tipo nunca se infiere sin revision.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from ikm.contracts.errors import AbortStage
from ikm.contracts.release import (
    Explanation, ExplanationStatus, ExplanationView, Relation, RelationType, TypeBasis,
)
from ikm.contracts.ids import uid_relacion
from ikm.content.explain import problemas_bloqueantes, validar_borrador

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


def _normalizar(s: str) -> str:
    return (s or "").lower().strip()


def _detectar_tipo_explicito(oracion: str) -> Optional[str]:
    """Detecta tipo de relacion desde marca explicita en la oracion del link.

    Nunca infiere sin revision: solo asigna tipo si hay marca explicita.
    """
    oracion_n = _normalizar(oracion)
    for tipo, marcas in MARCAS_TIPO.items():
        for marca in marcas:
            if marca in oracion_n:
                return tipo
    return None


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


def generar_borrador(rel: Relation, conceptos: dict) -> Relation:
    """Diferido/priorizado: borrador con modelo (P2). Stub por ahora."""
    # Se implementara cuando haya presupuesto de revision humana.
    return rel


def enriquecer_relaciones(relaciones: List[Relation],
                          wikilinks_info: List[dict]) -> List[Relation]:
    """Asigna el tipo explicito desde la oracion del link (nunca lo infiere).

    La explicacion publicada NO sale de aca: solo prosa LLM validada o
    curado humano entran al release (C4b; el fallback de reglas/quoted se
    elimino por decision del autor: empeoraba el producto).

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

    return relaciones


def colapsar_reciprocas(relaciones: List[Relation]) -> List[Relation]:
    """Colapsa pares reciprocos (A->B y B->A) en una conexion unica.

    Los links de 'Relacionados' son simetricos: si A lista B y B lista A, es una
    sola conexion mutua, no dos. Direccion canonica = uid menor -> uid mayor
    (determinista). Conserva el tipo tipado si existe y la explicacion con texto.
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
        out.append(Relation(
            uid=uid_relacion(a, b),
            source_uid=a,
            target_uid=b,
            type=tipo_rel.type,
            type_basis=tipo_rel.type_basis,
            explanation=expl,
            cross_area=base.cross_area,
        ))
    return out


def _limpiar_para_publicar(texto: str) -> str:
    """Texto listo para el release: sin sintaxis wikilink ni marca de seccion."""
    s = re.sub(r"\[\[([^|\]]+)(?:\|([^\]]+))?\]\]",
               lambda m: (m.group(2) or m.group(1)).split("/")[-1].strip(), texto or "")
    s = re.sub(r"^\[[^\]]+\]\s*", "", s.strip())
    return s.strip()


def _vistas_contrato(vistas: Dict[str, Any]) -> Dict[str, ExplanationView]:
    out: Dict[str, ExplanationView] = {}
    for lado in ("source", "target"):
        v = (vistas or {}).get(lado) or {}
        if v.get("text"):
            out[lado] = ExplanationView(
                text=_limpiar_para_publicar(str(v["text"])),
                evidence=[str(e) for e in (v.get("evidence") or [])],
            )
    return out


def aplicar_borradores_llm(relaciones: List[Relation],
                           borradores: Dict[str, Any],
                           conceptos: Dict[str, Any],
                           areas: Dict[str, str],
                           framing: Optional[Dict[str, str]] = None) -> List[Relation]:
    """Aplica borradores P-E como `derived`; sin borrador valido no hay
    explicacion publicada (el fallback de reglas se elimino: su texto de
    auditoria empeoraba el producto).

    Revalida en el merge (defensa en profundidad) con el MISMO vocabulario
    que la autoria (areas + framing de area, `framing=`): bloquean V1/V2/V9
    (forma, inventos, capsulas) y V8 (limites) solo cuando la entrada trae
    el dato de evidencia persistido (`con_evidencia`). V3-V7 son
    advertencias de calidad que no descartan el borrador. `failed` tampoco
    entra. Nunca publica `type_proposal` como tipo (§16.4). Sin modelo:
    solo lee el dict ya generado por la herramienta de autoria.

    Por que V8 es condicional (T-004 major 2): la autoria calcula
    `con_evidencia` con evidencia de vistas, terminos de las reglas o
    mencion en la ruta de estudio, datos que el borrador no persiste y el
    merge no puede recomputar. Si la entrada no trae `con_evidencia`
    (borradores viejos), el merge NO re-bloquea por V8: re-derivar el
    criterio con lo visible en la entrada descartaba en silencio
    borradores que la autoria ya acepto. Persistir el dato en la autoria
    y compartir la funcion es trabajo de T-005; hasta entonces rige esta
    regla tolerante.
    """
    if not borradores:
        return relaciones
    vocab_extra = dict(areas)
    vocab_extra.update({f"framing:{k}": v for k, v in (framing or {}).items()})
    for rel in relaciones:
        entrada = borradores.get(rel.uid) or {}
        if not entrada or entrada.get("estado") == "failed":
            continue
        fa = conceptos.get(rel.source_uid) or {}
        fb = conceptos.get(rel.target_uid) or {}
        if not fa or not fb:
            continue
        # Evidencia (T-004 major 2): unico criterio compartido en el merge.
        # Si la entrada trae el dato persistido por la autoria, usarlo tal
        # cual; si no lo trae (borradores viejos), no re-bloquear por V8.
        trae_con_evidencia = "con_evidencia" in entrada
        con_evidencia = bool(entrada["con_evidencia"]) if trae_con_evidencia else True
        problemas = validar_borrador(entrada, fa, fb, vocab_extra,
                                     con_evidencia=con_evidencia)
        bloqueantes = problemas_bloqueantes(problemas)
        if not trae_con_evidencia:
            bloqueantes = [p for p in bloqueantes if not p.startswith("V8")]
        if bloqueantes:
            continue
        evid = entrada.get("evidence") or {}
        rel.explanation = Explanation(
            text=_limpiar_para_publicar(str(entrada.get("summary") or "")),
            status=ExplanationStatus.derived,
            evidence_chunk_ids=list(rel.explanation.evidence_chunk_ids) if rel.explanation else [],
            core=_limpiar_para_publicar(str(entrada.get("why") or "")),
            views={
                "source": ExplanationView(
                    text=_limpiar_para_publicar(str(entrada.get("from_source") or "")),
                    evidence=[str(e) for e in (evid.get("source") or [])]),
                "target": ExplanationView(
                    text=_limpiar_para_publicar(str(entrada.get("from_target") or "")),
                    evidence=[str(e) for e in (evid.get("target") or [])]),
            },
            summary=str(entrada.get("summary") or "").strip() or None,
            how=str(entrada.get("how") or "").strip() or None,
            when=str(entrada.get("when") or "").strip() or None,
            clarify=(str(entrada["clarify"]).strip() or None) if entrada.get("clarify") else None,
        )
    return relaciones


def _vistas_desde_curado(entrada: Dict[str, Any], previa: Optional[Explanation]) -> Dict[str, ExplanationView]:
    if isinstance(entrada.get("views"), dict) and entrada["views"]:
        return _vistas_contrato(entrada["views"]) or (dict(previa.views) if previa else {})
    if entrada.get("from_source") or entrada.get("from_target"):
        evid = entrada.get("evidence") or {}
        return _vistas_contrato({
            "source": {"text": entrada.get("from_source") or "", "evidence": evid.get("source") or []},
            "target": {"text": entrada.get("from_target") or "", "evidence": evid.get("target") or []},
        })
    return dict(previa.views) if previa else {}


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

    por_uid = {r.uid: r for r in relaciones}
    for uid in sorted(curadas):
        entrada = curadas[uid] or {}
        rel = por_uid.get(uid)
        if rel is None:
            raise AbortStage("curated_relation_missing", etapa="C4",
                             detalle={"uid": uid,
                                      "motivo": "explicacion curada para una relacion inexistente"})
        texto = (entrada.get("text") or entrada.get("summary") or "").strip()
        if not texto:
            raise AbortStage("curated_explanation_invalid", etapa="C4",
                             detalle={"uid": uid, "motivo": "falta `text` (o `summary`)"})
        estado_raw = str(entrada.get("status") or "reviewed")
        try:
            estado = ExplanationStatus(estado_raw)
        except ValueError:
            raise AbortStage("curated_explanation_invalid", etapa="C4",
                             detalle={"uid": uid, "motivo": f"status invalido: {estado_raw}"}) from None
        previa = rel.explanation
        evidencia_previa = list(previa.evidence_chunk_ids) if previa else []
        # Campos P-E opcionales: lo curado que no trae un campo conserva el previo.
        rel.explanation = Explanation(
            text=texto,
            status=estado,
            evidence_chunk_ids=evidencia_previa,
            core=(str(entrada.get("core") or entrada.get("why") or "").strip()
                  or (previa.core if previa else None)),
            views=_vistas_desde_curado(entrada, previa),
            summary=(str(entrada.get("summary") or "").strip()
                     or (previa.summary if previa else None)),
            how=(str(entrada.get("how") or "").strip()
                 or (previa.how if previa else None)),
            when=(str(entrada.get("when") or "").strip()
                  or (previa.when if previa else None)),
            clarify=(str(entrada["clarify"]).strip() or None) if entrada.get("clarify")
                    else (previa.clarify if previa else None),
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
