"""NotebookLM adapter (sections 1.2 and 1.3 of the technical design).

Isolated from the generic backend. Imports the base classes and utilities from backend.py.
"""
from __future__ import annotations

from .backend import *
from .backend import _cfg, _claim, _coerce_request, _to_float, _user_text, _TRANSIENT

from dataclasses import dataclass, field

MIN_TRUSTED = 2      # the validator requires two sources of level 1 or 2
MAX_DISCOVERED = 8   # per search


@dataclass
class FakeNotebook:
    """Internal state of a simulated notebook."""

    notebook_id: str
    concept_id: str
    title: str
    sources: dict[str, Source] = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)
    deleted_at: str | None = None



class FakeBackend:
    """In-memory, deterministic backend: same inputs -> same outputs.

    - Without credentials or network. Canned answer per group (a/b/c) or an optional
      fixture ``<fixtures_dir>/<concept_id>.json`` (qid -> answer_md).
    - Records every call in ``calls`` for test assertions
      (``backend.was_called("research")``).
    - ``latency_ms`` simulates the network to try out timeouts/backoff.
    - Sequential counter: predictable ids (fake-nb-1, src-1, ...).
    """

    provider = "fake"

    def __init__(
        self,
        fixtures_dir: str | Path | None = None,
        latency_ms: int = 0,
    ) -> None:
        self.latency_ms = int(latency_ms or 0)
        self.notebooks: dict[str, FakeNotebook] = {}
        self.calls: list[dict[str, Any]] = []
        self.last_cleanup: list[str] = []
        self._counter = 0
        self._fixtures: dict[str, dict[str, str]] = {}
        if fixtures_dir:
            self._fixtures = self._load_fixtures(Path(fixtures_dir))

    # -- API ResearchBackend -------------------------------------------------

    async def research(
        self,
        concept: ConceptMeta,
        context: Mapping[str, Any] | ResearchRequest | None = None,
    ) -> ResearchResult:
        req = _coerce_request(concept, context)
        started = time.perf_counter()
        await self._delay()
        self._counter += 1
        nb_id = f"fake-nb-{self._counter}"
        self.notebooks[nb_id] = FakeNotebook(
            notebook_id=nb_id,
            concept_id=req.concept_id,
            title=req.notebook_title or req.title,
        )
        self._record("create_notebook", concept.id, nb_id)

        # Deterministic source upload: ids by order of arrival.
        uploaded: list[Source] = []
        for i, src in enumerate(req.sources, start=1):
            stored = replace(src, source_id=f"src-{i}")
            self.notebooks[nb_id].sources[stored.source_id] = stored
            uploaded.append(stored)
        self._record("add_sources", nb_id, [s.source_id for s in uploaded])

        # Respuestas deterministas: fixture > canned.
        answers: list[ResearchAnswer] = []
        for q in req.questions:
            raw = self._fixtures.get(req.concept_id, {}).get(q.qid) or self._canned_answer(req, q)
            answers.append(
                ResearchAnswer(
                    qid=q.qid,
                    group=q.group,
                    answer_md=raw,
                    claims=self._canned_claims(raw, uploaded),
                )
            )
        self._record("research", nb_id, [a.qid for a in answers])

        if req.delete_notebook_after:
            await self.delete(nb_id)

        coverage = estimate_coverage(answers, len(req.questions))
        return ResearchResult(
            concept_id=req.concept_id,
            notebook_id=None if req.delete_notebook_after else nb_id,
            answers=answers,
            sources=uploaded,
            failed_sources=[],
            coverage=coverage,
            low_coverage=bool(req.questions) and coverage < req.coverage_threshold,
            low_sources=len(uploaded) < req.min_sources,
            duration_ms=int((time.perf_counter() - started) * 1000),
            backend_provider=self.provider,
            researched_at=now_iso(),
        )

    async def delete(self, notebook_id: str) -> None:
        """Deletes a simulated notebook. Idempotent (does not fail if it does not exist)."""
        await self._delay()
        nb = self.notebooks.get(notebook_id)
        if nb is not None:
            nb.deleted_at = now_iso()
        self._record("delete", notebook_id, nb is not None)

    async def cleanup(self) -> None:
        """Marks every active notebook as deleted. Idempotent."""
        await self._delay()
        self.last_cleanup = [
            nid for nid, nb in self.notebooks.items() if nb.deleted_at is None
        ]
        for nb in self.notebooks.values():
            if nb.deleted_at is None:
                nb.deleted_at = now_iso()
        self._record("cleanup", len(self.last_cleanup))

    # -- Test helpers ---------------------------------------------------------

    def was_called(self, method: str) -> bool:
        """True if at least one call to the method was recorded."""
        return any(c.get("method") == method for c in self.calls)

    def calls_of(self, method: str) -> list[dict[str, Any]]:
        """Every recorded call to a method, in order."""
        return [c for c in self.calls if c.get("method") == method]

    # -- Internos ---------------------------------------------------------------

    async def _delay(self) -> None:
        if self.latency_ms > 0:
            await asyncio.sleep(self.latency_ms / 1000.0)

    def _record(self, method: str, *args: Any) -> None:
        self.calls.append({"method": method, "args": args, "ts": now_iso()})

    @staticmethod
    def _load_fixtures(fixtures_dir: Path) -> dict[str, dict[str, str]]:
        """Loads ``<concept_id>.json`` -> {qid: answer_md}; tolerant to errors."""
        if not fixtures_dir.is_dir():
            return {}
        out: dict[str, dict[str, str]] = {}
        for path in sorted(fixtures_dir.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if not isinstance(raw, Mapping):
                continue
            out[path.stem] = {
                str(qid): str(text)
                for qid, text in raw.items()
                if isinstance(text, str)
            }
        return out

    @staticmethod
    def _group_label(group: str) -> str:
        return {
            "a": "Fundamento estable",
            "b": "Practica moderna",
            "c": "Relaciones y casos de uso",
        }.get(group, "General")

    def _canned_answer(self, req: ResearchRequest, q: ResearchQuestion) -> str:
        """Generic deterministic answer (does not depend on the network or the clock)."""
        label = self._group_label(q.group)
        names = ", ".join(
            (s.title or s.source_id) for s in req.sources[:3]
        ) or "fuentes locales"
        return (
            f"**{q.qid} ({q.group}) — {label}.**\n\n"
            f"Respuesta determinista del FakeBackend para '{req.title}' "
            f"(area {req.area or 'n/a'}). Pregunta: {q.text}\n\n"
            f"Fuentes simuladas consultadas: {names}."
        )

    @staticmethod
    def _canned_claims(raw: str, sources: Sequence[Source]) -> list[Claim]:
        """Deterministic claims: up to 2, traced to the first sources.

        Without sources => ``unverified`` claim (synthesis/validation sees it).
        """
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        first = lines[0][:200] if lines else ""
        if not sources:
            return [_claim(first, [])]
        ids = [s.source_id for s in sources[:2]]
        return [
            _claim(first, ids),
            _claim(lines[-1][:200] if len(lines) > 1 else first, ids),
        ]


# ---------------------------------------------------------------------------
# NotebookLMBackend (async adapter of notebooklm-py)
# ---------------------------------------------------------------------------



def _notebooklm_module() -> Any:
    """Lazy import of notebooklm; None if the package is not installed.

    Lazy so that FakeBackend and the tests do not depend on the real package.
    """
    try:
        import notebooklm  # type: ignore[import-not-found]
    except ImportError:
        return None
    return notebooklm



def _map_library_error(exc: BaseException, op: str, target: str) -> BackendError:
    """Maps notebooklm-py exceptions to the backend's hierarchy.

    The order matters: it checks from the most specific subclass to the generic
    one (RateLimitError and RPCTimeoutError are ALSO RPCError).
    The original cause is chained at the call site (raise ... from exc).
    """
    nlm = _notebooklm_module()
    if isinstance(exc, asyncio.TimeoutError):
        return BackendTimeout(op, target)
    if nlm is not None:
        if isinstance(exc, (nlm.AuthError, nlm.AuthExtractionError)):
            return BackendAuthError(f"{op}: {exc}")
        if isinstance(exc, nlm.RateLimitError):
            return BackendRateLimitError(f"{op} ({target}): {exc}")
        if isinstance(exc, nlm.RPCTimeoutError):
            return BackendTimeout(op, target, str(exc))
        if isinstance(exc, (nlm.OperationTimeoutError, nlm.WaitTimeoutError)):
            return BackendTimeout(op, target, str(exc))
        if isinstance(exc, nlm.NotFoundError):
            return BackendNotFoundError(f"{op} ({target}): {exc}")
        if isinstance(exc, nlm.ConfigurationError):
            return BackendConfigError(f"{op}: {exc}")
        if isinstance(exc, (nlm.ServerError, nlm.RPCError, nlm.NetworkError)):
            msg = str(exc).lower()
            if "exhausted" in msg or "quota" in msg:
                return BackendRateLimitError(
                    f"{op} ({target}): NotebookLM quota agotada - {exc}"
                )
            return BackendNetworkError(f"{op} ({target}): {exc}")
        if isinstance(exc, nlm.NotebookLMError):
            return BackendError(f"{op} ({target}): {exc}")
    return BackendError(f"{op} ({target}): {exc}")



class NotebookLMBackend:
    """Real adapter over ``NotebookLMClient`` (notebooklm-py, async).

    - One client per ``research`` run through ``from_storage()``: it uses the
      library's storage or ``auth_file`` (env var NOTEBOOKLM_AUTH_JSON).
    - Timeouts per operation with ``asyncio.wait_for``.
    - Retry with exponential backoff only for transient errors.
    - Circuit breaker: N consecutive network failures => skips quickly.
    - Cleans up the notebook when done; ``cleanup()`` picks up pending ones.
    - ``register_notebook`` (state.py) puts the id in workdir/notebooks.json
      so that Layer 3 reconciles orphans.
    """

    provider = "notebooklm"

    DEFAULT_TIMEOUTS: dict[str, float] = {
        "create_notebook": 30.0,
        "add_source": 60.0,
        "research": 120.0,
        "discover": 180.0,
        "delete": 30.0,
    }

    def __init__(
        self,
        config: Any = None,
        *,
        workdir: str | Path | None = None,
        auth_file: str | Path | None = None,
        auth_files: Sequence[str | Path] | None = None,
        max_retries: int | None = None,
        backoff_seconds: Sequence[float] | None = None,
        circuit_breaker_threshold: int = 3,
        sleep: Callable[[float], Any] | None = None,
        on_attempt: Callable[[str, int, BaseException | None], None] | None = None,
    ) -> None:
        nlm = _notebooklm_module()
        if nlm is None:
            raise BackendConfigError(
                "notebooklm-py no esta instalado; use provider='fake' o "
                "instale el paquete (py -m pip install notebooklm-py)"
            )
        self._nlm = nlm

        self.timeouts: dict[str, float] = {**self.DEFAULT_TIMEOUTS}
        configured = _cfg(config, "backend", "notebooklm", "timeouts", default=None)
        if isinstance(configured, Mapping):
            for key, value in configured.items():
                if key in self.DEFAULT_TIMEOUTS:
                    self.timeouts[key] = _to_float(value, self.DEFAULT_TIMEOUTS[key])
        self.max_concurrent_notebooks = int(
            _cfg(config, "backend", "notebooklm", "max_concurrent_notebooks", default=2) or 2
        )
        self.workdir = state.resolve_workdir(workdir, config)

        # Credentials: configured auth_file -> env var read by from_storage().
        # Multi-account support: auth_files (list) or auth_file (single).
        if auth_files:
            configured_auths = list(auth_files)
        else:
            configured_auths = _cfg(config, "backend", "notebooklm", "auth_files", default=None)
        if not configured_auths:
            single = auth_file or _cfg(config, "backend", "notebooklm", "auth_file")
            configured_auths = [single] if single else []
        self._auth_files = [
            Path(os.path.expanduser(str(a))).resolve()
            for a in configured_auths if a and Path(os.path.expanduser(str(a))).is_file()
        ]
        self._current_auth_idx = 0
        self.auth_file = self._auth_files[0] if self._auth_files else None
        # Auth is passed through path= in from_storage(), not through an env var.
        # NOTEBOOKLM_AUTH_JSON is for inline JSON, not for paths.

        backoff_cfg = _cfg(config, "pacing", "backoff_seconds", default=None)
        retries_cfg = _cfg(config, "pacing", "max_retries", default=None)
        self.max_retries = max(1, int(
            max_retries if max_retries is not None else (retries_cfg or 3)
        ))
        if backoff_seconds is not None:
            self.backoff_seconds = tuple(float(b) for b in backoff_seconds)
        elif backoff_cfg:
            self.backoff_seconds = tuple(float(b) for b in backoff_cfg)
        else:
            self.backoff_seconds = (2.0, 4.0, 8.0)
        self.circuit_breaker_threshold = max(1, int(circuit_breaker_threshold))
        self._sleep = sleep or asyncio.sleep
        self.on_attempt = on_attempt
        self._semaphore: asyncio.Semaphore | None = None
        self._pending: dict[str, str] = {}  # notebook_id -> concept_id
        self.last_cleanup: list[str] = []
        self.consecutive_failures = 0
        self.circuit_cooldown_s = 300.0
        self._opened_at = 0.0
        self._clock = time.monotonic

    # -- Validacion fail-fast ---------------------------------------------------

    def validate(self) -> None:
        """Validates credentials/config on startup (spec: fail fast).

        With a configured ``auth_file`` that does not exist, it fails BEFORE
        processing concepts. With the default storage the library is trusted: if
        cookies are missing, the first real call will raise BackendAuthError.
        """
        if self.auth_file is not None and not self.auth_file.is_file():
            raise BackendAuthError(
                f"auth_file de NotebookLM no encontrado: {self.auth_file}. "
                "Renovar credenciales (export de cookies) antes de correr."
            )

    # -- API ResearchBackend --------------------------------------------------------

    async def research(
        self,
        concept: ConceptMeta,
        context: Mapping[str, Any] | ResearchRequest | None = None,
    ) -> ResearchResult:
        """Full cycle: create notebook -> sources -> questions -> clean up."""
        req = _coerce_request(concept, context)
        # After the cooldown one attempt is allowed: if it works, it closes; if not, it opens again.
        if (self.consecutive_failures >= self.circuit_breaker_threshold
                and self._clock() - self._opened_at < self.circuit_cooldown_s):
            raise BackendCircuitOpenError(
                self.consecutive_failures, self.circuit_breaker_threshold
            )

        sem = self._semaphore
        if sem is None:
            sem = self._semaphore = asyncio.Semaphore(self.max_concurrent_notebooks)

        started = time.perf_counter()
        # Account rotation: if one account is exhausted, try the next one.
        auth_count = len(self._auth_files) if self._auth_files else 1
        last_exc = None
        for _acct in range(auth_count):
            self._current_auth_idx = _acct
            try:
                async with sem:
                    result = await self._research_locked(req, started)
                self.consecutive_failures = 0
                return result
            except BackendRateLimitError as exc:
                last_exc = exc
                if _acct < auth_count - 1:
                    continue
                raise
            except _TRANSIENT as exc:
                self.consecutive_failures += 1
                self._opened_at = self._clock()
                raise
            except Exception:
                raise
        if last_exc is not None:
            raise last_exc
        raise BackendRateLimitError("Todas las cuentas de NotebookLM agotadas")

    async def _research_locked(
        self, req: ResearchRequest, started: float
    ) -> ResearchResult:
        """Body of research with the semaphore already taken.

        On a failure with the notebook already created: best-effort delete so as not
        to leave orphans (spec: "cleanup on failure"); if the cleanup fails, it stays
        in ``_pending`` so that ``cleanup()`` picks it up.
        """
        target = req.concept_id
        uploaded: list[Source] = []
        failed: list[dict[str, Any]] = []
        answers: list[ResearchAnswer] = []
        notebook_deleted = False

        async with self._client_context() as client:
            # Reuse: if there is already a live notebook for this concept, reuse it
            # instead of creating a new one.
            reused_id = self._load_notebook_id(req.concept_id)
            created_new = False
            notebook_id = None
            if reused_id:
                try:
                    await asyncio.wait_for(
                        client.notebooks.get(reused_id), timeout=10.0
                    )
                    notebook_id = reused_id
                except Exception:  # noqa: BLE001 - notebook muerto o inaccesible
                    reused_id = None
                    self._delete_notebook_id_file(req.concept_id)

            if notebook_id is None:
                # Limit guard: do not create one if the account is close to its cap.
                try:
                    notebooks = await asyncio.wait_for(
                        client.notebooks.list(), timeout=10.0
                    )
                    if isinstance(notebooks, (list, tuple)):
                        count = len(notebooks)
                    else:
                        count = len(getattr(notebooks, "notebooks", []) or [])
                except Exception:  # noqa: BLE001 - si no se puede contar, seguir
                    count = 0
                if count >= 90:
                    raise BackendRateLimitError(
                        f"cupo de notebooks casi lleno ({count}/100); "
                        "limpiar huerfanos antes de seguir"
                    )
                notebook_id = await self._retry_op(
                    "create_notebook",
                    target,
                    lambda: self._create_notebook(client, req),
                )
                created_new = True
                self._track(notebook_id, req.concept_id)
            else:
                self._track(notebook_id, req.concept_id)

            try:
                if created_new:
                    uploaded, failed = await self._upload_sources(
                        client, notebook_id, req
                    )
                    await self._discover_sources(client, notebook_id, req, uploaded)
                    # Persist notebook_id only after the sources are uploaded, so that a
                    # retry can reuse it with its sources ready.
                    self._save_notebook_id(req.concept_id, notebook_id)
                else:
                    # Reused: sources already uploaded in the previous run.
                    uploaded = await self._list_sources(client, notebook_id)
                    failed = []

                if not uploaded:
                    raise BackendError(f"sin fuentes para '{req.title}': no se pregunta a un notebook vacio")
                seen_source_ids: set[str] = {s.source_id for s in uploaded}
                for question in req.questions:
                    answer, ref_ids = await self._retry_op(
                        f"research:{question.qid}",
                        target,
                        lambda q=question: self._ask(
                            client, notebook_id, q, req
                        ),
                    )
                    answers.append(answer)
                    for sid in ref_ids:
                        if not sid or sid in seen_source_ids:
                            continue
                        seen_source_ids.add(sid)
                        try:
                            src = await asyncio.wait_for(
                                client.sources.get(notebook_id, sid), timeout=10.0
                            )
                            uploaded.append(
                                Source(
                                    source_id=str(src.id),
                                    url=src.url,
                                    title=str(src.title) if src.title else sid,
                                    kind="url",
                                )
                            )
                        except Exception:  # noqa: BLE001
                            uploaded.append(
                                Source(source_id=sid, url=None, title=sid, kind="url")
                            )

                if req.delete_notebook_after:
                    try:
                        await self._delete_notebook(client, notebook_id)
                        notebook_deleted = True
                        self._untrack(notebook_id)
                        self._delete_notebook_id_file(req.concept_id)
                    except BackendError:
                        notebook_deleted = False
            except BackendError:
                # Failure after creation: best-effort cleanup only if it was created in
                # this run (if it was reused, it is kept alive for a retry).
                if created_new:
                    try:
                        await self._delete_notebook(client, notebook_id)
                        self._untrack(notebook_id)
                        self._delete_notebook_id_file(req.concept_id)
                    except BackendError:
                        pass
                raise

        coverage = estimate_coverage(answers, len(req.questions))
        return ResearchResult(
            concept_id=req.concept_id,
            notebook_id=None if notebook_deleted else notebook_id,
            answers=answers,
            sources=uploaded,
            failed_sources=failed,
            coverage=coverage,
            low_coverage=bool(req.questions) and coverage < req.coverage_threshold,
            low_sources=len(uploaded) < req.min_sources,
            duration_ms=int((time.perf_counter() - started) * 1000),
            backend_provider=self.provider,
            researched_at=now_iso(),
        )

    def _client_context(self) -> Any:
        """Context manager of the notebooklm client (with auth configured).

        Supports account rotation: uses the current auth file.
        """
        if self._auth_files and self._current_auth_idx < len(self._auth_files):
            return self._nlm.NotebookLMClient.from_storage(
                path=str(self._auth_files[self._current_auth_idx])
            )
        return self._nlm.NotebookLMClient.from_storage()

    async def _create_notebook(self, client: Any, req: ResearchRequest) -> str:
        title = req.notebook_title or req.title
        try:
            nb = await asyncio.wait_for(
                client.notebooks.create(title),
                timeout=self.timeouts["create_notebook"],
            )
        except asyncio.TimeoutError:
            raise BackendTimeout("create_notebook", req.concept_id) from None
        except BaseException as exc:
            raise _map_library_error(exc, "create_notebook", req.concept_id) from exc
        notebook_id = str(nb.id)
        self._register(notebook_id, req.concept_id)
        return notebook_id

    async def _upload_sources(
        self, client: Any, notebook_id: str, req: ResearchRequest
    ) -> tuple[list[Source], list[dict[str, Any]]]:
        """Uploads sources (best effort per source, according to the spec).

        A source that fails (e.g. a seed that times out) is recorded in ``failed``
        and does not stop the rest. The final source_ids are the ones NotebookLM
        assigns: that way they match those of the chat references (direct
        traceability claim -> source_id).
        """
        uploaded: list[Source] = []
        failed: list[dict[str, Any]] = []
        for src in req.sources:
            try:
                lm_source = await self._retry_op(
                    f"add_source:{src.source_id}",
                    notebook_id,
                    lambda s=src: self._add_one_source(client, notebook_id, s),
                )
            except BackendError as exc:
                failed.append(
                    {"source_id": src.source_id, "url": src.url, "error": str(exc)}
                )
                continue
            uploaded.append(lm_source)
        return uploaded, failed

    async def _list_sources(self, client: Any, notebook_id: str) -> list[Source]:
        """Usable sources that are already in the notebook, with NotebookLM's ids."""
        try:
            rows = await asyncio.wait_for(client.sources.list(notebook_id), timeout=self.timeouts["add_source"])
        except asyncio.TimeoutError:
            raise BackendTimeout("list_sources", notebook_id) from None
        except Exception as exc:
            raise _map_library_error(exc, "list_sources", notebook_id) from exc
        return [Source(source_id=str(r.id), url=r.url, title=str(r.title or r.url or r.id), retrieved_at=now_iso())
                for r in rows if not getattr(r, "is_error", False)]

    async def _discover_sources(
        self, client: Any, notebook_id: str, req: ResearchRequest, uploaded: list[Source]
    ) -> None:
        """Searches the web and imports sources until there is material and trusted support.

        A second search, aimed at the area's domains, only runs if the first one
        did not bring at least two sources of level 1 or 2.
        """
        def needs_more_sources() -> bool:
            trusted_count = sum(1 for s in uploaded if classify_source(s, req.preferred_domains).level <= 2)
            return len(uploaded) < req.min_sources or trusted_count < MIN_TRUSTED

        topic = f"{req.title} ({req.area})"
        queries = [f"{topic}: {', '.join(req.key_ideas[:4])}" if req.key_ideas else topic,
                   f"documentacion oficial de {req.title} {' '.join(req.preferred_domains[:4])}".strip()]
        for query in queries:
            if not needs_more_sources():
                return
            new_sources = await self._retry_op(
                "discover", req.concept_id, lambda q=query: self._search_and_import(client, notebook_id, q, req, uploaded))
            already_known = {s.source_id for s in uploaded}
            uploaded.extend(classify_source(s, req.preferred_domains) for s in new_sources if s.source_id not in already_known)
            if len(uploaded) >= MIN_TRUSTED and sum(1 for s in uploaded if s.level <= 2) >= MIN_TRUSTED:
                return

    async def _search_and_import(
        self, client: Any, notebook_id: str, query: str, req: ResearchRequest, uploaded: list[Source]
    ) -> list[Source]:
        timeout = self.timeouts["discover"]
        try:
            task = await asyncio.wait_for(client.research.start(notebook_id, query, source="web", mode="fast"), timeout)
            found = await client.research.wait_for_completion(notebook_id, task_id=task.task_id, timeout=timeout)
            already_known = {s.url for s in uploaded}
            candidates = [f for f in found.sources if getattr(f, "url", None) and f.url not in already_known]
            candidates.sort(key=lambda f: classify_source(Source(source_id=f.url, url=f.url), req.preferred_domains).level)
            if not candidates:
                return []
            await asyncio.wait_for(
                client.research.import_sources(notebook_id, task.task_id, candidates[:MAX_DISCOVERED]), timeout)
            listed_sources = await self._list_sources(client, notebook_id)
            new_sources = [s for s in listed_sources if s.source_id not in {u.source_id for u in uploaded}]
            try:
                await client.sources.wait_for_sources(notebook_id, [s.source_id for s in new_sources], timeout=timeout)
            except Exception:  # noqa: BLE001 - alguna no se pudo procesar: se usan las que si
                listed_sources = await self._list_sources(client, notebook_id)
                new_sources = [s for s in listed_sources if s.source_id not in {u.source_id for u in uploaded}]
            return new_sources
        except asyncio.TimeoutError:
            raise BackendTimeout("discover", req.concept_id) from None
        except BackendError:
            raise
        except Exception as exc:
            raise _map_library_error(exc, "discover", req.concept_id) from exc

    async def _add_one_source(
        self, client: Any, notebook_id: str, src: Source
    ) -> Source:
        """Uploads a source; for kind='file', the path lives in Source.url."""
        timeout = self.timeouts["add_source"]
        payload_key = src.source_id
        try:
            if src.kind == "url":
                if not src.url:
                    raise BackendNotFoundError(
                        f"fuente url sin URL: {src.source_id}"
                    )
                res = await asyncio.wait_for(
                    client.sources.add_url(notebook_id, src.url, title=src.title),
                    timeout=timeout,
                )
            elif src.kind == "text":
                text = src.snippet if src.snippet else (src.title or src.source_id)
                res = await asyncio.wait_for(
                    client.sources.add_text(
                        notebook_id, src.title or "fuente", text
                    ),
                    timeout=timeout,
                )
            else:  # file
                path = src.url or src.source_id
                res = await asyncio.wait_for(
                    client.sources.add_file(notebook_id, Path(path)),
                    timeout=timeout,
                )
        except asyncio.TimeoutError:
            raise BackendTimeout("add_source", payload_key) from None
        except BackendError:
            raise
        except BaseException as exc:
            raise _map_library_error(exc, "add_source", payload_key) from exc

        if res is None:
            raise BackendNotFoundError(
                f"add_source no devolvio fuente para {payload_key}"
            )
        return Source(
            source_id=str(res.id),
            url=src.url if src.kind == "url" else getattr(res, "url", None),
            title=str(res.title) if getattr(res, "title", None) else src.title,
            snippet=src.snippet,
            kind=src.kind,
            preferred=src.preferred,
            seed=src.seed,
        )

    async def _ask(
        self,
        client: Any,
        notebook_id: str,
        question: ResearchQuestion,
        req: ResearchRequest,
    ) -> tuple[ResearchAnswer, list[str]]:
        try:
            res = await asyncio.wait_for(
                client.chat.ask(notebook_id, _user_text(question, req)),
                timeout=self.timeouts["research"],
            )
        except asyncio.TimeoutError:
            raise BackendTimeout("research", notebook_id) from None
        except BackendError:
            raise
        except BaseException as exc:
            raise _map_library_error(exc, "research", notebook_id) from exc

        answer_md = str(getattr(res, "answer", "") or "")
        refs = getattr(res, "references", None) or []
        ref_ids = [str(getattr(r, "source_id", "") or "") for r in refs]
        ref_ids = [sid for sid in ref_ids if sid]
        return ResearchAnswer(
            qid=question.qid,
            group=question.group,
            answer_md=answer_md,
            claims=self._claims_from_references(res, answer_md),
        ), ref_ids

    @staticmethod
    def _claims_from_references(ask_result: Any, answer_md: str) -> list[Claim]:
        """Traceability claim -> source_id from ChatReference.

        Without references => one ``unverified`` claim with the beginning of the
        answer (it warns, it does not make up a source).
        """
        refs = getattr(ask_result, "references", None) or []
        claims: list[Claim] = []
        for ref in refs:
            cited = str(getattr(ref, "cited_text", "") or "")
            sid = str(getattr(ref, "source_id", "") or "")
            if not cited and not sid:
                continue
            text = cited or (answer_md[:200] if answer_md else "")
            claims.append(_claim(text, [sid] if sid else []))
        if not claims and answer_md.strip():
            claims.append(_claim(answer_md.strip().splitlines()[0][:200], []))
        return claims

    async def _delete_notebook(self, client: Any, notebook_id: str) -> None:
        """Deletes the notebook. Idempotent: NotFound is tolerated (spec)."""
        try:
            await asyncio.wait_for(
                client.notebooks.delete(notebook_id),
                timeout=self.timeouts["delete"],
            )
        except asyncio.TimeoutError:
            raise BackendTimeout("delete", notebook_id) from None
        except BaseException as exc:
            if isinstance(exc, BackendError):
                raise
            mapped = _map_library_error(exc, "delete", notebook_id)
            if isinstance(mapped, BackendNotFoundError):
                return  # it no longer exists: delete is idempotent
            raise mapped from exc

    async def delete(self, notebook_id: str) -> None:
        """Deletes a notebook by id. Idempotent (tolerates NotFound).

        Public method expected by runner.py and other external callers.
        """
        async with self._client_context() as client:
            await self._delete_notebook(client, notebook_id)
        self._untrack(notebook_id)

    async def cleanup(self) -> None:
        """Deletes notebooks pending deletion (best effort, idempotent).

        If any stays pending (timeout/network), it is retried in a later
        ``cleanup()``; a notebook that was already deleted does not fail (idempotent).
        """
        self.last_cleanup = []
        if not self._pending:
            return
        try:
            async with self._client_context() as client:
                for notebook_id in list(self._pending):
                    try:
                        await self._delete_notebook(client, notebook_id)
                    except BackendError:
                        continue  # best effort: continue with the rest
                    self.last_cleanup.append(notebook_id)
                    self._untrack(notebook_id)
        except BackendError:
            return  # no auth/session: it stays pending for a later cleanup

    # -- Retry with exponential backoff (transient errors only) --------------

    async def _retry_op(
        self,
        op: str,
        target: str,
        fn: Callable[[], Any],
        *,
        retryable: tuple[type[BaseException], ...] = _TRANSIENT,
    ) -> Any:
        """Runs ``fn`` retrying only retryable errors.

        Exponential backoff [2, 4, 8] (config pacing.backoff_seconds).
        Permanent errors (auth / not found / config) propagate on the first
        attempt: retrying them is useless hammering.
        """
        last_exc: BaseException | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return await fn()
            except BaseException as exc:  # noqa: BLE001 - se filtra aca abajo
                # Ctrl-C and other BaseException pass through untouched.
                if not isinstance(exc, Exception):
                    raise
                if not isinstance(exc, retryable):
                    raise
                last_exc = exc
                if attempt >= self.max_retries:
                    break
                idx = min(attempt - 1, len(self.backoff_seconds) - 1)
                delay = self.backoff_seconds[idx]
                if self.on_attempt is not None:
                    self.on_attempt(op, attempt, exc)
                await self._sleep(delay)
        assert last_exc is not None
        raise last_exc

    # -- Bookkeeping -------------------------------------------------------------

    def _track(self, notebook_id: str, concept_id: str) -> None:
        self._pending[notebook_id] = concept_id

    def _untrack(self, notebook_id: str) -> None:
        self._pending.pop(notebook_id, None)

    def _register(self, notebook_id: str, concept_id: str) -> None:
        """Records the notebook in workdir/notebooks.json (Layer 3 reconciliation)."""
        try:
            state.register_notebook(notebook_id, concept_id, workdir=self.workdir)
        except OSError:
            pass  # best effort: the record exists to reconcile orphans

    # -- Persistence of notebook_id for reuse --------------------------------

    def _notebook_id_path(self, concept_id: str) -> Path:
        return pipeline_dir(concept_id, self.workdir) / "notebook_id.txt"

    def _save_notebook_id(self, concept_id: str, notebook_id: str) -> None:
        try:
            p = self._notebook_id_path(concept_id)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(notebook_id, encoding="utf-8")
        except OSError:
            pass  # best-effort

    def _load_notebook_id(self, concept_id: str) -> str | None:
        p = self._notebook_id_path(concept_id)
        if not p.is_file():
            return None
        try:
            val = p.read_text(encoding="utf-8").strip()
            return val or None
        except OSError:
            return None

    def _delete_notebook_id_file(self, concept_id: str) -> None:
        p = self._notebook_id_path(concept_id)
        try:
            if p.exists():
                p.unlink()
        except OSError:
            pass

    async def reconcile_orphans(self) -> list[str]:
        """Deletes orphan notebooks of previous runs (best effort).

        Uses state.reconcile_orphan_notebooks to detect them and deletes them from
        NotebookLM. Returns the list of deleted ids.
        """
        deleted: list[str] = []
        try:
            orphans = state.reconcile_orphan_notebooks(
                workdir=self.workdir, config=None, delete=False
            )
        except Exception:  # noqa: BLE001
            return deleted
        if not orphans:
            return deleted
        try:
            async with self._client_context() as client:
                for nid in orphans:
                    try:
                        await self._delete_notebook(client, nid)
                        deleted.append(nid)
                    except BackendError:
                        continue
        except BackendError:
            return deleted
        try:
            state.reconcile_orphan_notebooks(
                workdir=self.workdir, config=None, delete=True
            )
        except Exception:  # noqa: BLE001
            pass
        return deleted


# ---------------------------------------------------------------------------
# Persistence in .pipeline/ (sources.json, raw_research.json)
# ---------------------------------------------------------------------------



