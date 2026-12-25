# -*- coding: utf-8 -*-
"""Orchestrates the L0-L11 query (L3, layer 19)."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from ikm.contracts.config import Config
from ikm.api.chat.scope import classify_scope
from ikm.api.limits.quotas import QuotaManager
from ikm.api.limits.budget import BudgetManager
from ikm.api.limits.abuse import AbuseTracker
from ikm.api.retrieval.bm25 import BM25Index
from ikm.api.retrieval.entities import link_entities
from ikm.api.retrieval.hybrid import retrieve
from ikm.api.verify.verifier import verify
from ikm.api.llm.adapter import LLMAdapter
from ikm.api.llm.prompts import render_p1

log = logging.getLogger("ikm.chat")

MAX_HISTORY_TURNS = 6
MAX_TURN_CHARS = 600


def _get_field(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _degradation_reason(exc: Exception) -> str:
    """Reason for a failure that is safe to publish: the code, never the provider's text."""
    cause = getattr(exc, "cause", None)
    return {"rate_limit": "rate_limited"}.get(cause, cause) if cause else "provider_error"


class ChatOrchestrator:
    """Orchestrates the L0-L11 query pipeline."""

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
        """BM25 index built ONCE per set of chunks.

        Prefers the index precomputed in the release (lexical-index.json); if the
        release does not include it, builds it in memory a single time.
        It used to be rebuilt on every query.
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

    def process_query(self, user_id: str, ip: str, message: str,
                          release_id: str,
                          history: Optional[List[Any]] = None) -> Dict[str, Any]:
        """L0-L11 pipeline. Returns a ChatResponse as a dict."""
        # L0: Authentication (assumed done by the caller)
        # L1: Validation
        if len(message) > self.config.limites.max_message_chars:
            return self._error_response("message_too_long", 422)
        message = message.strip()
        if not message:
            return self._error_response("empty_message", 422)

        # L2: Cheap limits
        try:
            self.quota.check_cheap_limits(user_id, ip, message)
        except Exception as e:
            return self._error_response(_degradation_reason(e), 429, retry_after=getattr(e, "detail", {}).get("retry_after"))

        # From L3 on, every path that got past check_cheap_limits already holds a
        # concurrency slot; the finally block always releases it.
        reservation = None
        try:
            # L3: Preliminary scope (project entities, to cover the 10 areas)
            entities = link_entities(message, self._get_concepts())
            scope = classify_scope(message, entities)
            if scope == "smalltalk":
                return self._smalltalk_response()
            if scope == "out":
                self.abuse.record_offtopic(user_id)
                return self._out_of_scope_response()

            # L4: Retrieval
            _, chunks, relations = retrieve(
                message, self._get_concepts(), self._get_relations(), self._chunks, self._get_bm25_index(),
                max_chars=self.config.limites.max_tokens_contexto_recuperacion * 4)
            concepts = self._related_concepts(entities, chunks)

            if self.llm is None:
                return self._degraded_response(chunks, concepts, "no_llm")

            # L5: Prompt assembly
            uids = [c["uid"] for c in concepts]
            prompt = render_p1(self._build_context(chunks, relations), uids,
                               self._build_history(history), message)

            # L6: Budget reservation based on the actual prompt
            estimate = self.budget.estimate_tokens(prompt, 0)
            try:
                reservation = self.budget.reserve_budget(user_id, estimate)
            except Exception as e:
                return self._degraded_response(chunks, concepts, _degradation_reason(e))

            # L7: Model call
            try:
                llm_response = self.llm.chat_json([{"role": "user", "content": prompt}])
            except Exception as e:
                log.warning("fallo del modelo: %s", _degradation_reason(e))
                return self._degraded_response(chunks, concepts, _degradation_reason(e))

            # L8: Accounting. It goes before verification: the tokens are already
            # spent even if the answer turns out to be useless.
            token_usage = llm_response.get("usage") if isinstance(llm_response, dict) else None
            actual = token_usage.get("total_tokens") if isinstance(token_usage, dict) else None
            self.budget.record_actual_usage(
                reservation, actual if isinstance(actual, int) and actual > 0 else estimate)

            # L9: Verification
            try:
                verified = verify(llm_response, chunks, self.release)
            except Exception:
                log.exception("la verificacion fallo con una salida del modelo")
                verified = None
            if not isinstance(verified, dict) or not verified.get("blocks"):
                return self._degraded_response(chunks, concepts, "invalid_response")

            # L10: Response
            verified.pop("usage", None)
            verified["concepts"] = concepts
            verified["release_id"] = release_id
            verified["limits"] = {}
            verified["degraded"] = False
            return verified
        finally:
            if reservation is not None and not reservation.released:
                self.budget.release_reservation(reservation)
            self.quota.release_concurrency(user_id)

    def _get_concepts(self) -> List[Dict[str, Any]]:
        """Concept index: release.json (with slug and aliases) or graph.json."""
        for file, key in (("release.json", "concepts"), ("graph.json", "nodes")):
            try:
                items = self.release.load_json(file).get(key) or []
            except Exception:
                continue
            if items:
                return [c for c in items if c.get("uid")]
        return []

    def _get_relations(self) -> List[Any]:
        if self.release is None:
            return []
        try:
            data = self.release.load_json("relations.json")
            if isinstance(data, dict):
                return data.get("relations", [])
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _related_concepts(self, entities: List[str], chunks: List[Any]) -> List[Dict[str, str]]:
        by_uid = {c["uid"]: c for c in self._get_concepts()}
        uids = dict.fromkeys(entities + [_get_field(ch, "entity_uid") for ch in chunks])
        return [{"uid": u, "title": by_uid[u].get("title", ""), "slug": by_uid[u].get("slug") or ""}
                for u in uids if u in by_uid][:6]

    def _build_context(self, chunks: List[Any], relations: List[Dict[str, Any]]) -> str:
        parts = [f'<doc id="{_get_field(ch, "chunk_id")}" class="{_get_field(ch, "source_class") or "A"}">'
                  f'{_get_field(ch, "text")}</doc>' for ch in chunks]
        titles = {c["uid"]: c.get("title", "") for c in self._get_concepts()}
        lines = [f'- {titles.get(r["source_uid"], "")} -> {titles.get(r["target_uid"], "")}'
                  f' ({r["relation_type"]}): {r["explanation"][:300]}' for r in relations]
        if lines:
            parts.append("RELACIONES DEL MAPA:\n" + "\n".join(lines))
        return "\n".join(parts)

    @staticmethod
    def _build_history(history: Optional[List[Any]]) -> str:
        """Last turns, bounded. Only user/assistant roles: the client sends this."""
        turns: List[Tuple[str, str]] = []
        for t in history if isinstance(history, list) else []:
            if isinstance(t, dict) and t.get("role") in ("user", "assistant") \
                    and isinstance(t.get("content"), str):
                turns.append((t["role"], t["content"][:MAX_TURN_CHARS]))
        return "\n".join(f"{role}: {text}" for role, text in turns[-MAX_HISTORY_TURNS:])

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

    def _degraded_response(self, chunks: List[Any], concepts: List[Dict[str, str]],
                           reason: str) -> Dict[str, Any]:
        """Retrieval without a model: passages from the map, with their citation."""
        blocks = [{"text": (_get_field(ch, "text") or "")[:300], "basis": "documented",
                   "sources": [_get_field(ch, "chunk_id")]} for ch in chunks[:3]]
        return {
            "blocks": blocks or [{"text": "No hay documentacion disponible.",
                                  "basis": "general", "sources": []}],
            "concepts": concepts,
            "scope": {"class": "in_project", "offtopic_today": 0},
            "degraded": True,
            "degraded_reason": reason,
        }
