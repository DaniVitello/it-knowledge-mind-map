"""Research backend — implementation Layer 4.

Interface + fake + notebooklm. Abstracts the access to NotebookLM behind a single
contract (`ResearchBackend`) so that research (Layer 5), synthesis (Layer 7) and
validation (Layer 8) do not depend on a specific provider.

Components:
- ``ResearchBackend``: Protocol with ``research(concept, context)`` and
  ``cleanup()``. The pipeline only talks to this interface.
- ``ResearchRequest`` / ``ResearchResult`` (+ ``Source`` re-exported from
  models.py): dataclasses of the contract.
- ``FakeBackend``: in-memory, deterministic implementation without network
  (tests, dry-run, CI).
- ``NotebookLMBackend``: async adapter of ``notebooklm-py`` v0.8.4
  (direct API, no subprocess: avoids the CLI's encoding bug on
  Windows; see docs/learnings.md).
- ``run_research_phase``: integration with state.py (transitions
  researching -> researched / failed) and persistence of sources and
  answers in ``workdir/concepts/<concept_id>/`` (sources.json,
  raw_research.json).
- ``create_backend``: factory with precedence parameter > env (BACKEND_PROVIDER)
  > config.yaml.

According to "explicacion del proyecto por capas v1.md" (Layer 4) and its pseudocode:
- The pipeline never imports notebooklm-py directly; only the interface.
- Mandatory timeouts in every network call (no timeout = bug), with
  ``asyncio.wait_for``.
- Idempotent ``delete``: it does not fail if the notebook no longer exists.
- Retries with exponential backoff only for transient errors
  (timeout / network / rate limit). Auth/config errors are not retried.
- Traceability: each answer maps claims to a source_id; a claim without a
  source is marked ``unverified`` (validation penalizes it).
- Best-effort cleanup of orphan notebooks: on a failure after creation it
  tries to delete the notebook, and ``cleanup()`` picks up the pending ones.
- Simple circuit breaker: N consecutive network failures abort quickly.
"""

from __future__ import annotations

import asyncio
import json
import re
import os
import shutil
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from typing import Any, Callable, Mapping, Protocol, Sequence, runtime_checkable

import state
from models import (
    SCHEMA_VERSION,
    Claim,
    ConceptMeta,
    RawResearch,
    ResearchAnswer,
    ResearchPlan,
    ResearchQuestion,
    Source,
    Volatility,
    now_iso,
    to_dict,
)




# ---------------------------------------------------------------------------
# Contract dataclasses
# ---------------------------------------------------------------------------


@dataclass
class ResearchRequest:
    """Context (and inputs) of the research of a concept.

    Built by the research phase (Layer 5): preselected sources, question plan
    (groups a/b/c) and strategy parameters.
    ``ResearchBackend.research(concept)`` without a request infers a minimal one
    from the ``ConceptMeta``.
    """

    concept_id: str
    title: str
    area: str = ""
    volatility: Volatility = Volatility.SEMI_STABLE
    # Question plan: a = stable foundation, b = modern practice,
    # c = relations / use cases.
    questions: list[ResearchQuestion] = field(default_factory=list)
    # Sources to upload to the notebook (url / text / file).
    sources: list[Source] = field(default_factory=list)
    # Domains the area considers authoritative: they sort what is discovered.
    preferred_domains: list[str] = field(default_factory=list)
    key_ideas: list[str] = field(default_factory=list)
    # Additional context from the author (manual_notes / hints), appended to each
    # question as guidance. It never replaces sources.
    manual_notes: str = ""
    # Strategy parameters (spec defaults; the config adjusts them).
    freshness_window_days: int = 30
    min_sources: int = 4
    coverage_threshold: float = 0.7
    # Custom notebook title and post-research cleanup.
    notebook_title: str | None = None
    delete_notebook_after: bool = True

    schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_concept(cls, concept: ConceptMeta) -> "ResearchRequest":
        """Minimal request derived from the ConceptMeta (without a plan or sources)."""
        manual = "\n".join(concept.key_ideas)
        if concept.connections:
            manual += "\nRelacionados: " + ", ".join(concept.connections)
        return cls(
            concept_id=concept.id,
            title=concept.title,
            area=concept.area,
            volatility=concept.volatility,
            preferred_domains=list(concept.preferred_domains or []),
            key_ideas=list(concept.key_ideas or []),
            manual_notes=manual,
        )


