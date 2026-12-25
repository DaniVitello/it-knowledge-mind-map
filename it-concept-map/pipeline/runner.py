"""Orquestador del pipeline: decide que fase sigue a partir del estado guardado.

    research -> synthesis -> validation -> writing -> closing

- El estado en disco es la fuente de verdad: un corte en cualquier punto se
  retoma en la fase que falta, sin repetir las ya hechas.
- Un problema del *concepto* (validacion, datos) lo marca `failed`. Un problema
  del *servicio* (cuota, credenciales, red cortada) pausa el lote y deja el
  concepto listo para retomar: no quema el resto de la lista.
- Una nota editada a mano no se pisa: queda en `needs_review` hasta aprobarla.
"""
from __future__ import annotations

import asyncio
import datetime
import hashlib
import http.client
import json
import re
import time
import urllib.error
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import log
import research as R
import state
import synthesis as S
import validation as V
import writer
from llm.llm_groq import LLMUnavailableError
from models import ConceptMeta, Synthesis
from sources import backend as B
from utility import dod

SCHEMA_VERSION = "1.0.0"
Status = state.ConceptStatus

PHASES = ("research", "synthesis", "validation", "writing", "closing")
# Estado con el que cada fase espera encontrar al concepto.
ENTRY = {
    "research": Status.PENDING,
    "synthesis": Status.RESEARCHED,
    "validation": Status.SYNTHESIZED,
    "writing": Status.VALIDATED,
    "closing": Status.WRITTEN,
}
NEXT = {
    Status.PENDING: "research", Status.RESEARCHING: "research", Status.RESEARCHED: "synthesis",
    Status.SYNTHESIZED: "validation", Status.VALIDATED: "writing", Status.WRITTEN: "closing",
}
# Un concepto que no valido se vuelve a redactar: validar lo mismo daria lo mismo.
RETRY_FROM = {
    "researching": "research", "synthesizing": "synthesis", "validating": "synthesis",
    "writing": "writing", "dod": "synthesis", "closing": "closing",
}
FAILED_NAME = {"research": "researching", "synthesis": "synthesizing", "validation": "validating",
               "writing": "writing", "closing": "closing"}
ARTIFACTS = {"synthesis": ("raw_research.json", "sources.json"), "validation": ("synthesis.json",),
             "writing": ("synthesis.json", "validation.json"), "closing": ("synthesis.json", "validation.json")}

# Reintentar o seguir con otro concepto no arregla ninguno de estos.
SERVICE_ERRORS = (B.BackendAuthError, B.BackendRateLimitError, B.BackendCircuitOpenError, B.BackendConfigError,
                  LLMUnavailableError)
# Se reintentan; si persisten, el servicio no responde y tampoco es culpa del concepto.
OUTAGES = (B.BackendNetworkError, B.BackendTimeout, ConnectionError, TimeoutError, urllib.error.URLError,
           http.client.HTTPException)
MAX_FIXES = 1


class ServicePaused(Exception):
    """Un servicio externo no esta disponible: hay que frenar el lote."""


class ServiceOutage(ServicePaused):
    """No respondio tras reintentar. Puede ser solo este concepto: el lote frena al segundo seguido."""


class HandEdited(Exception):
    """La nota tiene contenido que el pipeline no escribio."""


