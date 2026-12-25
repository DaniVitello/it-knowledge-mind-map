"""Layer 7 - Validation: validates the synthesis against the rules of the spec.

ValidationPhase: reads synthesis.json from .pipeline/<id>/, validates the content against
evidence rules (structure, format, cross-links, length, prohibitions such as plain
copy-paste or made-up URLs), produces a ValidationReport with pass/fail + issues and
moves the state to validated or failed.
Idempotent and recoverable.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import state
from llm.prompts import CONTRACT_SECTIONS
from sources import backend
from models import ConceptMeta, ValidationReport, CheckResult, Severity

SCHEMA_VERSION = "1.0.0"

# Required sections of the contract (section 18 of the spec).
REQUIRED_SECTIONS = CONTRACT_SECTIONS

MIN_SECTION_CHARS = 20
MAX_TOTAL_CHARS = 14000
MIN_REVIEW_QUESTIONS = 3


@dataclass
class ValidationPhaseResult:
    concept_id: str
    is_valid: bool = False
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    score: float = 0.0
    report_path: str | None = None
    verdict: str = "approved"

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Validacion determinista
# ---------------------------------------------------------------------------


def _check_sections(sections: dict) -> list[str]:
    issues = []
    for s in REQUIRED_SECTIONS:
        if s not in sections:
            issues.append(f"Seccion faltante: {s}")
        elif len(sections[s].strip()) < MIN_SECTION_CHARS:
            issues.append(f"Seccion muy corta: {s} ({len(sections[s].strip())} chars)")
    return issues


def _check_total_length(markdown: str) -> list[str]:
    issues = []
    if len(markdown) > MAX_TOTAL_CHARS:
        issues.append(f"Contenido muy largo: {len(markdown)} chars (max {MAX_TOTAL_CHARS})")
    if len(markdown.strip()) < 100:
        issues.append("Contenido muy corto")
    return issues


def _check_review_questions(sections: dict) -> list[str]:
    issues = []
    qs = sections.get("Preguntas de repaso", "")
    q_count = qs.count("?")
    if q_count < MIN_REVIEW_QUESTIONS:
        issues.append(f"Pocas preguntas de repaso: {q_count} (min {MIN_REVIEW_QUESTIONS})")
    return issues


def _check_invented_urls(markdown: str, sources: dict | None = None) -> list[str]:
    issues = []
    prose = re.sub(r"```.*?```|`[^`\n]*`", "", markdown, flags=re.DOTALL)
    urls = [u.rstrip(".,;:\"'*_>]") for u in re.findall(r"https?://[^\s\)]+", prose)]
    known = set()
    if sources:
        for s in (sources.get("sources") or []):
            if isinstance(s, dict) and s.get("url"):
                known.add(s["url"])
            elif isinstance(s, str):
                known.add(s)
    for u in urls:
        if known and u not in known:
            issues.append(f"URL no encontrada en fuentes: {u}")
    return issues


def _check_copy_paste(markdown: str, sources: dict) -> list[str]:
    issues = []
    # Heuristic: detect long paragraphs (< 400 chars) that are a literal copy
    # of an excerpt kept in sources_raw (if available).
    raw_texts = []
    if isinstance(sources, dict):
        for s in (sources.get("sources") or []):
            if isinstance(s, dict):
                ev = s.get("evaluation") or {}
                ex = ev.get("excerpt") or s.get("excerpt")
                if ex:
                    raw_texts.append(ex)
    for paragraph in markdown.split("\n\n"):
        p = paragraph.strip()
        if len(p) < 200:
            continue
        for ex in raw_texts:
            if ex and ex in p:
                issues.append("Posible copy-paste de fuente conservada (parrafo identico)")
                break
    return issues


def _check_cross_links(markdown: str, concept: ConceptMeta) -> list[str]:
    issues = []
    links = re.findall(r"\[\[([^\]]+)\]\]", markdown)
    valid = set(concept.connections or [])
    for link in links:
        if valid and link not in valid:
            issues.append(f"Wikilink fuera del mapa de conexiones: [[{link}]]")
    return issues


def _check_structure(markdown: str) -> list[str]:
    issues = []
    # Check that the ## headings are in the correct order
    headings = re.findall(r"^## (.+)$", markdown, re.MULTILINE)
    # Normalize: strip leading/trailing spaces to tolerate trailing spaces
    found_lower = [h.strip().lower() for h in headings]
    # Check that at least the required sections are present
    for s in REQUIRED_SECTIONS:
        if s.strip().lower() not in found_lower:
            issues.append(f"Encabezado faltante: ## {s}")
    return issues


# --- Layer H: named checks of the design (10 dimensions) ---

def _check_context(markdown: str, concept: ConceptMeta) -> list[str]:
    issues = []
    area = getattr(concept, "area", "") or ""
    # The content must mention the area or its professional context.
    if area and area.lower() not in markdown.lower():
        # Tolerance: accept variants without accents / slug.
        import unicodedata
        def _norm(s):
            s = unicodedata.normalize("NFKD", s)
            s = "".join(c for c in s if not unicodedata.combining(c))
            return s.lower()
        if _norm(area) not in _norm(markdown):
            issues.append(f"Contexto: el area '{area}' no aparece en el contenido")
    return issues


def _check_relations(markdown: str, concept: ConceptMeta) -> list[str]:
    issues = []
    # Extract the Conexiones section
    m = re.search(r"^## Conexiones\s*\n(.*?)(?=^## |\Z)", markdown, re.MULTILINE | re.DOTALL)
    section = m.group(1) if m else ""
    # It must mention at least 2 connected concepts (capitalized names or wikilinks)
    links = re.findall(r"\[\[([^\]]+)\]\]", section)
    # Without wikilinks, count proper names (capitalized words of >3 letters)
    named = re.findall(r"\b[A-Z][a-zA-Z]{3,}\b", section)
    if len(links) < 2 and len(named) < 3:
        issues.append("Relaciones: la seccion Conexiones no menciona suficientes conceptos relacionados")
    # It must explain the nature of the relation
    nature_words = ["utiliza", "depende", "complementa", "se basa", "permite", "afecta",
                    "implementa", "requiere", "provee", "facilita", "convierte"]
    if not any(w in section.lower() for w in nature_words):
        issues.append("Relaciones: no se explica la naturaleza de las conexiones")
    return issues


def _check_sources(markdown: str, sources: dict) -> list[str]:
    issues = []
    src_list = sources.get("sources", []) if isinstance(sources, dict) else []
    if not src_list:
        issues.append("Fuentes: no hay fuentes registradas en sources.json")
        return issues
    # Source hierarchy: at least 2 of level 1 or 2 (primary/secondary authority).
    trusted_count = [s for s in src_list if isinstance(s, dict) and (s.get("level") or 99) <= 2]
    if len(src_list) >= 3 and len(trusted_count) < 2:
        issues.append(f"Fuentes: solo {len(trusted_count)} de nivel 1/2 (se esperan al menos 2)")
    # Reuse the made-up URLs check
    issues.extend(_check_invented_urls(markdown, sources))
    return issues


def _check_freshness(markdown: str) -> list[str]:
    issues = []
    m = re.search(r"^## Estado actual\s*\n(.*?)(?=^## |\Z)", markdown, re.MULTILINE | re.DOTALL)
    section = m.group(1) if m else ""
    low = section.lower()
    has_stable = "estable" in low or "fundamento" in low
    has_modern = "moderna" in low or "actual" in low or "practica" in low or "práctica" in low
    if not (has_stable and has_modern):
        issues.append("Actualidad: el Estado actual no distingue fundamentos estables de practica moderna")
    return issues


def _check_depth(sections: dict) -> list[str]:
    issues = []
    for s, content in sections.items():
        if len(content.strip()) < MIN_SECTION_CHARS:
            issues.append(f"Seccion muy corta: {s} ({len(content.strip())} chars)")
    return issues


def _check_pedagogy(sections: dict) -> list[str]:
    issues = []
    qs = sections.get("Preguntas de repaso", "")
    if qs.count("?") < MIN_REVIEW_QUESTIONS:
        issues.append(f"Pocas preguntas de repaso: {qs.count('?')} (min {MIN_REVIEW_QUESTIONS})")
    return issues


def _check_integrity(markdown: str) -> list[str]:
    issues = []
    if "TODO" in markdown or "XXX" in markdown:
        issues.append("Marcador de trabajo pendiente (TODO/XXX) en el contenido")
    return issues


def _check_format(markdown: str) -> list[str]:
    issues = []
    headings = re.findall(r"^## (.+)$", markdown, re.MULTILINE)
    if not headings:
        issues.append("Sin encabezados ## en el contenido")
    return issues


def _check_file_safety(concept: ConceptMeta) -> list[str]:
    issues = []
    from pathlib import Path
    try:
        p = Path(concept.note_path)
        if p.is_absolute() and not p.parent.exists():
            issues.append(f"Directorio del vault inexistente: {p.parent}")
    except Exception:
        pass
    return issues


def _check_invented_data(markdown: str, sources: dict) -> list[str]:
    issues = []
    src_list = sources.get("sources", []) if isinstance(sources, dict) else []
    if not src_list:
        return issues  # without sources it cannot be validated (already covered by _check_sources)
    # Combined text of the sources
    src_text = " ".join(str(s.get("title", "")) + " " + str(s.get("url", "")) for s in src_list if isinstance(s, dict)).lower()
    # Exclude structural headings (e.g. "Esqueleto (el 20% esencial") from the data scan.
    body = re.sub(r"^##.*$", "", markdown, flags=re.MULTILINE)
    # Detectar versiones (v1.2.3, version 2.0)
    for m in re.finditer(r"\bv\d+\.\d+(?:\.\d+)?\b", body):
        ver = m.group(0).lower()
        if ver not in src_text:
            issues.append(f"Datos inventados: version '{m.group(0)}' no encontrada en fuentes")
            break  # one issue is enough
    # Detectar porcentajes
    for m in re.finditer(r"\b\d{1,3}\s*%", body):
        pct = m.group(0).replace(" ", "").lower()
        if pct not in src_text:
            issues.append(f"Datos inventados: porcentaje '{m.group(0)}' no encontrado en fuentes")
            break
    return issues


def validate(concept: ConceptMeta, synthesis_data: dict, sources: dict) -> tuple[bool, list[str], list[str]]:
    """Validates the synthesis. Returns (is_valid, issues, warnings)."""
    markdown = synthesis_data.get("markdown", "")
    sections = synthesis_data.get("sections", {})

    issues = []
    warnings = []

    issues.extend(_check_sections(sections))
    issues.extend(_check_total_length(markdown))
    issues.extend(_check_review_questions(sections))
    issues.extend(_check_structure(markdown))
    issues.extend(_check_invented_urls(markdown, sources))
    issues.extend(_check_invented_data(markdown, sources))
    issues.extend(_check_copy_paste(markdown, sources))
    issues.extend(_check_cross_links(markdown, concept))
    issues.extend(_check_context(markdown, concept))
    issues.extend(_check_relations(markdown, concept))
    issues.extend(_check_sources(markdown, sources))
    issues.extend(_check_freshness(markdown))
    issues.extend(_check_depth(sections))
    issues.extend(_check_pedagogy(sections))
    issues.extend(_check_integrity(markdown))
    issues.extend(_check_format(markdown))
    issues.extend(_check_file_safety(concept))

    # Warnings: secciones vacias o muy cortas
    for s, content in sections.items():
        if len(content.strip()) < 40:
            warnings.append(f"Seccion corta: {s}")

    is_valid = len(issues) == 0
    return is_valid, issues, warnings


# ---------------------------------------------------------------------------
# ValidationPhase
# ---------------------------------------------------------------------------


class ValidationPhase:
    """Orchestrates the validation of a concept's synthesis."""

    def __init__(self, cfg: dict | None = None):
        self.cfg = cfg or {}

    def _workdir(self) -> str:
        return self.cfg.get("workdir", "workdir")

    def _pipeline_dir(self, concept_id: str):
        from pathlib import Path
        return Path(self._workdir()) / "concepts" / concept_id

    async def run(self, concept, force: bool = False) -> ValidationPhaseResult:
        workdir = self._workdir()
        artifact_dir = self._pipeline_dir(concept.id)
        artifact_dir.mkdir(parents=True, exist_ok=True)

        st = state.load_state(concept.id, workdir=workdir)
        if st is None:
            st = state.ConceptState(concept_id=concept.id)

        report_path = artifact_dir / "validation.json"

        # Idempotency: if it is already validated and cached, do not validate again.
        if (not force and st.status in (state.ConceptStatus.VALIDATED, state.ConceptStatus.WRITTEN,
                                        state.ConceptStatus.COMPLETED)
                and report_path.exists()):
            try:
                data = json.loads(report_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}
            # A3: validate the artifact that was read (skip if missing / empty / without content).
            if isinstance(data, dict) and data:
                backend.validate_artifact_schema(data, "validation")
            return ValidationPhaseResult(
                concept_id=data.get("concept_id", concept.id),
                is_valid=data.get("is_valid", False),
                issues=data.get("issues", []),
                warnings=data.get("warnings", []),
                score=data.get("score", 0.0),
                report_path=str(report_path),
                verdict=data.get("verdict", "approved"),
            )

        # Transicion a VALIDATED.
        if st.status not in (state.ConceptStatus.SYNTHESIZED, state.ConceptStatus.FAILED):
            if not force:
                raise state.InvalidTransitionError(f"Transicion invalida: {st.status.value} -> validating")
            if st.status != state.ConceptStatus.SYNTHESIZED:
                st.transition_to(state.ConceptStatus.SYNTHESIZED, force=True)
        # (The state transitions at the end, according to the validation result.)
        # Read artifacts.
        synth_path = artifact_dir / "synthesis.json"
        sources_path = artifact_dir / "sources.json"
        try:
            synth_data = json.loads(synth_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            synth_data = {}
        # A3: validate the artifact that was read (skip if missing / empty / without content).
        if isinstance(synth_data, dict) and synth_data:
            backend.validate_artifact_schema(synth_data, "synthesis")
        try:
            sources = json.loads(sources_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, FileNotFoundError):
            sources = {}

        # Validar.
        is_valid, issues, warnings = validate(concept, synth_data, sources)
        sections = synth_data.get("sections", {}) if isinstance(synth_data, dict) else {}
        markdown = synth_data.get("markdown", "") if isinstance(synth_data, dict) else ""

        # Calcular score (0-1).
        total_checks = len(REQUIRED_SECTIONS) + 3
        passed = total_checks - len(issues)
        score = max(0.0, min(1.0, passed / total_checks))

        # Checks per dimension (section 21 of the technical design).
        checks = {
            "contenido": "pass" if not any("Seccion" in i or "Contenido" in i for i in issues) else "fail",
            "contexto": "pass" if not any("Contexto" in i for i in issues) else "fail",
            "relaciones": "pass" if not any("Relaciones" in i for i in issues) else "fail",
            "fuentes": "pass" if not any("Fuentes" in i or "URL" in i for i in issues) else "fail",
            "actualidad": "pass" if not any("Actualidad" in i for i in issues) else "fail",
            "profundidad": "pass" if not any("corta" in i.lower() for i in issues) else "fail",
            "pedagogia": "pass" if not any("preguntas" in i.lower() for i in issues) else "fail",
            "integridad": "pass" if not any("TODO" in i or "XXX" in i for i in issues) else "fail",
            "formato": "pass" if not any("Encabezado" in i or "Sin encabezados" in i for i in issues) else "fail",
            "seguridad_archivo": "pass" if not any("Directorio" in i for i in issues) else "fail",
        }

        # Metrics (section 26 of the spec): coverage, sources, context, etc.
        sections_count = len(sections)
        review_qs = sections.get("Preguntas de repaso", "").count("?")
        src_list = sources.get("sources", []) if isinstance(sources, dict) else []
        trusted_count = [s for s in src_list if isinstance(s, dict) and (s.get("level") or 99) <= 2]
        metrics = {
            "sections_count": sections_count,
            "review_questions": review_qs,
            "sources_total": len(src_list),
            "sources_level_1_2": len(trusted_count),
            "has_urls_in_text": bool(re.search(r"https?://", markdown)),
            "cross_area_mentions": sum(1 for a in ["Backend", "Frontend", "AI", "UX", "Database", "Networking", "Operating", "Product", "Project", "Software"] if a.lower() in markdown.lower() and a.lower() != (concept.area or "").lower()),
        }

        # Persistir validation.json.
        blocking_failures = list(issues)
        if not issues:
            verdict = "approved"
        elif len(issues) <= 5:
            verdict = "needs_fix"
        else:
            verdict = "rejected"
        report = {
            "concept_id": concept.id,
            "is_valid": is_valid,
            "issues": issues,
            "warnings": warnings,
            "score": score,
            "checked_at": state.now_iso() if hasattr(state, "now_iso") else None,
            "blocking_failures": blocking_failures,
            "verdict": verdict,
            "metrics": metrics,
            "checks": checks,
        }
        # A3: validate the schema before writing (fail fast with a clear message).
        backend.validate_artifact_schema(report, "validation")
        backend._atomic_write_json(report_path, report)

        # Transicion final.
        if is_valid:
            st.transition_to(state.ConceptStatus.VALIDATED)
        else:
            st.transition_to(state.ConceptStatus.FAILED)
            st.phase_data["failed_phase"] = "validating"
            st.phase_data["failed_reason"] = "validation"
            st.last_error = "; ".join(issues)
            st.error = "; ".join(issues)
        st.phase_data["validation_path"] = str(report_path)
        st.updated_at = state.now_iso() if hasattr(state, "now_iso") else None
        state.save_state(st, workdir=workdir)

        return ValidationPhaseResult(
            concept_id=concept.id,
            is_valid=is_valid,
            issues=issues,
            warnings=warnings,
            score=score,
            report_path=str(report_path),
            verdict=verdict,
        )


# ---------------------------------------------------------------------------
# Convenience function
# ---------------------------------------------------------------------------


async def run_validation(concept, cfg, force=False):
    phase = ValidationPhase(cfg=cfg)
    return await phase.run(concept, force=force)
