"""Adaptador de NotebookLM (puntos 1.2 y 1.3 del diseno tecnico).

Aislado del backend generico. Importa las clases base y utilidades de backend.py.
"""
from __future__ import annotations

from .backend import *
from .backend import _cfg, _claim, _coerce_request, _to_float, _user_text, _TRANSIENT

from dataclasses import dataclass, field

MIN_TRUSTED = 2      # el validador exige dos fuentes de nivel 1 o 2
MAX_DISCOVERED = 8   # por busqueda


@dataclass
class FakeNotebook:
    """Estado interno de un notebook simulado."""

    notebook_id: str
    concept_id: str
    title: str
    sources: dict[str, Source] = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)
    deleted_at: str | None = None



class FakeBackend:
    """Backend en memoria, determinista: mismas entradas -> mismas salidas.

    - Sin credenciales ni red. Respuesta canned por grupo (a/b/c) o fixture
      opcional ``<fixtures_dir>/<concept_id>.json`` (qid -> answer_md).
    - Registra cada llamada en ``calls`` para assertions de tests
      (``backend.was_called("research")``).
    - ``latency_ms`` simula red para probar timeouts/backoff.
    - Counter secuencial: ids predecibles (fake-nb-1, src-1, ...).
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

        # Subida de fuentes determinista: ids por orden de arrival.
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
        """Elimina un notebook simulado. Idempotente (no falla si no existe)."""
        await self._delay()
        nb = self.notebooks.get(notebook_id)
        if nb is not None:
            nb.deleted_at = now_iso()
        self._record("delete", notebook_id, nb is not None)

    async def cleanup(self) -> None:
        """Marca todos los notebooks activos como eliminados. Idempotente."""
        await self._delay()
        self.last_cleanup = [
            nid for nid, nb in self.notebooks.items() if nb.deleted_at is None
        ]
        for nb in self.notebooks.values():
            if nb.deleted_at is None:
                nb.deleted_at = now_iso()
        self._record("cleanup", len(self.last_cleanup))

    # -- Helpers para tests ---------------------------------------------------

    def was_called(self, method: str) -> bool:
        """True si se registro al menos una llamada al metodo."""
        return any(c.get("method") == method for c in self.calls)

    def calls_of(self, method: str) -> list[dict[str, Any]]:
        """Todas las llamadas registradas a un metodo, en orden."""
        return [c for c in self.calls if c.get("method") == method]

    # -- Internos ---------------------------------------------------------------

    async def _delay(self) -> None:
        if self.latency_ms > 0:
            await asyncio.sleep(self.latency_ms / 1000.0)

    def _record(self, method: str, *args: Any) -> None:
        self.calls.append({"method": method, "args": args, "ts": now_iso()})

    @staticmethod
    def _load_fixtures(fixtures_dir: Path) -> dict[str, dict[str, str]]:
        """Carga ``<concept_id>.json`` -> {qid: answer_md}; tolerante a errores."""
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
        """Respuesta generica determinista (no depende de red ni wall-clock)."""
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
        """Claims deterministas: hasta 2, trazados a las primeras fuentes.

        Sin fuentes => claim ``unverified`` (la sintesis/validacion lo ve).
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
# NotebookLMBackend (adaptador async de notebooklm-py)
# ---------------------------------------------------------------------------



def _notebooklm_module() -> Any:
    """Import perezoso de notebooklm; None si el paquete no esta instalado.

    Perezoso para que FakeBackend y los tests no dependan del paquete real.
    """
    try:
        import notebooklm  # type: ignore[import-not-found]
    except ImportError:
        return None
    return notebooklm



