# -*- coding: utf-8 -*-
"""Orquesta la consulta L0-L11 (L3, capa 19)."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from ikm.contracts.config import Config
from ikm.contracts.errors import AbortStage
from ikm.api.chat.scope import clasificar_alcance
from ikm.api.limits.quotas import QuotaManager
from ikm.api.limits.budget import BudgetManager
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.retrieval.bm25 import BM25Index
from ikm.api.retrieval.entities import enlazar_entidades
from ikm.api.retrieval.graph_expand import expandir_por_grafo
from ikm.api.verify.verifier import verificar
from ikm.api.llm.adapter import LLMAdapter
from ikm.api.llm.prompts import render_p1

log = logging.getLogger("ikm.chat")

MAX_TURNOS_HISTORIAL = 6
MAX_CHARS_TURNO = 600


def _campo(obj: Any, nombre: str, default: Any = None) -> Any:
    return obj.get(nombre, default) if isinstance(obj, dict) else getattr(obj, nombre, default)


def _motivo(exc: Exception) -> str:
    """Motivo publicable de un fallo: el codigo, nunca el texto del proveedor."""
    causa = getattr(exc, "causa", None)
    return {"rate_limit": "rate_limited"}.get(causa, causa) if causa else "provider_error"


class ChatOrchestrator:
    """Orquesta el pipeline de consulta L0-L11."""

    def __init__(self, config: Config, release: Any, quota_manager: QuotaManager,
                 budget_manager: BudgetManager, abuse_tracker: AbuseTracker,
                 llm_adapter: Optional[LLMAdapter] = None):
        self.config = config
        self.release = release
        self.quota = quota_manager
        self.budget = budget_manager
        self.abuse = abuse_tracker
        self.llm = llm_adapter
        self._chunks: List[Any] = []
        self._bm25_index: Optional[BM25Index] = None

    def set_chunks(self, chunks: List[Any]) -> None:
        self._chunks = chunks
        self._bm25_index = None

    def _get_bm25_index(self) -> BM25Index:
        """Indice BM25 construido UNA vez por conjunto de chunks.

        Prefiere el indice precomputado del release (lexical-index.json);
        si el release no lo trae, lo construye en memoria una sola vez.
        Antes se reconstruia en cada consulta.
        """
        if self._bm25_index is None:
            precomputed = None
            if self.release is not None and hasattr(self.release, "load_json"):
                try:
                    precomputed = self.release.load_json("lexical-index.json")
                except Exception:
                    precomputed = None
            self._bm25_index = BM25Index(self._chunks, precomputed=precomputed)
        return self._bm25_index

    def procesar_consulta(self, user_id: str, ip: str, message: str,
                          release_id: str,
                          historial: Optional[List[Any]] = None) -> Dict[str, Any]:
        """Pipeline L0-L11. Devuelve ChatResponse como dict."""
        # L0: Autenticacion (asumida por el caller)
        # L1: Validacion
        if len(message) > self.config.limites.max_message_chars:
            return self._error_response("message_too_long", 422)
        message = message.strip()
        if not message:
            return self._error_response("empty_message", 422)

        # L2: Limites baratos
        try:
            self.quota.verificar_limites_baratos(user_id, ip, message)
        except Exception as e:
            return self._error_response(_motivo(e), 429, retry_after=getattr(e, "detalle", {}).get("retry_after"))

        # L3 en adelante: todo camino que salio de verificar_limites_baratos
        # ya adquirio un slot de concurrencia; el finally lo libera siempre.
        reservation = None
        try:
            # L3: Alcance preliminar (entidades del proyecto para cubrir las 10 areas)
            entidades = enlazar_entidades(message, self._get_conceptos())
            scope = clasificar_alcance(message, entidades)
            if scope == "smalltalk":
                return self._smalltalk_response()
            if scope == "out":
                self.abuse.registrar_offtopic(user_id)
                return self._out_of_scope_response()

            # L4: Recuperacion. Las fichas nombradas van primero; BM25 completa.
            encontrados = [r["chunk"] for r in self._get_bm25_index().buscar(message, top_k=20)]
            expansion = expandir_por_grafo(entidades[:4], self._get_relaciones(), self._chunks)
            relaciones = [x for x in expansion if x["type"] == "relation"]
            chunks = self._elegir_chunks(
                [x["chunk"] for x in expansion if x["type"] == "chunk"] + encontrados)
            conceptos = self._conceptos_relacionados(entidades, chunks)

            if self.llm is None:
                return self._degraded_response(chunks, conceptos, "no_llm")

            # L5: Armado del prompt
            uids = [c["uid"] for c in conceptos]
            prompt = render_p1(self._armar_contexto(chunks, relaciones), uids,
                               self._armar_historial(historial), message)

            # L6: Reserva de presupuesto sobre el prompt real
            estimacion = self.budget.estimar_tokens(prompt, 0)
            try:
                reservation = self.budget.reservar_presupuesto(user_id, estimacion)
            except Exception as e:
                return self._degraded_response(chunks, conceptos, _motivo(e))

            # L7: Llamada al modelo
            try:
                llm_response = self.llm.chat_json([{"role": "user", "content": prompt}])
            except Exception as e:
                log.warning("fallo del modelo: %s", _motivo(e))
                return self._degraded_response(chunks, conceptos, _motivo(e))

            # L8: Contabilidad. Va antes de verificar: los tokens ya se gastaron
            # aunque la respuesta no sirva.
            uso = llm_response.get("usage") if isinstance(llm_response, dict) else None
            reales = uso.get("total_tokens") if isinstance(uso, dict) else None
            self.budget.contabilizar_uso_real(
                reservation, reales if isinstance(reales, int) and reales > 0 else estimacion)

            # L9: Verificacion
            try:
                verified = verificar(llm_response, chunks, self.release)
            except Exception:
                log.exception("la verificacion fallo con una salida del modelo")
                verified = None
            if not isinstance(verified, dict) or not verified.get("blocks"):
                return self._degraded_response(chunks, conceptos, "invalid_response")

            # L10: Respuesta
            verified.pop("usage", None)
            verified["concepts"] = conceptos
            verified["release_id"] = release_id
            verified["limits"] = {}
            verified["degraded"] = False
            return verified
        finally:
            if reservation is not None and not reservation.released:
                self.budget.liberar_reserva(reservation)
            self.quota.release_concurrency(user_id)

    def _get_conceptos(self) -> List[Dict[str, Any]]:
        """Indice de conceptos: release.json (con slug y alias) o graph.json."""
        for archivo, clave in (("release.json", "concepts"), ("graph.json", "nodes")):
            try:
                items = self.release.load_json(archivo).get(clave) or []
            except Exception:
                continue
            if items:
                return [c for c in items if c.get("uid")]
        return []

    def _get_relaciones(self) -> List[Any]:
        if self.release is None:
            return []
        try:
            data = self.release.load_json("relations.json")
            if isinstance(data, dict):
                return data.get("relations", [])
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _elegir_chunks(self, candidatos: List[Any]) -> List[Any]:
        """Sin repetidos y dentro del tope de contexto (~4 caracteres por token)."""
        restante = self.config.limites.max_tokens_contexto_recuperacion * 4
        vistos: set[str] = set()
        elegidos: List[Any] = []
        for ch in candidatos:
            cid, largo = _campo(ch, "chunk_id"), len(_campo(ch, "text") or "")
            if not cid or cid in vistos or not largo or largo > restante:
                continue
            vistos.add(cid)
            restante -= largo
            elegidos.append(ch)
        return elegidos

    def _conceptos_relacionados(self, entidades: List[str], chunks: List[Any]) -> List[Dict[str, str]]:
        por_uid = {c["uid"]: c for c in self._get_conceptos()}
        uids = dict.fromkeys(entidades + [_campo(ch, "entity_uid") for ch in chunks])
        return [{"uid": u, "title": por_uid[u].get("title", ""), "slug": por_uid[u].get("slug") or ""}
                for u in uids if u in por_uid][:6]

    def _armar_contexto(self, chunks: List[Any], relaciones: List[Dict[str, Any]]) -> str:
        partes = [f'<doc id="{_campo(ch, "chunk_id")}" class="{_campo(ch, "source_class") or "A"}">'
                  f'{_campo(ch, "text")}</doc>' for ch in chunks]
        titulos = {c["uid"]: c.get("title", "") for c in self._get_conceptos()}
        lineas = [f'- {titulos.get(r["source_uid"], "")} -> {titulos.get(r["target_uid"], "")}'
                  f' ({r["relation_type"]}): {r["explanation"][:300]}' for r in relaciones]
        if lineas:
            partes.append("RELACIONES DEL MAPA:\n" + "\n".join(lineas))
        return "\n".join(partes)

    @staticmethod
    def _armar_historial(historial: Optional[List[Any]]) -> str:
        """Ultimos turnos, acotados. Solo roles user/assistant: lo manda el cliente."""
        turnos: List[Tuple[str, str]] = []
        for t in historial if isinstance(historial, list) else []:
            if isinstance(t, dict) and t.get("role") in ("user", "assistant") \
                    and isinstance(t.get("content"), str):
                turnos.append((t["role"], t["content"][:MAX_CHARS_TURNO]))
        return "\n".join(f"{rol}: {texto}" for rol, texto in turnos[-MAX_TURNOS_HISTORIAL:])

    def _error_response(self, reason: str, status: int, retry_after: Any = None) -> Dict[str, Any]:
        return {
            "error": reason,
            "status": status,
            "retry_after": retry_after,
            "degraded": True,
        }

    def _smalltalk_response(self) -> Dict[str, Any]:
        return {
            "blocks": [{"text": "Hola! Soy el asistente de IT Knowledge Map. Preguntame sobre ingenieria de software.", "basis": "general", "sources": []}],
            "scope": {"class": "smalltalk", "offtopic_today": 0},
            "degraded": False,
        }

    def _out_of_scope_response(self) -> Dict[str, Any]:
        return {
            "blocks": [{"text": "Esa consulta esta fuera del alcance de IT Knowledge Map. Preguntame sobre ingenieria de software.", "basis": "general", "sources": []}],
            "scope": {"class": "out", "offtopic_today": 0},
            "degraded": False,
        }

    def _degraded_response(self, chunks: List[Any], conceptos: List[Dict[str, str]],
                           reason: str) -> Dict[str, Any]:
        """Recuperacion sin modelo: pasajes del mapa, con su cita."""
        blocks = [{"text": (_campo(ch, "text") or "")[:300], "basis": "documented",
                   "sources": [_campo(ch, "chunk_id")]} for ch in chunks[:3]]
        return {
            "blocks": blocks or [{"text": "No hay documentacion disponible.",
                                  "basis": "general", "sources": []}],
            "concepts": conceptos,
            "scope": {"class": "in_project", "offtopic_today": 0},
            "degraded": True,
            "degraded_reason": reason,
        }
