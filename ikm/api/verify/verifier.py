# -*- coding: utf-8 -*-
"""Verificacion determinista de respuestas (L3, capa 17)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

from ikm.contracts.errors import AbortStage


class VerificationError(AbortStage):
    pass


class ResponseVerifier:
    """Verifica una respuesta del chatbot segun V1-V10."""

    def __init__(self, release: Any, retrieved_chunks: List[Any]):
        self.release = release
        self.retrieved_chunks = retrieved_chunks
        self.retrieved_ids: Set[str] = set()
        for ch in retrieved_chunks:
            cid = getattr(ch, "chunk_id", None) or (ch.get("chunk_id") if isinstance(ch, dict) else None)
            if cid:
                self.retrieved_ids.add(cid)
        # Collect valid uids from release
        self.valid_concept_uids: Set[str] = set()
        self.valid_relation_uids: Set[str] = set()
        self.valid_record_uids: Set[str] = set()
        self._load_valid_uids()

    def _load_json(self, relative_path: str) -> Any:
        """Carga un JSON del release; None si el archivo no esta."""
        if not hasattr(self.release, "load_json"):
            return None
        try:
            return self.release.load_json(relative_path)
        except Exception:
            return None

    @staticmethod
    def _uids_from(data: Any, list_keys: tuple, *uid_keys: str) -> Set[str]:
        """Extrae uids de las listas conocidas dentro de `data` (dict o lista)."""
        items: List[Any] = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            for key in list_keys:
                value = data.get(key)
                if isinstance(value, list):
                    items = value
                    break
        out: Set[str] = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            for key in uid_keys:
                uid = item.get(key)
                if uid:
                    out.add(uid)
                    break
        return out

    def _load_valid_uids(self) -> None:
        """Carga uids validos desde el release.

        Conceptos: nodos de graph.json (y concepts/index.json si existe).
        Relaciones: relations.json (lista de Relation o dict con "relations").
        Journey: solo si el release trae registros; sin archivo el conjunto
        queda vacio, que es el comportamiento honesto (no un error).
        """
        if self.release is None:
            return
        # Concept uids
        graph = self._load_json("graph.json")
        self.valid_concept_uids |= self._uids_from(graph, ("nodes",), "uid")
        self.valid_concept_uids |= self._uids_from(
            self._load_json("concepts/index.json"),
            ("concepts", "items", "nodes"), "uid")
        # Relation uids
        self.valid_relation_uids |= self._uids_from(
            self._load_json("relations.json"),
            ("relations",), "uid", "relation_uid")
        self.valid_relation_uids |= self._uids_from(
            graph, ("relations", "edges"), "uid", "relation_uid")
        # Journey record uids (ausente en releases sin registros curados)
        for path in ("journey.json", "journey/records.json",
                     "journey/index.json", "records.json"):
            self.valid_record_uids |= self._uids_from(
                self._load_json(path),
                ("records", "journey_records", "items"), "uid", "record_uid")

    def _is_valid_uid(self, uid: str) -> bool:
        return uid in self.valid_concept_uids or uid in self.valid_relation_uids or uid in self.valid_record_uids

    def verificar(self, respuesta: Dict[str, Any]) -> Dict[str, Any]:
        """Aplica V1-V10. Devuelve la respuesta corregida."""
        # V1: validar contra esquema (basico)
        if not isinstance(respuesta, dict):
            return {"blocks": [], "degraded": True}

        blocks = respuesta.get("blocks", [])
        if not isinstance(blocks, list):
            blocks = []
        # El modelo puede devolver bloques vacios o con tipos equivocados.
        blocks = [b for b in blocks if isinstance(b, dict)
                  and isinstance(b.get("text"), str) and b["text"].strip()]
        respuesta["blocks"] = blocks

        # V2: toda fuente citada esta en el conjunto recuperado
        for block in blocks:
            if not isinstance(block, dict):
                continue
            sources = block.get("sources", [])
            block["sources"] = [s for s in sources if isinstance(s, str) and s in self.retrieved_ids] \
                if isinstance(sources, list) else []

        # V3: bloque documented tiene al menos una fuente valida
        kept_blocks = []
        for block in blocks:
            if not isinstance(block, dict):
                kept_blocks.append(block)
                continue
            basis = block.get("basis", "")
            sources = block.get("sources", [])
            if basis == "documented" and not sources:
                # Si menciona entidades del proyecto, eliminar; si no, pasar a general
                text = block.get("text", "")
                if re.search(r"\bc_[A-Z0-9]+\b", text):
                    continue
                block["basis"] = "general"
            kept_blocks.append(block)
        blocks = kept_blocks

        # V4: relation_claim documentado referencia relacion existente
        relation_claims = respuesta.get("relation_claims", [])
        if isinstance(relation_claims, list):
            for rc in relation_claims:
                if not isinstance(rc, dict):
                    continue
                if rc.get("basis") == "documented":
                    # Verificar que la relacion existe
                    ruid = rc.get("relation_uid")
                    if ruid and ruid not in self.valid_relation_uids:
                        rc["basis"] = "inferred"

        # V5: derived/stale nunca como documentada
        # (manejado por el backend al cargar relaciones)

        # V6: journey_claim corresponde al kind del registro
        journey_claims = respuesta.get("journey_claims", [])
        if isinstance(journey_claims, list):
            respuesta["journey_claims"] = [
                jc for jc in journey_claims
                if not isinstance(jc, dict)
                or not jc.get("record_uid")
                or jc.get("record_uid") in self.valid_record_uids
            ]

        # V7: acciones y sugerencias usan uid del release y tipo permitido
        ui_actions = respuesta.get("ui_actions", [])
        if isinstance(ui_actions, list):
            valid_actions = []
            for action in ui_actions:
                if not isinstance(action, dict):
                    continue
                atype = action.get("type")
                if atype not in ("highlight_nodes", "open_concept", "open_record", "open_relation", "open_view", "start_tour"):
                    continue
                payload = action.get("payload", {})
                uids = payload.get("uids", []) if isinstance(payload, dict) else []
                if isinstance(uids, list) and all(isinstance(u, str) and self._is_valid_uid(u) for u in uids):
                    valid_actions.append(action)
            respuesta["ui_actions"] = valid_actions

        suggestions = respuesta.get("suggestions", [])
        if isinstance(suggestions, list):
            valid_suggestions = []
            for s in suggestions:
                if not isinstance(s, dict):
                    continue
                uid = s.get("uid")
                if isinstance(uid, str) and self._is_valid_uid(uid):
                    valid_suggestions.append(s)
                elif not uid:
                    valid_suggestions.append(s)
            respuesta["suggestions"] = valid_suggestions

        # V8: sin URLs en el texto salvo las de Source
        for block in blocks:
            if not isinstance(block, dict):
                continue
            text = block.get("text", "")
            # Eliminar URLs que no sean de Source
            text = re.sub(r"https?://[^\s]+", "", text)
            block["text"] = text

        # V9: idioma coincide (basico: no verificar, solo recortar longitud)
        for block in blocks:
            if not isinstance(block, dict):
                continue
            text = block.get("text", "")
            if len(text) > 2000:
                block["text"] = text[:2000]

        # V10: si el contexto no cubre, declarar
        # (se agrega en el prompt, no se corrige aqui)

        respuesta["blocks"] = blocks
        return respuesta


def verificar(respuesta: Any, contexto_recuperado: Any, release: Any) -> Any:
    """Funcion de conveniencia."""
    chunks = contexto_recuperado if isinstance(contexto_recuperado, list) else []
    verifier = ResponseVerifier(release, chunks)
    if isinstance(respuesta, dict):
        return verifier.verificar(respuesta)
    return respuesta