@dataclass

class ResearchResult:
    """Raw result of a research executed by a backend.

    ``notebook_id`` stays ``None`` if the notebook was already deleted
    (delete_notebook_after=True), so as not to leave references to resources
    that no longer exist.
    """

    concept_id: str
    notebook_id: str | None
    answers: list[ResearchAnswer] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    # Sources of the request that could not be uploaded (best effort, they do not block).
    failed_sources: list[dict[str, Any]] = field(default_factory=list)
    coverage: float = 0.0
    low_coverage: bool = False
    low_sources: bool = False
    duration_ms: int = 0
    backend_provider: str = "fake"
    researched_at: str = field(default_factory=now_iso)

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Exceptions (hierarchy from the spec)
# ---------------------------------------------------------------------------



class BackendError(Exception):
    """Base error of the backend layer."""



class BackendTimeout(BackendError):
    """An operation exceeded its timeout."""

    def __init__(self, op: str, target: str, detail: str = "") -> None:
        msg = f"timeout en '{op}' (target={target})"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)
        self.op = op
        self.target = target



class BackendAuthError(BackendError):
    """Credenciales invalidas o ausentes (requiere accion humana)."""



class BackendNetworkError(BackendError):
    """Network down, 5xx or another transient transport error."""



class BackendRateLimitError(BackendNetworkError):
    """Quota / 429: rate limit of the service."""



class BackendNotFoundError(BackendError):
    """The requested notebook or source does not exist (state inconsistency)."""



class BackendConfigError(BackendError):
    """Configuracion invalida o proveedor desconocido."""



class BackendCircuitOpenError(BackendNetworkError):
    """Circuit breaker open: N consecutive transient network errors."""

    def __init__(self, failures: int, threshold: int) -> None:
        super().__init__(
            f"circuit breaker abierto tras {failures} fallos de red consecutivos "
            f"(umbral={threshold}); pausar el lote antes de reintentar"
        )
        self.failures = failures
        self.threshold = threshold



class ResearchPersistError(BackendError):
    """IO failure while persisting sources.json / raw_research.json."""


# Transient errors: retried with backoff (idempotent operations or without
# side effects; a created notebook can be cleaned up as best effort).
_TRANSIENT: tuple[type[BaseException], ...] = (
    BackendTimeout,
    BackendNetworkError,
    BackendRateLimitError,
    BackendCircuitOpenError,
)


# ---------------------------------------------------------------------------
# Helpers generales
# ---------------------------------------------------------------------------



def _cfg(config: Any, *keys: str, default: Any = None) -> Any:
    """Reads nested config.yaml keys with fallbacks (same criterion as state.py)."""
    cur = config
    if cur is None:
        return default
    for key in keys:
        if isinstance(cur, Mapping):
            if key in cur:
                cur = cur[key]
            else:
                return default
        elif hasattr(cur, key):
            cur = getattr(cur, key)
        else:
            return default
    return cur if cur is not None else default



def _to_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default



def _to_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "si", "yes", "y")



def _coerce_request(
    concept: ConceptMeta, context: Mapping[str, Any] | ResearchRequest | None
) -> ResearchRequest:
    """Normalizes ``context`` to a ResearchRequest (accepts a raw Mapping)."""
    if isinstance(context, ResearchRequest):
        if not context.title:
            return replace(context, title=concept.title)
        if not context.concept_id:
            return replace(context, concept_id=concept.id)
        return context

    req = ResearchRequest.from_concept(concept)
    if isinstance(context, Mapping):
        req.concept_id = str(context.get("concept_id") or req.concept_id)
        req.title = str(context.get("title") or req.title)
        req.area = str(context.get("area") or req.area)
        vol = context.get("volatility")
        if isinstance(vol, Volatility):
            req.volatility = vol
        elif isinstance(vol, str):
            try:
                req.volatility = Volatility(vol.strip().lower())
            except ValueError:
                pass  # unknown volatility: the concept's default stays
        questions = context.get("questions")
        if questions:
            normalized: list[ResearchQuestion] = []
            for i, q in enumerate(questions):
                if isinstance(q, ResearchQuestion):
                    normalized.append(q)
                elif isinstance(q, Mapping) and str(q.get("text") or "").strip():
                    normalized.append(
                        ResearchQuestion(
                            qid=str(q.get("qid", f"q{i + 1}")),
                            group=str(q.get("group", "a"))[:1] or "a",
                            text=str(q.get("text", "")),
                        )
                    )
            req.questions = normalized
        sources = context.get("sources")
        if sources:
            req.sources = [
                s for s in (
                    src if isinstance(src, Source) else _source_from_dict(src)
                    for src in sources
                ) if s is not None
            ]
        req.manual_notes = str(context.get("manual_notes") or req.manual_notes)
        req.freshness_window_days = int(
            context.get("freshness_window_days", req.freshness_window_days) or 30
        )
        req.min_sources = int(context.get("min_sources", req.min_sources) or 4)
        req.coverage_threshold = _to_float(context.get("coverage_threshold"), 0.7)
        if context.get("notebook_title"):
            req.notebook_title = str(context["notebook_title"])
        req.delete_notebook_after = _to_bool(context.get("delete_notebook_after"), True)
    return req



