"""Capa 6 - Sintesis: genera el study guide a partir de la investigacion.

SynthesisPhase: lee raw_research.json + sources.json del .pipeline/<id>/,
construye el prompt de sintesis siguiendo las reglas de evidencia de la spec,
llama al LLM para generar el contenido del .md, persiste synthesis.json,
transiciona estado a synthesized. Idempotente y recuperable.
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
PROMPT_VERSION = "1.0.0"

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
# Construccion del prompt
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# SynthesisPhase
# ---------------------------------------------------------------------------


class SynthesisPhase:
    """Orquesta la sintesis de un concepto usando un LLM."""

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

    async def run(self, concept, force: bool = False) -> SynthesisPhaseResult:
        workdir = self._workdir()
        cdir = self._pipeline_dir(concept.id)
        cdir.mkdir(parents=True, exist_ok=True)

        st = state.load_state(concept.id, workdir=workdir)
        if st is None:
            st = state.ConceptState(concept_id=concept.id)

        synthesis_path = cdir / "synthesis.json"

        # Idempotencia: si ya esta synthesized y hay cache, no re-sintetizar.
        if (not force and st.status in (state.ConceptStatus.SYNTHESIZED, state.ConceptStatus.VALIDATED,
                                        state.ConceptStatus.WRITTEN, state.ConceptStatus.COMPLETED)
                and synthesis_path.exists()):
            try:
                data = json.loads(synthesis_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}
            # A3: validar artefacto leido (skip si no existe / vacio / sin contenido).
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
        st.transition_to(state.ConceptStatus.SYNTHESIZED)
        st.updated_at = state.now_iso() if hasattr(state, "now_iso") else None
        state.save_state(st, workdir=workdir)

        # Leer artefactos de investigacion.
        raw_path = cdir / "raw_research.json"
        sources_path = cdir / "sources.json"
        try:
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            raw = {}
        try:
            sources = json.loads(sources_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            sources = {}

        # Fail-fast: no sintetizar sin investigación previa.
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

        # Construir prompt con contexto por area (Capa D).
        area_ctx = areas_mod.resolve_for_concept(
            concept.id, concept.area, config=self.cfg, frontmatter=concept.frontmatter
        )
        prompt = build_prompt(concept, raw, sources, area_context=area_ctx)

        # Llamar al LLM.
        import time
        t0 = time.monotonic()
        try:
            markdown = await self._call_llm(prompt)
            # Post-procesamiento: eliminar marcadores de incertidumbre del texto visible.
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

        # Backup si force y ya existia synthesis.json.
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
        # A3: validar schema antes de escribir (fail-fast con mensaje claro).
        backend.validate_artifact_schema(synth_data, "synthesis")
        backend._atomic_write_json(synthesis_path, synth_data)

        # (Ya transicionado a SYNTHESIZED al inicio de la fase.)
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
# Funcion de conveniencia
# ---------------------------------------------------------------------------


async def run_synthesis(concept, cfg, llm=None, force=False):
    phase = SynthesisPhase(llm=llm, cfg=cfg)
    return await phase.run(concept, force=force)
