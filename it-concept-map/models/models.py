"""Data models and contracts of the IT Career Concept Map project.

Implementation layer 1: contracts shared by the whole pipeline.
Each dataclass carries ``schema_version`` to version the persisted artifacts
(sources.json, raw_research.json, synthesis.json, validation.json,
estado.json).

Reference: "explicacion del proyecto por capas v1.md" (Layers 1, 6, 7, 8, 5, 3).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Literal

SCHEMA_VERSION = "1.0.0"


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class Volatility(str, Enum):
    """Volatility of the concept: determines the freshness window of the research."""

    STABLE = "stable"
    SEMI_STABLE = "semi_stable"
    DYNAMIC = "dynamic"


class ConceptStatus(str, Enum):
    """Life cycle states of a concept in the pipeline."""

    PENDING = "pending"
    RESEARCHING = "researching"
    RESEARCHED = "researched"
    SYNTHESIZED = "synthesized"
    VALIDATED = "validated"
    WRITTEN = "written"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_REVIEW = "needs_review"


# Aliases for compatibility with the different names used by callers/tests.
StateStatus = ConceptStatus
PipelineStatus = ConceptStatus
ConceptStateStatus = ConceptStatus
Status = ConceptStatus


class Severity(str, Enum):
    """Severity of a validation check."""

    ERROR = "error"
    WARN = "warn"


class PromptContext(str, Enum):
    """Prompt context for the synthesis."""

    FRONTEND = "frontend"
    BACKEND = "backend"
    DATA = "data"
    INFRA = "infra"
    GENERAL = "general"


# ---------------------------------------------------------------------------
# ConceptMeta (Capa 1)
# ---------------------------------------------------------------------------


@dataclass
class ConceptMeta:
    """Record of a vault concept. The only representation shared by the pipeline."""

    # --- Identity and location ---
    id: str
    title: str
    area: str
    note_path: Path

    # --- Aliases / metadatos crudos ---
    slug: str = ""
    number: int | None = None
    aliases: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    # --- Content written by the author (source of truth of the vault) ---
    key_ideas: list[str] = field(default_factory=list)
    connections: list[str] = field(default_factory=list)

    # --- Frontmatter crudo ---
    frontmatter: dict[str, Any] | None = None

    # --- Classification and research strategy ---
    volatility: Volatility = Volatility.SEMI_STABLE
    professional_roles: list[str] = field(default_factory=list)
    preferred_domains: list[str] = field(default_factory=list)
    seed_urls: list[str] = field(default_factory=list)

    # --- Read traceability (integrity) ---
    has_ai_block: bool = False
    content_hash_outside: str | None = None
    # --- Layer A: design fields ---
    concept_id: str | None = None
    path: str | None = None
    content_hash_outside_ai: str | None = None
    content_hash_inside: str | None = None
    outside_hash_at_read: str | None = None
    mtime_at_read: float | None = None
    newline: str | None = None
    has_frontmatter: bool = False
    has_bom: bool = False
    concept_dir: Path | None = None

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Investigacion (Capa 6)
# ---------------------------------------------------------------------------


@dataclass
class Source:
    """Research source (URL, pasted text or file)."""

    source_id: str
    url: str | None = None
    title: str = ""
    snippet: str | None = None
    kind: Literal["url", "text", "file"] = "url"
    preferred: bool = False
    seed: bool = False
    # --- Layer A: design fields (section 2) ---
    domain: str = ""
    level: int | None = None
    is_preferred_domain: bool = False
    is_seed: bool = False
    covers: list[str] = field(default_factory=list)
    retrieved_at: str | None = None
    published_or_updated: str | None = None
    content_hash: str | None = None
    kept: bool = True
    evaluation: dict[str, Any] = field(default_factory=dict)

    schema_version: str = SCHEMA_VERSION


@dataclass
class ResearchQuestion:
    """Research question grouped by dimension (a/b/c)."""

    qid: str
    group: Literal["a", "b", "c"]
    text: str

    schema_version: str = SCHEMA_VERSION


@dataclass
class ResearchPlan:
    """Research plan of a concept."""

    questions: list[ResearchQuestion] = field(default_factory=list)
    concept_id: str | None = None
    # --- Layer A: design fields ---
    questions_by_dim: dict[str, list[str]] = field(default_factory=dict)
    relation_questions: list[dict[str, str]] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    source_requirements: dict[str, Any] = field(default_factory=dict)

    schema_version: str = SCHEMA_VERSION


@dataclass
class Claim:
    """Claim traceable to sources."""

    text: str
    source_ids: list[str] = field(default_factory=list)
    unverified: bool = False
    # --- Layer A: design fields ---
    claim_id: str = ""
    status: str = ""

    schema_version: str = SCHEMA_VERSION


@dataclass
class ResearchAnswer:
    """Raw research answer (with traceable claims)."""

    qid: str
    group: str
    answer_md: str = ""
    claims: list[Claim] = field(default_factory=list)

    schema_version: str = SCHEMA_VERSION


@dataclass
class RawResearch:
    """Raw result persisted as raw_research.json."""

    concept_id: str
    researched_at: str
    volatility: str
    freshness_window_days: int
    plan: ResearchPlan
    answers: list[ResearchAnswer] = field(default_factory=list)
    coverage: float = 0.0
    low_coverage: bool = False
    low_sources: bool = False
    gap_pass_done: bool = False
    gaps_detected: int = 0
    gaps_resolved: int = 0
    notebook_id: str | None = None
    source_ids: list[str] = field(default_factory=list)
    duration_ms: int = 0
    backend_provider: str = "fake"

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Sintesis (Capa 7)
# ---------------------------------------------------------------------------


@dataclass
class CrossLink:
    """Cross-link to a neighboring concept."""

    target_concept_id: str | None
    target_title: str
    wikilink: str
    reason: str = ""
    exists: bool = False
    direction: Literal["out", "in", "both"] = "both"

    schema_version: str = SCHEMA_VERSION


@dataclass
class ClaimRef:
    """Traceability reference claim -> source_id."""

    claim_text: str
    source_ids: list[str] = field(default_factory=list)
    section: str = ""
    unverified: bool = False

    schema_version: str = SCHEMA_VERSION


@dataclass
class Synthesis:
    """Result of the synthesis (study guide) persisted as synthesis.json."""

    concept_id: str
    title: str
    markdown: str
    sections: dict[str, str] = field(default_factory=dict)
    stable_foundation: str = ""
    modern_practice: str = ""
    cross_links: list[CrossLink] = field(default_factory=list)
    claims_index: list[ClaimRef] = field(default_factory=list)
    unverified_items: list[str] = field(default_factory=list)
    prompt_template_hash: str = ""
    prompt_version: str = ""
    prompt_context: str = "general"
    generated_at: str = ""
    coverage: float = 0.0
    low_coverage: bool = False
    # --- Layer A: design fields ---
    claims: list[Claim] = field(default_factory=list)
    unverified_items: list[str] = field(default_factory=list)

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Validacion (Capa 8)
# ---------------------------------------------------------------------------


@dataclass
class CheckResult:
    """Result of an individual validation check."""

    check_id: str
    name: str
    layer: Literal["deterministic", "semantic"]
    severity: Severity
    passed: bool
    message: str = ""
    evidence: dict[str, Any] | None = None
    duration_ms: int = 0

    schema_version: str = SCHEMA_VERSION


# Historical alias, used by the spec.
Check = CheckResult


@dataclass
class ValidationReport:
    """Result of validating a synthesis."""

    concept_id: str
    synthesis_path: str = ""
    checked_at: str = ""
    prompt_template_hash: str = ""
    checks: list[CheckResult] = field(default_factory=list)
    errors: list[CheckResult] = field(default_factory=list)
    warnings: list[CheckResult] = field(default_factory=list)
    is_valid: bool = False
    blocked_reason: str | None = None
    score: float = 0.0
    # --- Layer A: design fields ---
    blocking_failures: list[str] = field(default_factory=list)
    verdict: str = "approved"

    schema_version: str = SCHEMA_VERSION


# Alias for compatibility with the spec (ValidationResult).
ValidationResult = ValidationReport


# ---------------------------------------------------------------------------
# Escritura (Capa 5)
# ---------------------------------------------------------------------------


@dataclass
class WriteResult:
    """Result of the safe write into the vault."""

    path: Path
    backup_path: Path | None = None
    outside_hash: str | None = None
    inside_hash: str | None = None
    written_at: str | None = None
    success: bool = True
    # --- Layer A: design fields ---
    concept_id: str | None = None
    ai_block_hash: str | None = None
    outside_block_hash_before: str | None = None
    outside_block_hash_after: str | None = None
    verified: bool = False

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# State (Layer 3)
# ---------------------------------------------------------------------------


@dataclass
class ConceptState:
    """Persisted state of a concept (estado.json)."""

    concept_id: str
    status: ConceptStatus = ConceptStatus.PENDING
    checkpoint: str | None = None
    phase_data: dict[str, Any] = field(default_factory=dict)
    retries: int = 0
    last_error: str | None = None
    blocked_reason: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    # --- Layer A: design fields ---
    last_good_state: str | None = None
    failure: dict[str, Any] = field(default_factory=dict)

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def to_dict(obj: Any) -> dict[str, Any]:
    """Serializes a dataclass to a dict (converting Path/Enum)."""

    def _convert(value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, list):
            return [_convert(v) for v in value]
        if isinstance(value, dict):
            return {k: _convert(v) for k, v in value.items()}
        return value

    raw = asdict(obj)
    return {k: _convert(v) for k, v in raw.items()}


# ---------------------------------------------------------------------------
# Exceptions of the layer (Layer 1)
# ---------------------------------------------------------------------------


class ConceptModelError(Exception):
    """Base error of the concept model."""


class MissingRequiredFieldError(ConceptModelError):
    """A required field that cannot be derived is missing (title/area)."""


class InvalidFrontmatterError(ConceptModelError):
    """Frontmatter YAML invalido."""


class UnknownAreaError(ConceptModelError):
    """Unrecognized area (only if the config requires it)."""


class InvalidVolatilityError(ConceptModelError):
    """Volatility outside the enum."""