def _source_from_dict(raw: Mapping[str, Any] | str) -> Source | None:
    """Builds a Source from a dict or URL string (tolerant, schema of models.py)."""
    if isinstance(raw, str):
        raw = {"url": raw, "source_id": raw, "seed": True, "kind": "url"}
    if not isinstance(raw, Mapping):
        return None
    sid = str(raw.get("source_id") or raw.get("id") or "").strip()
    if not sid:
        url = raw.get("url")
        sid = str(url).strip() if url else ""
    if not sid:
        return None
    kind = str(raw.get("kind") or "url").strip().lower()
    if kind not in ("url", "text", "file"):
        kind = "url"
    url_val = (str(raw["url"]) if raw.get("url") else None)
    domain = str(raw.get("domain") or "")
    if not domain and url_val:
        try:
            from urllib.parse import urlparse
            domain = urlparse(url_val).netloc
        except Exception:
            domain = ""
    return Source(
        source_id=sid,
        url=url_val,
        title=str(raw.get("title") or ""),
        snippet=(str(raw["snippet"]) if raw.get("snippet") else None),
        kind=kind,  # type: ignore[arg-type]
        preferred=bool(raw.get("preferred", False)),
        seed=bool(raw.get("seed", False)),
        # --- Layer F: design fields ---
        domain=domain,
        level=raw.get("level"),
        is_preferred_domain=bool(raw.get("is_preferred_domain", raw.get("preferred", False))),
        is_seed=bool(raw.get("is_seed", raw.get("seed", False))),
        covers=list(raw.get("covers") or []),
        retrieved_at=raw.get("retrieved_at"),
        published_or_updated=raw.get("published_or_updated"),
        content_hash=raw.get("content_hash"),
        kept=bool(raw.get("kept", True)),
        evaluation=dict(raw.get("evaluation") or {}),
    )



def _user_text(question: ResearchQuestion, request: ResearchRequest) -> str:
    """Final text sent to the notebook: question + manual hint from the author.

    The question is self-contained; the manual hint is guidance for the model,
    not a source.
    """
    parts = [question.text.strip()]
    notes = request.manual_notes.strip()
    if notes:
        parts.append(f"Contexto del autor (solo como orientacion): {notes}")
    return "\n\n".join(parts)



def _claim(text: str, source_ids: Sequence[str]) -> Claim:
    """Traceable claim; without sources it is marked ``unverified``."""
    ids = [s for s in source_ids if s]
    return Claim(text=text, source_ids=ids, unverified=not ids)



def estimate_coverage(
    answers: Sequence[ResearchAnswer], num_questions: int
) -> float:
    """Coverage = questions answered with content / total questions.

    Without questions the coverage is considered complete (1.0): nothing is
    pending, there are no gaps.
    """
    if num_questions <= 0:
        return 1.0
    answered = sum(1 for a in answers if a.answer_md.strip())
    return min(1.0, answered / num_questions)