def _is_outage(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500  # un 4xx es un problema del pedido
    return isinstance(exc, OUTAGES)


@dataclass
class RunReport:
    concept_id: str
    status: str = "pending"
    phases_completed: list[str] = field(default_factory=list)
    error: str | None = None
    cause: str | None = None
    duration_ms: int = 0
    schema_version: str = SCHEMA_VERSION


@dataclass
class BatchReport:
    total: int = 0
    completed: int = 0
    failed: int = 0
    blocked: int = 0
    skipped: int = 0
    needs_review: int = 0
    paused_reason: str | None = None
    results: list[RunReport] = field(default_factory=list)
    duration_ms: int = 0
    schema_version: str = SCHEMA_VERSION


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class Runner:
    """Lleva cada concepto hasta su nota escrita y verificada."""

    def __init__(self, cfg: dict | None = None, llm=None, workdir: str | Path | None = None, backend=None):
        self.cfg = cfg or {}
        self.workdir = str(workdir or self.cfg.get("workdir", "workdir"))
        self.llm = llm
        self._backend = backend
        self.run_id = f"run-{datetime.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        self.logger = log.RunLogger(self.workdir, self.run_id)
        self.max_retries = int(self.cfg.get("max_phase_retries", 3))
        self.backoff_s = float(self.cfg.get("retry_backoff_s", 2))
        self.pacing_s = float((self.cfg.get("pacing") or {}).get("between_concepts_s", 0) or 0)

    # -- Que sigue ----------------------------------------------------------

    def _dir(self, concept: ConceptMeta) -> Path:
        return Path(self.workdir) / "concepts" / concept.id

    def _load(self, concept: ConceptMeta) -> state.ConceptState:
        return state.load_state(concept.id, workdir=self.workdir) or state.ConceptState(concept_id=concept.id)

    def _note_path(self, concept: ConceptMeta) -> Path:
        path = Path(concept.note_path)
        return path if path.is_absolute() else Path(self.cfg.get("vault_path", "")) / path

    # -- De quien es lo que hay en el bloque ------------------------------------
    # `written.json` guarda la huella de lo que escribio el pipeline. Vive aparte
    # del estado porque cada fase reemplaza `phase_data`.

    @staticmethod
    def _fingerprint(inside: str) -> str:
        """Huella del contenido, sin el pie de trazabilidad (lleva la hora)."""
        text = re.sub(r"<!-- trazabilidad:.*?-->", "", inside.replace("\r\n", "\n"), flags=re.S).strip()
        return hashlib.sha256(text.encode("utf-8")).hexdigest() if text else ""

    def _note_text(self, concept: ConceptMeta) -> str:
        return self._note_path(concept).read_bytes().decode("utf-8")

    def _current(self, concept: ConceptMeta) -> str:
        span = writer.find_markers(self._note_text(concept))
        return self._fingerprint(span.raw_inside) if span else ""

    def _record(self, concept: ConceptMeta, known: list[str], approved: bool = False) -> None:
        B._atomic_write_json(self._dir(concept) / "written.json", {"known": known, "approved": approved})

    def _ownership(self, concept: ConceptMeta) -> str:
        """own | approved | edited | unknown (hay contenido y ningun registro de quien lo escribio)."""
        current = self._current(concept)
        if not current:
            return "own"
        record = _read_json(self._dir(concept) / "written.json")
        if "known" in record:
            if current not in record["known"]:
                return "edited"
            return "approved" if record.get("approved") else "own"
        # Estados guardados antes de que existiera written.json.
        stored = (self._load(concept).phase_data.get("write_result") or {}).get("inside_hash")
        if not stored:
            return "unknown"
        return "own" if writer.content_hash_inside(self._note_text(concept)) == stored else "edited"

    def _is_stale(self, concept: ConceptMeta) -> bool:
        raw = _read_json(self._dir(concept) / "raw_research.json")
        try:
            when = datetime.datetime.fromisoformat(str(raw["researched_at"]).replace("Z", "+00:00"))
            window = int(raw["freshness_window_days"])
        except (KeyError, TypeError, ValueError):
            return False  # investigacion anterior a que se guardara la fecha
        return (datetime.datetime.now(datetime.timezone.utc) - when).days > window

    def plan(self, concept: ConceptMeta) -> tuple[str, str | None]:
        """(situacion, fase que sigue). No ejecuta ni modifica nada."""
        st = self._load(concept)
        owner = self._ownership(concept)
        if st.status == Status.NEEDS_REVIEW or owner == "edited" \
                or (owner == "unknown" and st.status != Status.COMPLETED):
            return "needs_review", None
        if st.status == Status.COMPLETED:
            return ("stale", "research") if self._is_stale(concept) else ("completed", None)
        phase = NEXT.get(st.status) or RETRY_FROM.get(str(st.phase_data.get("failed_phase")), "research")
        # Si falta lo que la fase necesita leer, se retrocede hasta poder generarlo.
        while any(not _read_json(self._dir(concept) / f) for f in ARTIFACTS.get(phase, ())):
            phase = PHASES[PHASES.index(phase) - 1]
        return st.status.value, phase

    # -- Ejecucion ------------------------------------------------------------

    def _enter(self, concept: ConceptMeta, phase: str) -> state.ConceptState:
        st = self._load(concept)
        if st.status != ENTRY[phase]:
            st.transition_to(ENTRY[phase], force=True)
        st.checkpoint = phase
        for key in ("failed_phase", "failed_reason"):
            st.phase_data.pop(key, None)
        state.save_state(st, workdir=self.workdir)
        return st

    def _fail(self, concept: ConceptMeta, phase: str, error: str, reason: str = "error") -> None:
        st = self._load(concept)
        if st.status != Status.FAILED:
            st.transition_to(Status.FAILED, force=True)
        st.error = error
        st.phase_data["failed_phase"] = FAILED_NAME.get(phase, phase)
        st.phase_data["failed_reason"] = reason
        state.save_state(st, workdir=self.workdir)

    async def _with_retry(self, concept: ConceptMeta, phase: str, call):
        for attempt in range(1, self.max_retries + 1):
            try:
                return await call()
            except Exception as exc:
                if isinstance(exc, SERVICE_ERRORS) or not _is_outage(exc) or attempt == self.max_retries:
                    raise
                self._enter(concept, phase)  # el intento fallido dejo el estado en `failed`
                await asyncio.sleep(self.backoff_s * 2 ** (attempt - 1))

    async def _research(self, concept, _report):
        if self._backend is None:
            # Uno por corrida: el corte por fallos consecutivos vive en la instancia.
            self._backend = B.create_backend(self.cfg)
        phase = R.ResearchPhase(self._backend, {"workdir": self.workdir})
        await self._with_retry(concept, "research", lambda: phase.run(concept, force=True))
        return "synthesis"

    async def _synthesis(self, concept, _report):
        validation = _read_json(self._dir(concept) / "validation.json")
        feedback = validation.get("issues") or [] if validation.get("is_valid") is False else []
        phase = S.SynthesisPhase(llm=self.llm, cfg={"workdir": self.workdir, "concepts": self.cfg.get("concepts") or {}})
        await self._with_retry(concept, "synthesis", lambda: phase.run(concept, force=True, feedback=feedback))
        return "validation"

    async def _validation(self, concept, report):
        res = await V.ValidationPhase(cfg={"workdir": self.workdir}).run(concept, force=True)
        if res.is_valid:
            return "writing"
        if report.phases_completed.count("synthesis") <= MAX_FIXES and "synthesis" in report.phases_completed:
            return "synthesis"
        report.status, report.cause = "failed", "validation"
        report.error = "no paso la validacion: " + "; ".join(res.issues)
        return None

    def _write(self, concept, report, dry_run: bool):
        data = _read_json(self._dir(concept) / "synthesis.json")
        sources = _read_json(self._dir(concept) / "sources.json").get("sources") or []
        links = [f"- [{s.get('title') or s['url']}]({s['url']})" for s in sources if s.get("url")]
        markdown = data["markdown"].strip() + ("\n\n## Fuentes\n" + "\n".join(links) if links else "")
        synth = Synthesis(concept_id=concept.id, title=concept.title, markdown=markdown,
                          sections=data.get("sections", {}), prompt_version=data.get("prompt_version", ""),
                          unverified_items=data.get("unverified_items", []))
        config = {"vault_path": str(self.cfg.get("vault_path", "")), "workdir": self.workdir}
        safe = writer.SafeWriter(config=config, workdir=self.workdir, run_id=self.run_id)
        concept.note_path = self._note_path(concept)
        if dry_run:
            diff = safe.write_concept(concept, synth, dry_run=True)
            (self._dir(concept) / "preview.diff").write_text(diff.unified_diff(), encoding="utf-8", newline="\n")
            report.status = Status.VALIDATED.value
            return None
        # Justo antes de escribir: pudo editarse mientras se investigaba o redactaba.
        if self._ownership(concept) not in ("own", "approved"):
            raise HandEdited
        ours = self._fingerprint(markdown)
        # Antes y despues: si se corta en el medio, cualquiera de las dos versiones es propia.
        self._record(concept, [self._current(concept), ours])
        writer.writing_phase(concept=concept, synthesis=synth, state=self._load(concept), config=config,
                             workdir=self.workdir, writer=safe, run_id=self.run_id)
        self._record(concept, [ours])
        return "closing"

    def _close(self, concept, report):
        """Definicion de terminado: solo se completa lo que se pudo verificar."""
        st = self._load(concept)
        synth = _read_json(self._dir(concept) / "synthesis.json")
        check = dod.verify_dod(concept, synth, None, st, workdir=self.workdir)
        if not check.ok:
            report.status, report.cause = "failed", "dod"
            report.error = "no cumple la definicion de terminado: " + "; ".join(check.failed)
            self._fail(concept, "dod", report.error, "dod_failed")
            return None
        writer.mark_completed(st, workdir=self.workdir)
        report.status = "completed"
        return None

    def _needs_review(self, concept: ConceptMeta, report: RunReport) -> RunReport:
        report.status = "needs_review"
        report.error = "la nota tiene contenido escrito a mano: aprobarla (approve) o regenerarla (run --force)"
        st = self._load(concept)
        if st.status != Status.NEEDS_REVIEW:
            st.transition_to(Status.NEEDS_REVIEW, error=report.error, force=True)
            state.save_state(st, workdir=self.workdir)
        return report

    async def run_concept(self, concept: ConceptMeta, force: bool = False, dry_run: bool = False,
                          force_phase: str | None = None, refresh: str | None = None) -> RunReport:
        """Lleva un concepto hasta donde se pueda. Lanza ServicePaused si un servicio no responde.

        Solo ``force`` pisa lo escrito a mano. ``refresh`` ("stale" | "all") y
        ``force_phase`` rehacen lo que escribio el pipeline. "all" tambien
        reemplaza contenido de origen desconocido (queda copia en backups/).
        """
        report = RunReport(concept_id=concept.id)
        started = time.monotonic()
        situation, phase = self.plan(concept)
        owner = self._ownership(concept)
        if force_phase:
            phase = force_phase.lower()
            if phase not in PHASES:
                raise ValueError(f"fase desconocida: {force_phase} (opciones: {', '.join(PHASES)})")
        elif force:
            phase = "research"
        elif situation == "stale" and refresh is None:
            phase = None
        elif refresh == "all" and (situation == "completed" or owner == "unknown"):
            phase = "research"

        if not force:
            if situation == "needs_review" and (owner != "unknown" or refresh != "all"):
                return self._needs_review(concept, report)
            if phase and owner == "approved":
                report.status = "needs_review"
                report.error = "tiene una edicion a mano aprobada: solo se reemplaza con run --force"
                return report
        if phase is None:
            report.status = "completed"
            return report
        # Desde aca lo que hay en el bloque se puede reemplazar; lo que se edite despues, no.
        # Una simulacion no da ese permiso.
        if owner == "own" or not dry_run:
            current = self._current(concept)
            known = _read_json(self._dir(concept) / "written.json").get("known", [])
            if current and (current not in known or owner == "approved"):
                self._record(concept, [current])

        self.logger.event(concept.id, "run_start", phase=phase, force=force, dry_run=dry_run)
        while phase:
            self._enter(concept, phase)
            try:
                if phase == "writing":
                    following = self._write(concept, report, dry_run)
                elif phase == "closing":
                    following = self._close(concept, report)
                else:
                    following = await getattr(self, f"_{phase}")(concept, report)
            except HandEdited:
                self.logger.event(concept.id, "hand_edited", phase=phase)
                return self._needs_review(concept, report)
            except Exception as exc:  # noqa: BLE001 - el fallo de un concepto no frena al resto
                pause = ServicePaused if isinstance(exc, SERVICE_ERRORS) else ServiceOutage if _is_outage(exc) else None
                if pause:
                    reason = str(exc) or type(exc).__name__
                    self._enter(concept, phase)
                    self.logger.event(concept.id, "paused", phase=phase, error=reason)
                    raise pause(reason) from exc
                report.status, report.error = "failed", f"{phase}: {exc}"
                self._fail(concept, phase, str(exc))
                self.logger.event(concept.id, "phase_failed", phase=phase, error=f"{type(exc).__name__}: {exc}")
                break
            if phase != "closing":
                report.phases_completed.append(phase)
            self.logger.event(concept.id, "phase_done", phase=phase)
            phase = following
        report.duration_ms = int((time.monotonic() - started) * 1000)
        self.logger.event(concept.id, "run_end", status=report.status)
        return report

    async def run_batch(self, concepts: list, on_result=None, **options: Any) -> BatchReport:
        """Procesa en orden. Al pausarse, lo que falta queda `blocked` y se retoma en la proxima corrida."""
        batch = BatchReport(total=len(concepts))
        started = time.monotonic()
        self.logger.run_start(len(concepts))
        outage = last_outage = None
        for i, concept in enumerate(concepts):
            if batch.paused_reason:
                rep = RunReport(concept_id=concept.id, status="blocked")
            else:
                try:
                    rep = await self.run_concept(concept, **options)
                    outage = None
                except ServicePaused as exc:
                    if not isinstance(exc, ServiceOutage) or outage:
                        batch.paused_reason = str(exc)
                    outage = last_outage = str(exc)
                    rep = RunReport(concept_id=concept.id, status="blocked", error=str(exc), cause="service")
                except (OSError, UnicodeDecodeError) as exc:
                    # La nota se movio o no se puede leer. El estado queda como estaba: se puede retomar.
                    rep = RunReport(concept_id=concept.id, status="failed", error=f"no se pudo leer la nota: {exc}")
            batch.results.append(rep)
            counter = rep.status if rep.status in ("completed", "failed", "blocked", "needs_review") else "skipped"
            setattr(batch, counter, getattr(batch, counter) + 1)
            if on_result:
                on_result(rep)
            if self.pacing_s and rep.phases_completed and i < len(concepts) - 1:
                await asyncio.sleep(self.pacing_s)
        batch.paused_reason = batch.paused_reason or last_outage
        batch.duration_ms = int((time.monotonic() - started) * 1000)
        self.logger.run_end(batch.completed, batch.failed, batch.duration_ms)
        return batch

    def approve(self, concept: ConceptMeta) -> None:
        """Acepta la version editada a mano como la vigente."""
        self._record(concept, [self._current(concept)], approved=True)
        st = self._load(concept)
        if st.status != Status.COMPLETED:
            st.transition_to(Status.COMPLETED, force=True)
        state.save_state(st, workdir=self.workdir)
        self.logger.event(concept.id, "approved")
