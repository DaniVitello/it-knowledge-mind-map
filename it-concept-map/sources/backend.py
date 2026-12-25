"""Backend de investigacion — Capa 4 de implementacion.

Interfaz + fake + notebooklm. Abstrae el acceso a NotebookLM detras de un
contrato unico (`ResearchBackend`) para que investigacion (Capa 5), sintesis
(Capa 7) y validacion (Capa 8) no dependan de un proveedor concreto.

Componentes:
- ``ResearchBackend``: Protocol con ``research(concept, context)`` y
  ``cleanup()``. El pipeline solo habla con esta interfaz.
- ``ResearchRequest`` / ``ResearchResult`` (+ ``Source`` re-exportada de
  models.py): dataclasses del contrato.
- ``FakeBackend``: implementacion en memoria, determinista, sin red
  (tests, dry-run, CI).
- ``NotebookLMBackend``: adaptador async de ``notebooklm-py`` v0.8.4
  (API directa, sin subprocess: evita el bug de encoding del CLI en
  Windows; ver docs/learnings.md).
- ``run_research_phase``: integracion con state.py (transiciones
  researching -> researched / failed) y persistencia de fuentes y
  respuestas en ``workdir/concepts/<concept_id>/`` (sources.json,
  raw_research.json).
- ``create_backend``: factory con precedencia parametro > env (BACKEND_PROVIDER)
  > config.yaml.

Segun "explicacion del proyecto por capas v1.md" (Capa 4) y su pseudo-codigo:
- El pipeline nunca importa notebooklm-py directamente; solo la interfaz.
- Timeouts obligatorios en toda llamada de red (sin timeout = bug), con
  ``asyncio.wait_for``.
- ``delete`` idempotente: no falla si el notebook ya no existe.
- Reintentos con backoff exponencial solo para errores transitorios
  (timeout / red / rate limit). Errores de auth/config no se reinician.
- Trazabilidad: cada respuesta mapea afirmaciones (claims) a source_id;
  claim sin fuente se marca ``unverified`` (la validacion lo penaliza).
- Limpieza best-effort de notebooks huerfanos: ante fallo post-create se
  intenta borrar el notebook, y ``cleanup()`` retoma los pendientes.
- Circuit breaker simple: N fallos de red consecutivos abortan rapido.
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
# Dataclasses del contrato
# ---------------------------------------------------------------------------


@dataclass
class ResearchRequest:
    """Contexto (y entradas) de la investigacion de un concepto.

    Lo arma la fase de investigacion (Capa 5): fuentes preseleccionadas,
    plan de preguntas (grupos a/b/c) y parametros de estrategia.
    ``ResearchBackend.research(concept)`` sin request infiere uno minimo
    desde el ``ConceptMeta``.
    """

    concept_id: str
    title: str
    area: str = ""
    volatility: Volatility = Volatility.SEMI_STABLE
    # Plan de preguntas: a = fundamento estable, b = practica moderna,
    # c = relaciones / casos de uso.
    questions: list[ResearchQuestion] = field(default_factory=list)
    # Fuentes a subir al notebook (url / text / file).
    sources: list[Source] = field(default_factory=list)
    # Dominios que el area considera autoridad: ordenan lo que se descubre.
    preferred_domains: list[str] = field(default_factory=list)
    key_ideas: list[str] = field(default_factory=list)
    # Contexto adicional del autor (manual_notes / hints), se anexa a cada
    # pregunta como orientacion. Nunca reemplaza fuentes.
    manual_notes: str = ""
    # Parametros de estrategia (defaults de la spec; config los ajusta).
    freshness_window_days: int = 30
    min_sources: int = 4
    coverage_threshold: float = 0.7
    # Titulo custom del notebook y limpieza post-research.
    notebook_title: str | None = None
    delete_notebook_after: bool = True

    schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_concept(cls, concept: ConceptMeta) -> "ResearchRequest":
        """Request minimo derivado del ConceptMeta (sin plan ni fuentes)."""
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
    """Resultado bruto de una investigacion ejecutada por un backend.

    ``notebook_id`` queda en ``None`` si el notebook ya fue eliminado
    (delete_notebook_after=True), para no dejar referencias a recursos
    que ya no existen.
    """

    concept_id: str
    notebook_id: str | None
    answers: list[ResearchAnswer] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    # Fuentes del request que no pudieron subirse (best-effort, no bloquean).
    failed_sources: list[dict[str, Any]] = field(default_factory=list)
    coverage: float = 0.0
    low_coverage: bool = False
    low_sources: bool = False
    duration_ms: int = 0
    backend_provider: str = "fake"
    researched_at: str = field(default_factory=now_iso)

    schema_version: str = SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Excepciones (jerarquia de la spec)
# ---------------------------------------------------------------------------



class BackendError(Exception):
    """Error base de la capa backend."""



class BackendTimeout(BackendError):
    """Una operacion excedio su timeout."""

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
    """Red caida, 5xx u otro error transitorio de transporte."""



class BackendRateLimitError(BackendNetworkError):
    """Cuota / 429: rate limit del servicio."""



class BackendNotFoundError(BackendError):
    """El notebook o fuente pedida no existe (inconsistencia de estado)."""



class BackendConfigError(BackendError):
    """Configuracion invalida o proveedor desconocido."""



class BackendCircuitOpenError(BackendNetworkError):
    """Circuit breaker abierto: N errores de red transitorios consecutivos."""

    def __init__(self, failures: int, threshold: int) -> None:
        super().__init__(
            f"circuit breaker abierto tras {failures} fallos de red consecutivos "
            f"(umbral={threshold}); pausar el lote antes de reintentar"
        )
        self.failures = failures
        self.threshold = threshold



class ResearchPersistError(BackendError):
    """Fallo de IO persistiendo sources.json / raw_research.json."""


# Errores transitorios: se reintentan con backoff (operaciones idempotentes
# o sin side effects; un notebook creado se puede limpiar como best effort).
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
    """Lee config.yaml anidado con fallbacks (mismo criterio que state.py)."""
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
    """Normaliza ``context`` a ResearchRequest (acepta un Mapping crudo)."""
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
                pass  # volatilidad desconocida: queda el default del concepto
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
    """Construye un Source desde un dict o URL string (tolerante, schema de models.py)."""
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
        # --- Capa F: campos del diseno ---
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
    """Texto final enviado al notebook: pregunta + hint manual del autor.

    La pregunta es autocontenida; el hint manual es orientacion para el
    modelo, no una fuente.
    """
    parts = [question.text.strip()]
    notes = request.manual_notes.strip()
    if notes:
        parts.append(f"Contexto del autor (solo como orientacion): {notes}")
    return "\n\n".join(parts)



def _claim(text: str, source_ids: Sequence[str]) -> Claim:
    """Claim trazable; sin fuentes queda marcado ``unverified``."""
    ids = [s for s in source_ids if s]
    return Claim(text=text, source_ids=ids, unverified=not ids)



def estimate_coverage(
    answers: Sequence[ResearchAnswer], num_questions: int
) -> float:
    """Cobertura = preguntas respondidas con contenido / total de preguntas.

    Si no hay preguntas se considera cobertura completa (1.0): no hay nada
    pendiente, no hay brechas.
    """
    if num_questions <= 0:
        return 1.0
    answered = sum(1 for a in answers if a.answer_md.strip())
    return min(1.0, answered / num_questions)



def _compact_ts() -> str:
    """Timestamp compacto para backups, ej: 20261023T101500Z."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------------------