def _map_library_error(exc: BaseException, op: str, target: str) -> BackendError:
    """Mapea excepciones de notebooklm-py a la jerarquia del backend.

    El orden importa: se chequea de la subclase mas especifica a la
    generica (RateLimitError y RPCTimeoutError TAMBIEN son RPCError).
    La causa original se encadena en el call site (raise ... from exc).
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
    """Adaptador real sobre ``NotebookLMClient`` (notebooklm-py, async).

    - Cliente por corrida de ``research`` via ``from_storage()``: usa el
      storage de la libreria o ``auth_file`` (env var NOTEBOOKLM_AUTH_JSON).
    - Timeouts por operacion con ``asyncio.wait_for``.
    - Retry con backoff exponencial solo ante errores transitorios.
    - Circuit breaker: N fallos de red consecutivos => salto rapido.
    - Limpieza del notebook al terminar; ``cleanup()`` retoma pendientes.
    - ``register_notebook`` (state.py) pone el id en workdir/notebooks.json
      para que Capa 3 reconcilie huerfanos.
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

        # Credenciales: auth_file configurado -> env var que lee from_storage().
        # Soporte multi-cuenta: auth_files (lista) o auth_file (unico).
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
        # Auth se pasa via path= en from_storage(), no via env var.
        # NOTEBOOKLM_AUTH_JSON es para JSON inline, no para paths.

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
        """Valida credenciales/config al arrancar (spec: fail-fast).

        Con ``auth_file`` configurado e inexistente falla ANTES de procesar
        conceptos. Con storage default se confia en la libreria: si faltan
        cookies, la primera llamada real dara BackendAuthError.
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
        """Ciclo completo: crear notebook -> fuentes -> preguntas -> limpiar."""
        req = _coerce_request(concept, context)
        # Pasada la espera deja probar una vez: si anda, se cierra; si no, vuelve a cortar.
        if (self.consecutive_failures >= self.circuit_breaker_threshold
                and self._clock() - self._opened_at < self.circuit_cooldown_s):
            raise BackendCircuitOpenError(
                self.consecutive_failures, self.circuit_breaker_threshold
            )

        sem = self._semaphore
        if sem is None:
            sem = self._semaphore = asyncio.Semaphore(self.max_concurrent_notebooks)

        started = time.perf_counter()
        # Rotacion de cuentas: si una cuenta se agota, probar la siguiente.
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
        """Cuerpo de research con el semaforo ya tomado.

        Ante fallo con notebook ya creado: best-effort delete para no dejar
        huerfanos (spec: "limpieza en fallo"); si la limpieza falla, queda
        en ``_pending`` para que ``cleanup()`` lo retome.
        """
        target = req.concept_id
        uploaded: list[Source] = []
        failed: list[dict[str, Any]] = []
        answers: list[ResearchAnswer] = []
        notebook_deleted = False

        async with self._client_context() as client:
            # Reutilizacion: si ya hay un notebook vivo para este concepto,
            # reutilizarlo en vez de crear uno nuevo.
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
                # Guardia de limite: no crear si la cuenta esta cerca del tope.
                try:
                    nbs = await asyncio.wait_for(
                        client.notebooks.list(), timeout=10.0
                    )
                    if isinstance(nbs, (list, tuple)):
                        count = len(nbs)
                    else:
                        count = len(getattr(nbs, "notebooks", []) or [])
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
                    # Persistir notebook_id solo tras subir fuentes OK, para
                    # que un reintento pueda reutilizarlo con fuentes listas.
                    self._save_notebook_id(req.concept_id, notebook_id)
                else:
                    # Reutilizado: fuentes ya subidas en la corrida anterior.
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
                # Fallo post-create: limpieza best-effort solo si fue creado
                # en esta corrida (si fue reutilizado, se deja vivo para retry).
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
        """Context manager del cliente notebooklm (con auth configurada).

        Soporta rotacion de cuentas: usa el auth file actual.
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
        """Sube fuentes (best-effort por fuente, segun spec).

        Una fuente que falla (ej. seed con timeout) se registra en
        ``failed`` y no detiene el resto. Los source_ids finales son los
        que asigna NotebookLM: asi coinciden con los de las referencias
        del chat (trazabilidad directa claim -> source_id).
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
        """Fuentes utilizables que ya estan en el notebook, con los ids de NotebookLM."""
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
        """Busca en la web e importa fuentes hasta tener material y respaldo confiable.

        Una segunda busqueda, orientada a los dominios del area, solo si la
        primera no trajo al menos dos fuentes de nivel 1 o 2.
        """
        def faltan() -> bool:
            confiables = sum(1 for s in uploaded if classify_source(s, req.preferred_domains).level <= 2)
            return len(uploaded) < req.min_sources or confiables < MIN_TRUSTED

        tema = f"{req.title} ({req.area})"
        queries = [f"{tema}: {', '.join(req.key_ideas[:4])}" if req.key_ideas else tema,
                   f"documentacion oficial de {req.title} {' '.join(req.preferred_domains[:4])}".strip()]
        for query in queries:
            if not faltan():
                return
            nuevas = await self._retry_op(
                "discover", req.concept_id, lambda q=query: self._search_and_import(client, notebook_id, q, req, uploaded))
            ya = {s.source_id for s in uploaded}
            uploaded.extend(classify_source(s, req.preferred_domains) for s in nuevas if s.source_id not in ya)
            if len(uploaded) >= MIN_TRUSTED and sum(1 for s in uploaded if s.level <= 2) >= MIN_TRUSTED:
                return

    async def _search_and_import(
        self, client: Any, notebook_id: str, query: str, req: ResearchRequest, uploaded: list[Source]
    ) -> list[Source]:
        timeout = self.timeouts["discover"]
        try:
            task = await asyncio.wait_for(client.research.start(notebook_id, query, source="web", mode="fast"), timeout)
            found = await client.research.wait_for_completion(notebook_id, task_id=task.task_id, timeout=timeout)
            ya = {s.url for s in uploaded}
            hallados = [f for f in found.sources if getattr(f, "url", None) and f.url not in ya]
            hallados.sort(key=lambda f: classify_source(Source(source_id=f.url, url=f.url), req.preferred_domains).level)
            if not hallados:
                return []
            await asyncio.wait_for(
                client.research.import_sources(notebook_id, task.task_id, hallados[:MAX_DISCOVERED]), timeout)
            fuentes = await self._list_sources(client, notebook_id)
            nuevas = [s for s in fuentes if s.source_id not in {u.source_id for u in uploaded}]
            try:
                await client.sources.wait_for_sources(notebook_id, [s.source_id for s in nuevas], timeout=timeout)
            except Exception:  # noqa: BLE001 - alguna no se pudo procesar: se usan las que si
                fuentes = await self._list_sources(client, notebook_id)
                nuevas = [s for s in fuentes if s.source_id not in {u.source_id for u in uploaded}]
            return nuevas
        except asyncio.TimeoutError:
            raise BackendTimeout("discover", req.concept_id) from None
        except BackendError:
            raise
        except Exception as exc:
            raise _map_library_error(exc, "discover", req.concept_id) from exc

    async def _add_one_source(
        self, client: Any, notebook_id: str, src: Source
    ) -> Source:
        """Sube una fuente; para kind='file', el path vive en Source.url."""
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
        """Trazabilidad afirmacion -> source_id a partir de ChatReference.

        Sin referencias => un claim ``unverified`` con el inicio de la
        respuesta (se advierte, no se inventa una fuente).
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
        """Elimina el notebook. Idempotente: NotFound se tolera (spec)."""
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
                return  # ya no existe: delete es idempotente
            raise mapped from exc

    async def delete(self, notebook_id: str) -> None:
        """Elimina un notebook por id. Idempotente (tolera NotFound).

        Metodo publico esperado por runner.py y otros callers externos.
        """
        async with self._client_context() as client:
            await self._delete_notebook(client, notebook_id)
        self._untrack(notebook_id)

    async def cleanup(self) -> None:
        """Elimina notebooks pendientes de borrar (best-effort, idempotente).

        Si alguno queda pendiente (timeout/red), se reintenta en un proximo
        ``cleanup()``; un notebook ya borrado no falla (idempotente).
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
                        continue  # best-effort: sigue con el resto
                    self.last_cleanup.append(notebook_id)
                    self._untrack(notebook_id)
        except BackendError:
            return  # sin auth/sesion: queda pendiente para un proximo cleanup

    # -- Retry con backoff exponencial (solo errores transitorios) -----------

    async def _retry_op(
        self,
        op: str,
        target: str,
        fn: Callable[[], Any],
        *,
        retryable: tuple[type[BaseException], ...] = _TRANSIENT,
    ) -> Any:
        """Ejecuta ``fn`` reintentando solo errores retryable.

        Backoff exponencial [2, 4, 8] (config pacing.backoff_seconds).
        Errores permanentes (auth / not found / config) se propagan al
        primer intento: reintentarlos es hammering inutil.
        """
        last_exc: BaseException | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                return await fn()
            except BaseException as exc:  # noqa: BLE001 - se filtra aca abajo
                # Ctrl-C y otros BaseException salen sin tocar.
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
        """Registra el notebook en workdir/notebooks.json (reconcile Capa 3)."""
        try:
            state.register_notebook(notebook_id, concept_id, workdir=self.workdir)
        except OSError:
            pass  # best-effort: el registro es para reconciliar huerfanos

    # -- Persistencia de notebook_id para reutilizacion ----------------------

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
        """Borra notebooks huerfanos de corridas anteriores (best-effort).

        Usa state.reconcile_orphan_notebooks para detectarlos y los elimina
        de NotebookLM. Devuelve la lista de ids borrados.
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
# Persistencia en .pipeline/ (sources.json, raw_research.json)
# ---------------------------------------------------------------------------



