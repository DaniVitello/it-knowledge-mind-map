"""Layer 6 - Synthesis: generates the study guide from the research.

SynthesisPhase: reads raw_research.json + sources.json from concepts/<id>/, builds the
synthesis prompt following the evidence rules of the spec, calls the LLM to generate
the content of the .md, persists synthesis.json and moves the state to synthesized.
Idempotent and recoverable.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Awaitable

import state
from sources import backend
import areas as areas_mod
from models import ConceptMeta, Synthesis

SCHEMA_VERSION = "1.0.0"
PROMPT_VERSION = "1.1.0"

from llm.prompts import CONTRACT_SECTIONS, build_prompt


@dataclass
class SynthesisPhaseResult:
    concept_id: str
    markdown: str = ""
    sections: dict = field(default_factory=dict)
    prompt: str = ""
    duration_ms: int = 0
    synthesis_path: str | None = None

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# SynthesisPhase
# ---------------------------------------------------------------------------


class SynthesisPhase:
    """Orchestrates the synthesis of a concept using an LLM."""

    def __init__(self, llm: Callable[[str], Awaitable[str]] | Callable[[str], str] | None = None, cfg: dict | None = None):
        self.llm = llm
        self.cfg = cfg or {}

    def _workdir(self) -> str:
        return self.cfg.get("workdir", "workdir")

    def _pipeline_dir(self, concept_id: str):
        from pathlib import Path
        return Path(self._workdir()) / "concepts" / concept_id

    async def _call_llm(self, prompt: str) -> str:
        if self.llm is None:
            raise RuntimeError("No se proporciono LLM para la sintesis")
        import asyncio
        if asyncio.iscoroutinefunction(self.llm):
            return await self.llm(prompt)
        # sync callable
        return self.llm(prompt)

    async def run(self, concept, force: bool = False, feedback: list[str] | None = None) -> SynthesisPhaseResult:
        workdir = self._workdir()
        artifact_dir = self._pipeline_dir(concept.id)
        artifact_dir.mkdir(parents=True, exist_ok=True)

        st = state.load_state(concept.id, workdir=workdir)
        if st is None:
            st = state.ConceptState(concept_id=concept.id)

        synthesis_path = artifact_dir / "synthesis.json"

        # Idempotency: if it is already synthesized and cached, do not synthesize again.
        if (not force and st.status in (state.ConceptStatus.SYNTHESIZED, state.ConceptStatus.VALIDATED,
                                        state.ConceptStatus.WRITTEN, state.ConceptStatus.COMPLETED)
                and synthesis_path.exists()):
            try:
                data = json.loads(synthesis_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}
            # A3: validate the artifact that was read (skip if missing / empty / without content).
            if isinstance(data, dict) and data:
                backend.validate_artifact_schema(data, "synthesis")
            return SynthesisPhaseResult(
                concept_id=data.get("concept_id", concept.id),
                markdown=data.get("markdown", ""),
                sections=data.get("sections", {}),
                prompt=data.get("prompt", ""),
                synthesis_path=str(synthesis_path),
            )

        # Transicion a SYNTHESIZED.
        if st.status not in (state.ConceptStatus.RESEARCHED, state.ConceptStatus.FAILED):
            if not force:
                raise state.InvalidTransitionError(f"Transicion invalida: {st.status.value} -> synthesized")
            if st.status != state.ConceptStatus.RESEARCHED:
                st.transition_to(state.ConceptStatus.RESEARCHED, force=True)

        # Read the research artifacts.
        raw_path = artifact_dir / "raw_research.json"
        sources_path = artifact_dir / "sources.json"
        try:
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            raw = {}
        try:
            sources = json.loads(sources_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            sources = {}

        # Fail fast: do not synthesize without previous research.
        if not (isinstance(raw, dict) and raw.get("answers")):
            raise RuntimeError(
                "No hay investigación previa (raw_research.json vacío o inexistente). "
                "Ejecutar la fase de research primero."
            )
        if not (isinstance(sources, dict) and sources.get("sources")):
            raise RuntimeError(
                "No hay fuentes registradas (sources.json vacío o inexistente). "
                "Ejecutar la fase de research primero."
            )

        # Build the prompt with the context of the area (Layer D).
        area_ctx = areas_mod.resolve_for_concept(
            concept.id, concept.area, config=self.cfg, frontmatter=concept.frontmatter
        )
        prompt = build_prompt(concept, raw, sources, area_context=area_ctx, feedback=feedback)

        # Call the LLM.
        import time
        t0 = time.monotonic()
        try:
            markdown = await self._call_llm(prompt)
            # Post-processing: remove uncertainty markers from the visible text.
            import re as _re
            markdown = _re.sub(r'\s*\(sin verificar\)', '', markdown)
            markdown = _re.sub(r'\s*\?\?', '', markdown)
        except Exception as e:
            st.transition_to(state.ConceptStatus.FAILED)
            st.phase_data["failed_phase"] = "synthesizing"
            st.phase_data["failed_reason"] = "error"
            st.last_error = str(e)
            st.error = str(e)
            st.updated_at = state.now_iso() if hasattr(state, "now_iso") else None
            state.save_state(st, workdir=workdir)
            raise
        duration_ms = int((time.monotonic() - t0) * 1000)

        # Parsear secciones (## Nombre).
        sections = {}
        current = None
        for line in markdown.splitlines():
            if line.startswith("## "):
                current = line[3:].strip()
                sections[current] = ""
            elif current is not None:
                sections[current] += line + "\n"
        sections = {k: v.strip() for k, v in sections.items()}

        # Backup if forced and synthesis.json already existed.
        if force and synthesis_path.exists():
            backups = Path(workdir) / "backups" / concept.id
            backups.mkdir(parents=True, exist_ok=True)
            ts = (state.now_iso() if hasattr(state, "now_iso") else "backup").replace(":", "-")
            import shutil
            shutil.copy2(synthesis_path, backups / f"synthesis.json.{ts}.bak")

        # Persistir synthesis.json.
        import datetime
        synth_data = {
            "concept_id": concept.id,
            "title": concept.title,
            "markdown": markdown,
            "sections": sections,
            "prompt": prompt,
            "prompt_version": PROMPT_VERSION,
            "unverified_items": [],
            "generated_at": state.now_iso() if hasattr(state, "now_iso") else datetime.datetime.now().isoformat(),
            "duration_ms": duration_ms,
        }
        # A3: validate the schema before writing (fail fast with a clear message).
        backend.validate_artifact_schema(synth_data, "synthesis")
        backend._atomic_write_json(synthesis_path, synth_data)

        # Only once the artifact is on disk: an earlier interruption does not leave a false state.
        st.transition_to(state.ConceptStatus.SYNTHESIZED)
        st.phase_data["synthesis_path"] = str(synthesis_path)
        st.updated_at = state.now_iso() if hasattr(state, "now_iso") else None
        state.save_state(st, workdir=workdir)

        return SynthesisPhaseResult(
            concept_id=concept.id,
            markdown=markdown,
            sections=sections,
            prompt=prompt,
            duration_ms=duration_ms,
            synthesis_path=str(synthesis_path),
        )


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------


async def run_synthesis(concept, cfg, llm=None, force=False):
    phase = SynthesisPhase(llm=llm, cfg=cfg)
    return await phase.run(concept, force=force)
