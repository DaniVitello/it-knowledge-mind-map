# -*- coding: utf-8 -*-
"""Deterministic verification of answers (L3, layer 17)."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Set

from ikm.contracts.errors import AbortStage


class VerificationError(AbortStage):
    pass


class ResponseVerifier:
    """Verifies a chatbot answer against V1-V10."""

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
        """Loads a JSON file from the release; None if the file is missing."""
        if not hasattr(self.release, "load_json"):
            return None
        try:
            return self.release.load_json(relative_path)
        except Exception:
            return None

    @staticmethod
    def _uids_from(data: Any, list_keys: tuple, *uid_keys: str) -> Set[str]:
        """Extracts uids from the known lists inside `data` (dict or list)."""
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
        """Loads the valid uids from the release.

        Concepts: nodes of graph.json (and concepts/index.json if it exists).
        Relations: relations.json (list of Relation or dict with "relations").
        Journey: only if the release includes records; without the file the set stays
        empty, which is the honest behavior (not an error).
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
        # Journey record uids (absent in releases without curated records)
        for path in ("journey.json", "journey/records.json",
                     "journey/index.json", "records.json"):
            self.valid_record_uids |= self._uids_from(
                self._load_json(path),
                ("records", "journey_records", "items"), "uid", "record_uid")

    def _is_valid_uid(self, uid: str) -> bool:
        return uid in self.valid_concept_uids or uid in self.valid_relation_uids or uid in self.valid_record_uids

    def verify(self, response: Dict[str, Any]) -> Dict[str, Any]:
        """Applies V1-V10. Returns the corrected answer."""
        # V1: validate against the schema (basic)
        if not isinstance(response, dict):
            return {"blocks": [], "degraded": True}

        blocks = response.get("blocks", [])
        if not isinstance(blocks, list):
            blocks = []
        # The model may return empty blocks or blocks with the wrong types.
        blocks = [b for b in blocks if isinstance(b, dict)
                  and isinstance(b.get("text"), str) and b["text"].strip()]
        response["blocks"] = blocks

        # V2: every cited source is in the retrieved set
        for block in blocks:
            if not isinstance(block, dict):
                continue
            sources = block.get("sources", [])
            block["sources"] = [s for s in sources if isinstance(s, str) and s in self.retrieved_ids] \
                if isinstance(sources, list) else []

        # V3: a documented block has at least one valid source
        kept_blocks = []
        for block in blocks:
            if not isinstance(block, dict):
                kept_blocks.append(block)
                continue
            basis = block.get("basis", "")
            sources = block.get("sources", [])
            if basis == "documented" and not sources:
                # If it mentions project entities, drop it; otherwise downgrade to general
                text = block.get("text", "")
                if re.search(r"\bc_[A-Z0-9]+\b", text):
                    continue
                block["basis"] = "general"
            kept_blocks.append(block)
        blocks = kept_blocks

        # V4: a documented relation_claim references an existing relation
        relation_claims = response.get("relation_claims", [])
        if isinstance(relation_claims, list):
            for rc in relation_claims:
                if not isinstance(rc, dict):
                    continue
                if rc.get("basis") == "documented":
                    # Check that the relation exists
                    ruid = rc.get("relation_uid")
                    if ruid and ruid not in self.valid_relation_uids:
                        rc["basis"] = "inferred"

        # V5: derived/stale is never presented as documented
        # (handled by the backend when loading relations)

        # V6: a journey_claim matches the record's kind
        journey_claims = response.get("journey_claims", [])
        if isinstance(journey_claims, list):
            response["journey_claims"] = [
                jc for jc in journey_claims
                if not isinstance(jc, dict)
                or not jc.get("record_uid")
                or jc.get("record_uid") in self.valid_record_uids
            ]

        # V7: actions and suggestions use a uid from the release and an allowed type
        ui_actions = response.get("ui_actions", [])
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
            response["ui_actions"] = valid_actions

        suggestions = response.get("suggestions", [])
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
            response["suggestions"] = valid_suggestions

        # V8: no URLs in the text except those of a Source
        for block in blocks:
            if not isinstance(block, dict):
                continue
            text = block.get("text", "")
            # Remove URLs that do not belong to a Source
            text = re.sub(r"https?://[^\s]+", "", text)
            block["text"] = text

        # V9: the language matches (basic: not verified, only the length is trimmed)
        for block in blocks:
            if not isinstance(block, dict):
                continue
            text = block.get("text", "")
            if len(text) > 2000:
                block["text"] = text[:2000]

        # V10: if the context does not cover it, say so
        # (added in the prompt, not corrected here)

        response["blocks"] = blocks
        return response


def verify(response: Any, retrieved_context: Any, release: Any) -> Any:
    """Convenience function."""
    chunks = retrieved_context if isinstance(retrieved_context, list) else []
    verifier = ResponseVerifier(release, chunks)
    if isinstance(response, dict):
        return verifier.verify(response)
    return response