def _compact_ts() -> str:
    """Compact timestamp for backups, e.g. 20261023T101500Z."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------
# Interfaz (Protocol)
# ---------------------------------------------------------------------------


@runtime_checkable

class ResearchBackend(Protocol):
    """Common contract of the research backends.

    The pipeline never imports notebooklm-py directly: it only talks to this
    interface. ``research`` runs the full notebook cycle
    (create -> upload sources -> ask -> answers -> clean up).

    Contract rules (spec Layer 4):
    - Every method is ``async`` (same signature for the fake and the real one).
    - ``notebook_id`` is an opaque string, not interpreted outside.
    - Typed errors: subclasses of ``BackendError``.
    - ``cleanup`` is best-effort and idempotent.
    """

    async def research(
        self,
        concept: ConceptMeta,
        context: Mapping[str, Any] | ResearchRequest | None = None,
    ) -> ResearchResult:
        """Runs the research of a concept and returns the result."""
        ...

    async def cleanup(self) -> None:
        """Cleans up pending artifacts (undeleted notebooks). Best effort."""
        ...


# ---------------------------------------------------------------------------
# FakeBackend (deterministic, no network — tests / dry-run / CI)
# ---------------------------------------------------------------------------


def pipeline_dir(
    concept_id: str,
    workdir: str | Path | None = None,
    config: Any = None,
) -> Path:
    """Directory of research artifacts: ``workdir/concepts/<id>/``.

    Same workdir discipline as estado.json (state.py); artifacts are NEVER
    written to the vault.
    """
    wd = state.resolve_workdir(workdir, config)
    return wd / "concepts" / concept_id



def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomic write: temp file on the same filesystem + ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass



def _backup_if_exists(path: Path, concept_id: str, workdir: Any) -> None:
    """Backup of the previous artifact before overwriting it (pseudocode).

    In ``workdir/backups/<concept_id>/<name>.<ts>.bak``.
    """
    if not path.is_file():
        return
    backup_dir = Path(state.resolve_workdir(workdir)) / "backups" / concept_id
    backup_dir.mkdir(parents=True, exist_ok=True)
    dest = backup_dir / f"{path.name}.{_compact_ts()}.bak"
    try:
        shutil.copy2(path, dest)
    except OSError:
        pass  # best effort: do not block the run because of a failed backup



def build_sources_payload(
    result: ResearchResult,
    request: ResearchRequest | None = None,
) -> dict[str, Any]:
    """Payload of sources.json: final sources used + counts/flags."""
    return {
        "schema_version": SCHEMA_VERSION,
        "concept_id": result.concept_id,
        "generated_at": result.researched_at,
        "backend_provider": result.backend_provider,
        "count": len(result.sources),
        "failed_count": len(result.failed_sources),
        "low_sources": result.low_sources,
        "min_sources": (request.min_sources if request else 4),
        "sources": [to_dict(s) for s in result.sources],
        "failed_sources": list(result.failed_sources),
    }



def build_raw_research(
    result: ResearchResult,
    request: ResearchRequest | None = None,
) -> dict[str, Any]:
    """Payload of raw_research.json following the models.RawResearch contract."""
    req = request or ResearchRequest(
        concept_id=result.concept_id, title=result.concept_id
    )
    plan = ResearchPlan(questions=req.questions, concept_id=req.concept_id)
    raw = RawResearch(
        concept_id=result.concept_id,
        researched_at=result.researched_at,
        volatility=req.volatility.value,
        freshness_window_days=req.freshness_window_days,
        plan=plan,
        answers=list(result.answers),
        coverage=result.coverage,
        low_coverage=result.low_coverage,
        low_sources=result.low_sources,
        notebook_id=result.notebook_id,
        source_ids=[s.source_id for s in result.sources],
        duration_ms=result.duration_ms,
        backend_provider=result.backend_provider,
    )
    return to_dict(raw)



def persist_research(
    result: ResearchResult,
    request: ResearchRequest | None = None,
    *,
    workdir: str | Path | None = None,
    config: Any = None,
) -> tuple[Path, Path]:
    """Persists sources.json + raw_research.json (atomic, with a previous backup).

    Returns (sources_path, raw_research_path). Never writes to the vault.
    """
    wd = state.resolve_workdir(workdir, config)
    artifact_dir = pipeline_dir(result.concept_id, wd)
    try:
        sources_path = artifact_dir / "sources.json"
        raw_path = artifact_dir / "raw_research.json"
        for target in (sources_path, raw_path):
            _backup_if_exists(target, result.concept_id, wd)
        _atomic_write_json(sources_path, build_sources_payload(result, request))
        _atomic_write_json(raw_path, build_raw_research(result, request))
    except OSError as exc:
        raise ResearchPersistError(
            f"no se pudo persistir la investigacion de {result.concept_id}: {exc}"
        ) from exc
    return sources_path, raw_path



def load_cached_research(
    concept_id: str,
    workdir: str | Path | None = None,
    config: Any = None,
) -> dict[str, Any] | None:
    """raw_research.json persisted by a previous run (None if there is none)."""
    raw_path = pipeline_dir(concept_id, workdir, config) / "raw_research.json"
    if not raw_path.is_file():
        return None
    try:
        data = json.loads(raw_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return data if isinstance(data, Mapping) else None



# Official documentation and standards bodies, for any area.
_TRUSTED = re.compile(r"(^|\.)(ietf|w3|whatwg|iso|ieee|acm|nist|owasp|rfc-editor|kernel|mozilla)\.(org|gov)$|"
                      r"\.(gov|edu)(\.[a-z]{2})?$|^(docs?|developers?|learn|dev)\.")


def classify_source(src: Source, preferred_domains: Sequence[str] = ()) -> Source:
    """Fills in domain and level: 1 = preferred by the area, 2 = official or standard, 3 = the rest."""
    host = (urlparse(src.url or "").hostname or "").removeprefix("www.")
    src.domain = src.domain or host
    if src.level is None:
        is_preferred = any(host == d or host.endswith("." + d) for d in preferred_domains)
        src.is_preferred_domain = src.preferred = is_preferred
        src.level = 1 if is_preferred else 2 if _TRUSTED.search(host) else 3
    return src


def load_cached_sources(
    concept_id: str,
    workdir: str | Path | None = None,
    config: Any = None,
) -> list[Source]:
    """Sources persisted by a previous run (empty list if there are none)."""
    sources_path = pipeline_dir(concept_id, workdir, config) / "sources.json"
    if not sources_path.is_file():
        return []
    try:
        data = json.loads(sources_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    raw_list = data.get("sources") if isinstance(data, Mapping) else None
    if not isinstance(raw_list, list):
        return []
    return [s for s in (_source_from_dict(item) for item in raw_list) if s is not None]



def research_result_from_dict(data: Mapping[str, Any]) -> ResearchResult | None:
    """Rebuilds a ResearchResult from raw_research.json (cache)."""
    if not isinstance(data, Mapping):
        return None
    concept_id = data.get("concept_id")
    if not concept_id:
        return None
    answers: list[ResearchAnswer] = []
    for raw in data.get("answers") or []:
        if not isinstance(raw, Mapping):
            continue
        claims: list[Claim] = []
        for c in raw.get("claims") or []:
            if not isinstance(c, Mapping):
                continue
            claims.append(
                Claim(
                    text=str(c.get("text", "")),
                    source_ids=[str(s) for s in (c.get("source_ids") or [])],
                    unverified=bool(c.get("unverified", False)),
                )
            )
        answers.append(
            ResearchAnswer(
                qid=str(raw.get("qid", "")),
                group=str(raw.get("group", "a")),
                answer_md=str(raw.get("answer_md", "")),
                claims=claims,
            )
        )
    return ResearchResult(
        concept_id=str(concept_id),
        notebook_id=data.get("notebook_id"),
        answers=answers,
        sources=load_cached_sources(str(concept_id)),
        coverage=float(data.get("coverage", 0.0) or 0.0),
        low_coverage=bool(data.get("low_coverage", False)),
        low_sources=bool(data.get("low_sources", False)),
        duration_ms=int(data.get("duration_ms", 0) or 0),
        backend_provider=str(data.get("backend_provider", "fake")),
        researched_at=str(data.get("researched_at") or ""),
    )


# ---------------------------------------------------------------------------
# Integration with state.py (transitions to researched / failed)
# ---------------------------------------------------------------------------


async def run_research_phase(
    backend: ResearchBackend,
    concept: ConceptMeta,
    config: Any = None,
    *,
    workdir: str | Path | None = None,
    request: ResearchRequest | Mapping[str, Any] | None = None,
    force: bool = False,
) -> ResearchResult:
    """Research phase integrated with the state machine.

    Flow (spec layers 3/4):
    1. Loads the state (or creates pending). Cache: if it is already ``researched``
       (or further along the pipeline) and raw_research.json exists, it is reused
       (idempotency) unless ``force``.
    2. Valid transition to ``researching`` (from pending / failed / suspended
       researching), persisting the checkpoint. With ``force`` from
       ``researched`` / ``synthesized``: the machine does not allow
       researched -> researching, so the previous result is first invalidated via
       researched -> failed (reason "forced") and the state can be re-entered
       through failed -> researching.
    3. ``backend.research(concept, request)`` + persistence of artifacts in
       ``concepts/<id>/``.
    4. Success: ``researched`` with phase_data (coverage, paths, notebook_id).
       Failure: ``failed`` (retryable) with the error and ``failed_phase``
       ("researching"). Auth or circuit breaker errors are persisted with an
       explicit ``failed_reason`` for human action; the retry comes back from
       ``failed`` (allowed by the machine: failed -> researching).

    Re-raises the error after persisting the failed state.

    State note: the machine does not allow researching -> needs_review, so EVERY
    error moves to ``failed``; the reason for the human block lives in
    ``failed_reason`` inside phase_data (auth / circuit_breaker).
    """
    Status = state.ConceptStatus
    wd = state.resolve_workdir(workdir, config)
    st = state.load_state(concept.id, workdir=wd) or state.ConceptState(
        concept_id=concept.id
    )

    # 1. Cache / idempotency: skip if there is already research and it was not forced.
    if not force and st.status in (
        Status.RESEARCHED,
        Status.SYNTHESIZED,
        Status.VALIDATED,
        Status.WRITTEN,
        Status.COMPLETED,
    ):
        cached = load_cached_research(concept.id, workdir=wd)
        rebuilt = research_result_from_dict(cached) if cached else None
        if rebuilt is not None:
            return rebuilt

    # 2. Entry transition to researching (allowed by the machine).
    #    - pending / failed / needs_review -> researching (valid transition).
    #    - researching: resuming an interrupted run (same state).
    #    - researched: re-run (force=True or missing cache): the machine does not
    #      allow researched -> researching, so it runs again without a
    #      transition (step 4 only updates phase_data).
    if st.status in (Status.PENDING, Status.FAILED, Status.NEEDS_REVIEW):
        st.transition_to(Status.RESEARCHING, checkpoint="researching")
    elif st.status not in (Status.RESEARCHING, Status.RESEARCHED):
        raise state.InvalidTransitionError(
            f"no se puede investigar {concept.id} desde estado {st.status.value}"
        )
    state.save_state(st, workdir=wd)

    # 3. Backend execution.
    req = request if isinstance(request, ResearchRequest) else _coerce_request(
        concept, request if isinstance(request, Mapping) else None
    )

    try:
        result = await backend.research(concept, req)
        sources_path, raw_path = persist_research(
            result, req, workdir=wd, config=config
        )
    except Exception as exc:  # noqa: BLE001 - se persiste failed y se re-lanza
        reason = "error"
        if isinstance(exc, BackendAuthError):
            reason = "auth"
        elif isinstance(exc, BackendCircuitOpenError):
            reason = "circuit_breaker"
        elif isinstance(exc, BackendTimeout):
            reason = "timeout"
        elif isinstance(exc, BackendRateLimitError):
            reason = "rate_limit"
        elif isinstance(exc, BackendNetworkError):
            reason = "network"
        elif isinstance(exc, ResearchPersistError):
            reason = "persist"
        st.transition_to(
            Status.FAILED,
            checkpoint="researching",
            phase_data={
                "failed_phase": "researching",
                "failed_reason": reason,
                "research_done": False,
            },
            error=str(exc),
        )
        state.save_state(st, workdir=wd)
        raise

    # 4. Success: transition to researched + pointers to the artifacts.
    phase_data = {
        "research_done": True,
        "coverage": result.coverage,
        "low_coverage": result.low_coverage,
        "low_sources": result.low_sources,
        "notebook_id": result.notebook_id,
        "sources_path": str(sources_path),
        "raw_research_path": str(raw_path),
        "backend_provider": result.backend_provider,
    }
    if st.status != Status.RESEARCHED:
        st.transition_to(Status.RESEARCHED, checkpoint="researching", phase_data=phase_data)
    else:
        # Re-run from researched (force=True / no cache): the machine does not
        # allow researched -> researched, so it is refreshed without a transition.
        st.phase_data = phase_data
        st.checkpoint = "researching"
    state.save_state(st, workdir=wd)
    return result


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------



def create_backend(
    config: Any = None,
    provider: str | None = None,
) -> ResearchBackend:
    """Instantiates the backend once per run (spec: do not create one per concept).

    Precedence: ``provider`` (CLI) > env ``BACKEND_PROVIDER`` >
    ``config.backend.provider`` > "fake".
    """
    # Lazy import (same pattern as the create_backend wrapper): avoids a circular
    # import and does not require notebooklm-py for the fake backend.
    from .notebook import FakeBackend, NotebookLMBackend
    p = (
        provider
        or os.environ.get("BACKEND_PROVIDER")
        or _cfg(config, "backend", "provider")
        or "fake"
    )
    p = str(p).strip().lower()

    if p == "fake":
        return FakeBackend(
            fixtures_dir=_cfg(config, "backend", "fake", "fixtures_dir"),
            latency_ms=int(_cfg(config, "backend", "fake", "latency_ms", default=0) or 0),
        )

    if p == "notebooklm":
        backend = NotebookLMBackend(config)
        backend.validate()  # fail fast before processing concepts
        return backend

    raise BackendConfigError(
        f"backend desconocido: {p!r} (opciones: 'fake' | 'notebooklm')"
    )


# ---------------------------------------------------------------------------
# Schema validation (Capa A)
# ---------------------------------------------------------------------------

ARTIFACT_SCHEMAS = {
    "sources": {"required": ["sources"]},
    "raw_research": {"required": ["concept_id", "answers"]},
    "synthesis": {"required": ["concept_id", "markdown", "sections"]},
    "validation": {"required": ["concept_id", "is_valid", "issues"]},
    "state": {"required": ["concept_id", "status"]},
}

# Expected types per required field (None = no specific type check).
ARTIFACT_FIELD_TYPES: dict[str, dict[str, Any]] = {
    "sources": {"sources": list},
    "raw_research": {"concept_id": str, "answers": list},
    "synthesis": {"concept_id": str, "markdown": str, "sections": dict},
    "validation": {"concept_id": str, "is_valid": bool, "issues": list},
    "state": {"concept_id": str, "status": str},
}



class SchemaError(ValueError):
    """The JSON artifact does not meet the minimum schema."""

    pass



def validate_artifact_schema(data: Any, schema_name: str) -> None:
    """Validates the required fields of a pipeline JSON artifact.

    Supported schemas and their required fields:
    - ``sources``: requires ``sources`` (list).
    - ``raw_research``: requires ``concept_id``, ``answers`` (list).
    - ``synthesis``: requires ``concept_id``, ``markdown``, ``sections``.
    - ``validation``: requires ``concept_id``, ``is_valid``, ``issues``.
    - ``state``: requires ``concept_id``, ``status``.

    If a required field is missing or has the wrong type, it raises
    ``SchemaError`` (a subclass of ``ValueError``) with a clear message. Unknown
    schemas are not validated (no-op) so as not to break future integrations.

    Callers are responsible for skipping when the artifact does not exist or is
    empty (validate only artifacts that are present).
    """
    if not isinstance(data, dict):
        raise SchemaError(f"{schema_name}: se esperaba un dict, se recibio {type(data).__name__}")
    if schema_name not in ARTIFACT_SCHEMAS:
        return
    required = ARTIFACT_SCHEMAS[schema_name]["required"]
    field_types = ARTIFACT_FIELD_TYPES.get(schema_name) or {}
    problems: list[str] = []
    for key in required:
        value = data.get(key)
        if value is None:
            problems.append(f"falta el campo requerido {key!r}")
            continue
        expected = field_types.get(key)
        if expected is list and not isinstance(value, list):
            problems.append(f"el campo {key!r} debe ser una lista, se encontro {type(value).__name__}")
        elif expected is dict and not isinstance(value, dict):
            problems.append(f"el campo {key!r} debe ser un objeto, se encontro {type(value).__name__}")
        elif expected is bool and not isinstance(value, bool):
            problems.append(f"el campo {key!r} debe ser un booleano, se encontro {type(value).__name__}")
        elif expected is str and not isinstance(value, str):
            problems.append(f"el campo {key!r} debe ser texto, se encontro {type(value).__name__}")
    if problems:
        raise SchemaError(f"{schema_name}: " + "; ".join(problems))



# (factory create_backend already defined above; do not redefine it here, to avoid recursion)