# Interfaz (Protocol)
# ---------------------------------------------------------------------------


@runtime_checkable

class ResearchBackend(Protocol):
    """Contrato comun de los backends de investigacion.

    El pipeline nunca importa notebooklm-py directamente: solo habla con
    esta interfaz. ``research`` ejecuta el ciclo completo del notebook
    (crear -> subir fuentes -> preguntar -> respuestas -> limpiar).

    Reglas del contrato (spec Capa 4):
    - Todos los metodos son ``async`` (misma firma para fake y real).
    - ``notebook_id`` es un string opaco, no se interpreta afuera.
    - Errores tipados: subclases de ``BackendError``.
    - ``cleanup`` es best-effort e idempotente.
    """

    async def research(
        self,
        concept: ConceptMeta,
        context: Mapping[str, Any] | ResearchRequest | None = None,
    ) -> ResearchResult:
        """Ejecuta la investigacion de un concepto y devuelve el resultado."""
        ...

    async def cleanup(self) -> None:
        """Limpia artefactos pendientes (notebooks sin borrar). Best-effort."""
        ...


# ---------------------------------------------------------------------------
# FakeBackend (determinista, sin red — tests / dry-run / CI)
# ---------------------------------------------------------------------------


def pipeline_dir(
    concept_id: str,
    workdir: str | Path | None = None,
    config: Any = None,
) -> Path:
    """Directorio de artefactos de investigacion: ``workdir/concepts/<id>/``.

    Sobre la misma disciplina del workdir que estado.json (state.py); los
    artefactos JAMAS se escriben en el vault.
    """
    wd = state.resolve_workdir(workdir, config)
    return wd / "concepts" / concept_id



def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Escritura atomica: temp en el mismo filesystem + ``os.replace``."""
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
    """Backup del artefacto previo antes de sobrescribir (pseudo-codigo).

    En ``workdir/backups/<concept_id>/<name>.<ts>.bak``.
    """
    if not path.is_file():
        return
    backup_dir = Path(state.resolve_workdir(workdir)) / "backups" / concept_id
    backup_dir.mkdir(parents=True, exist_ok=True)
    dest = backup_dir / f"{path.name}.{_compact_ts()}.bak"
    try:
        shutil.copy2(path, dest)
    except OSError:
        pass  # best-effort: no bloquear la corrida por un backup fallido



def build_sources_payload(
    result: ResearchResult,
    request: ResearchRequest | None = None,
) -> dict[str, Any]:
    """Payload de sources.json: fuentes finales usadas + counts/flags."""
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
    """Payload de raw_research.json conforme al contrato models.RawResearch."""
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
    """Persiste sources.json + raw_research.json (atomicos, con backup previo).

    Devuelve (sources_path, raw_research_path). Nunca escribe en el vault.
    """
    wd = state.resolve_workdir(workdir, config)
    cdir = pipeline_dir(result.concept_id, wd)
    try:
        sources_path = cdir / "sources.json"
        raw_path = cdir / "raw_research.json"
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
    """raw_research.json persistido de una corrida previa (None si no hay)."""
    raw_path = pipeline_dir(concept_id, workdir, config) / "raw_research.json"
    if not raw_path.is_file():
        return None
    try:
        data = json.loads(raw_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return data if isinstance(data, Mapping) else None



# Documentacion oficial y organismos de estandares, para cualquier area.
_TRUSTED = re.compile(r"(^|\.)(ietf|w3|whatwg|iso|ieee|acm|nist|owasp|rfc-editor|kernel|mozilla)\.(org|gov)$|"
                      r"\.(gov|edu)(\.[a-z]{2})?$|^(docs?|developers?|learn|dev)\.")


def classify_source(src: Source, preferred_domains: Sequence[str] = ()) -> Source:
    """Completa dominio y nivel: 1 = preferido del area, 2 = oficial o estandar, 3 = el resto."""
    host = (urlparse(src.url or "").hostname or "").removeprefix("www.")
    src.domain = src.domain or host
    if src.level is None:
        propio = any(host == d or host.endswith("." + d) for d in preferred_domains)
        src.is_preferred_domain = src.preferred = propio
        src.level = 1 if propio else 2 if _TRUSTED.search(host) else 3
    return src


def load_cached_sources(
    concept_id: str,
    workdir: str | Path | None = None,
    config: Any = None,
) -> list[Source]:
    """Fuentes persistidas de una corrida previa (lista vacia si no hay)."""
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
    """Reconstruye un ResearchResult desde raw_research.json (cache)."""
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
# Integracion con state.py (transiciones a researched / failed)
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
    """Fase de investigacion integrada con la maquina de estados.

    Flujo (spec capas 3/4):
    1. Carga estado (o crea pending). Cache: si ya esta ``researched`` (o
       mas alla en el pipeline) y existe raw_research.json, se reusa
       (idempotencia) salvo ``force``.
    2. Transicion valida a ``researching`` (desde pending / failed /
       researching-suspendido). persistencia del checkpoint. Con ``force``
       desde ``researched`` / ``synthesized``: la maquina no permite
       researched -> researching, asi que primero se invalida el resultado
       anterior via researched -> failed (razon "forced") y el estado
       queda re-entrable por la via failed -> researching.
    3. ``backend.research(concept, request)`` + persistencia de artefactos
       en ``concepts/<id>/``.
    4. Exito: ``researched`` con phase_data (coverage, paths, notebook_id).
       Fallo: ``failed`` (reintentable) con error y ``failed_phase``
       ("researching"). Errores de auth o circuit breaker se persisten con
       ``failed_reason`` explicito para accion humana; el reintento vuelve
       desde ``failed`` (permitido por la maquina: failed -> researching).

    Re-lanza el error tras persistir el estado failed.

    Nota de estado: la maquina no permite researching -> needs_review, asi
    que TODO error transita a ``failed``; el motivo del bloqueo humano vive
    en ``failed_reason`` dentro de phase_data (auth / circuit_breaker).
    """
    Status = state.ConceptStatus
    wd = state.resolve_workdir(workdir, config)
    st = state.load_state(concept.id, workdir=wd) or state.ConceptState(
        concept_id=concept.id
    )

    # 1. Cache / idempotencia: skip si ya hay investigacion y no fue forzada.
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

    # 2. Transicion de entrada a researching (permitidas por la maquina).
    #    - pending / failed / needs_review -> researching (transicion valida).
    #    - researching: reanudacion de corrida interrumpida (mismo estado).
    #    - researched: re-corrida (force=True o cache ausente): la maquina no
    #      permite researched -> researching, asi que se re-ejecuta sin
    #      transicionar (paso 4 solo actualiza phase_data).
    if st.status in (Status.PENDING, Status.FAILED, Status.NEEDS_REVIEW):
        st.transition_to(Status.RESEARCHING, checkpoint="researching")
    elif st.status not in (Status.RESEARCHING, Status.RESEARCHED):
        raise state.InvalidTransitionError(
            f"no se puede investigar {concept.id} desde estado {st.status.value}"
        )
    state.save_state(st, workdir=wd)

    # 3. Ejecucion del backend.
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

    # 4. Exito: transicion a researched + pointers de artefactos.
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
        # Re-corrida desde researched (force=True / sin cache): la maquina
        # no permite researched -> researched, se refresca sin transicionar.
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
    """Instancia el backend una vez por corrida (spec: no crear por concepto).

    Precedencia: ``provider`` (CLI) > env ``BACKEND_PROVIDER`` >
    ``config.backend.provider`` > "fake".
    """
    # Import perezoso (mismo patron que la wrapper create_backend): evita import
    # circular y no exige notebooklm-py para el backend fake.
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
        backend.validate()  # fail-fast antes de procesar conceptos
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

# Tipos esperados por campo requerido (None = sin chequeo de tipo especifico).
ARTIFACT_FIELD_TYPES: dict[str, dict[str, Any]] = {
    "sources": {"sources": list},
    "raw_research": {"concept_id": str, "answers": list},
    "synthesis": {"concept_id": str, "markdown": str, "sections": dict},
    "validation": {"concept_id": str, "is_valid": bool, "issues": list},
    "state": {"concept_id": str, "status": str},
}



class SchemaError(ValueError):
    """Artefacto JSON no cumple el esquema minimo."""

    pass



def validate_artifact_schema(data: Any, schema_name: str) -> None:
    """Valida los campos requeridos de un artefacto JSON del pipeline.

    Schemas soportados y sus campos requeridos:
    - ``sources``: requiere ``sources`` (lista).
    - ``raw_research``: requiere ``concept_id``, ``answers`` (lista).
    - ``synthesis``: requiere ``concept_id``, ``markdown``, ``sections``.
    - ``validation``: requiere ``concept_id``, ``is_valid``, ``issues``.
    - ``state``: requiere ``concept_id``, ``status``.

    Si falta un campo requerido o un campo tiene un tipo incorrecto, lanza
    ``SchemaError`` (subclase de ``ValueError``) con mensaje claro. Con schemas
    desconocidos no valida (no-op) para no romper integraciones futuras.

    Los callers son responsables de hacer skip cuando el artefacto no existe
    o esta vacio (validar solo artefactos presentes).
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



# (factory create_backend ya definida arriba; no redefinir aqui para evitar recursion)
