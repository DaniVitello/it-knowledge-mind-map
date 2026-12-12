# PROJECT_STATE_v2 — IT Knowledge Map v2

> Estado compartido entre sesiones. **Leer esto primero.** El plan vive en disco, no en la memoria del chat.

**Proyecto:** `C:\Users\DGVit\Proyectos\IT Career\ikm\`
**Rama actual:** `v2/L10-frontend` (frontend navegable + base de release).
**Servidor OpenCode (laptop 1):** `http://192.168.0.107:26826` · Basic `opencode:<password>` (password en `C:\Users\DGVit\Proyectos\run_opencode*.bat`, NUNCA en chat/docs).
**Sitio navegable (dev, laptop 1):** `http://192.168.0.107:5173/` · backend chat stub `127.0.0.1:8000`.

---

## Capa en curso

**L10b — Grafo 3D + puente chat↔grafo + dedup: IMPLEMENTADA Y VERIFICADA.** Encima de L10 (frontend navegable + chat cliente). El grafo ahora es 3D (client-side), el chat activa relaciones en el grafo, y las conexiones duplicadas se canonicalizaron (913→472). **L10c (corrección):** el 2D ahora es como el graph view de Obsidian (layout de fuerzas en vivo + jerarquía por grado + nodos arrastrables). Pendiente de confirmación del usuario para publicar.

## Qué está hecho

- **L0 — Contratos (completa).** `ikm/contracts/` + 23 JSON Schema + 38 TS generados. **Fix L10:** los TS ahora importan los tipos que referencian (`generate.py`, DR-L10-04) — antes no compilaban como módulos.
- **L1 — Inventario y parseo (completa).** `content/inventory.py` (C0), `parse.py` (C1). 255 notas, 10 secciones, vault intacto.
- **L2–L4 — Identidad, grafo, relaciones, gate, derivados, release (plano de contenido C2–C9).** Implementado por OpenCode (sin commitear hasta esta sesión). **Base L10:** release ahora autocontenido y verificado (ver abajo).
- **L10 — Frontend (completa, verificada).** `ikm/web/`:
  - Stack: React 18 + Vite 5 + TS strict + Tailwind (tokens dark-first) + React Router 6 + TanStack Query 5 + Framer Motion.
  - Vistas: Home, KB por área, ficha de concepto (10 secciones + marcas + relaciones quoted), grafo 2D canvas (selección/vecindad/camino BFS/filtro por área/teclado), chat cliente (estados + procedencia), Journey/Tours/Privacy/NotFound honestos.
  - Capa de datos: cliente del release estático, búsqueda full-text cliente, grafo (BFS/vecinos), ExplorationState en IndexedDB, wikilinks, contratos TS.
  - Command palette Ctrl+K, temas claro/oscuro, responsive, `prefers-reduced-motion`.
  - **52 tests Vitest passing · build verde · JS inicial 120.30 KB gz (< 250 KB, §15.5).**
  - Explicación: `ikm/docs/L10_frontend_explicacion.md` (+ copia en `OneDrive\Escritorio`). Decisiones: `ikm/docs/decisions/DR-L10-frontend.md`.
- **L10b — Grafo 3D, chat↔grafo, dedup, motion (completa, verificada).**
  - L-data: dedup de relaciones recíprocas por par no ordenado (`content/relations.py::colapsar_reciprocas`), conserva tipo tipado y explicación quoted. 913 aristas dirigidas → 472 únicas. 7 tests.
  - L-3d: grafo 3D Three.js vanilla + d3-force-3d client-side (`src/components/Graph3D.tsx`, `src/lib/forceLayout.ts`). InstancedMesh + CSS2D labels + bloom neón. Lazy (~140 KB gz). Toggle 2D/3D por URL. Modos: selección, vecindad, camino encuadrado, multi-área. Auto-rotación idle.
  - L-chat-graph: puente chat↔grafo (`src/lib/chatBridge.ts`): entity linking contra el release → acción de grafo. Vista split en /chat; "Frontend y Backend" resalta esas conexiones. Funciona con backend stub. 9 tests.
  - L-ui: count-up en métricas, aurora en hero, auto-rotación idle. Todo con prefers-reduced-motion.
  - Explicación: `ikm/docs/L10b_grafo3d_chat_explicacion.md` (+ copia en Escritorio). Decisiones: `ikm/docs/decisions/DR-L10b-grafo3d-chat.md`.
- **L10c — Grafo 2D como Obsidian (corrección, verificada).** `GraphCanvas.tsx` reescrito: layout de fuerzas d3-force 2D en vivo (reutiliza d3-force-3d), jerarquía por grado (`nodeR=3+sqrt(grado)*2.8`), nodos arrastrables (fx/fy + reheat), foco al hover/selección, labels con text-fade por zoom, sin halos de área. Reemplaza el phyllotaxis fijo. Modos L10b siguen funcionando. DR-L10c + §9 en el doc L10b.
- **L10d — Jerarquía por área: cada área con su cabeza (corrección, verificada).** `computeHeads` (forceLayout.ts) elige la cabeza de cada área = mayor grado (data-driven, sin inventar nodos/relaciones). Cabeza fija en el centroide, miembros orbitándola (gravedad 0.25, links débiles 0.06), cabezas realzadas (radio ×2.1+10 en 3D, anillo en 2D, label fijo bold accent, cabeza global en accent). Spokes visibles, inter-área tenues. 2D y 3D. 6 tests nuevos (58 total). DR-L10d + §10 en el doc L10b.
- **L11 — Modo Obsidian: mind-map del vault con raíz y color editable (verificada).** Segundo modo de vista (toggle Obsidian/Mapa, `?mode=obsidian`). `buildObsidianGraph` (obsidianGraph.ts) replica la jerarquía del vault IT-Mind-Map: raíz "Mercado IT" (grado ~265, gigante al centro) + 10 cabezas de área (nombre del área, medianas) + 255 conceptos hoja + enlaces jerárquicos (raíz→área, raíz→concepto, área→concepto) + 472 relaciones reales = 266 nodos / 992 enlaces (520 de jerarquía del vault + 472 relaciones reales: los 992 son aristas, no relaciones). Color uniforme editable (obsidianColors.ts + ObsidianColors.tsx, global + por área, localStorage). 2D replica la imagen de referencia; 3D con bloom reducido. Modo mapa L10d intacto. 6 tests nuevos (74 en el frontend hoy). DR-L11 + §11 en el doc L10b.

## Base de release corregida en L10 (100% reutilizable)

El release estaba incompleto (C9 solo escribía manifest). Se corrigió el plano de contenido:
- `content/package.py`: C9 escribe cada payload atómico + verifica hash contra disco (fail-closed).
- `content/release_files.py`: arma release.json, areas.json, graph.json, concepts/<uid>.json, relations.json, client-index.json, chunks.json, graph-positions.json.
- `content/areas_catalog.py`: áreas reales (uid=slug, orden, color_token).
- `content/derivados.py`: layout phyllotaxis por área (determinista, legible).
- `content/release_build.py`: encadena C0–C9 con área real y slug canónico.

**Release vigente `2026-11-19-95e94e92` (post-dedup L-data): 255 conceptos · 472 relaciones únicas (todas quoted) · 2295 chunks · 10 áreas · archivos verificados.** Idempotente. Gate C7 PASSED, vault intacto. (El release L10 previo `77912eef` tenía 913 aristas dirigidas con reciprocidad duplicada.)

## Datos del vault (relevamiento)

- 266 `.md`: 255 conceptos + 11 índices (excluidos). 255 notas con las 10 secciones.
- 913 links dirigidos en `Relacionados` (cada relación aparece en ambas fichas) → 472 pares únicos tras dedup. Todas con explicación quoted; 14 tipificadas.
- 37 marcas de verificación. Títulos duplicados reales (p.ej. "HTTP" en backend y networking, "routing" ×3) — el grafo los distingue por uid/área.

## Qué falta (orden de entregas, Apéndice A)

1. **Confirmar L10 con el usuario** y publicar el release (C7 gate + revisión humana del diff → `releases/`, L11).
2. **Entrega 2 — Journey (C5/C6):** curar registros del material crudo (`OneDrive\Escritorio/IT Career - Documentacion del dia` + `docs/`). El autor aprueba; el pipeline no escribe Journey solo. Vistas frontend ya listas (estado honesto con 0 registros).
3. **Entrega 3 — Chat con LLM real:** el backend actual es stub (echo). Falta auth, limits, retrieval (BM25 ya funcional), verify, adaptador Groq, orquestador. El cliente frontend ya parsea la forma real (`blocks`+`basis`) y etiqueta procedencia.
4. **Entrega 4 — Eval/CI/operación (L11):** reglas duras 100%, recall@8, publicación tras revisión humana.
5. **Diferidos por condición:** tours guiados, embeddings (el grafo 3D de §15.3 ya está implementado en L10b).

## Cómo reanudar (checklist)

1. Cargar skills `opencode-remote` + `it-career-pipeline` (+ `.opencode/skills/ikm-v2-layer-coder` del proyecto).
2. Verificar `GET /api/info` (password desde los launchers locales).
3. Leer `ikm/PROJECT_STATE_v2.md` (este archivo) + la explicación de la capa anterior.
4. Frontend: `cd ikm/web; npm run sync:release; npm run dev` (dev server en 0.0.0.0:5173). Tests: `npm test`. Build: `npm run build`.
5. Release: `py -m ikm.content.cli release build` (PYTHONPATH=raíz del proyecto). Regenerar TS: `py ikm/_regen_ts.py`.
6. Backend chat (opcional): `py -m uvicorn ikm.api.main:app --port 8000`.
7. **No avanzar de capa sin confirmar con el usuario.**

## Reglas operativas (recordatorio)

- Vault `IT-Mind-Map/` solo lectura. No modificar código v1 (`it-concept-map/`) sin orden.
- Git: commit local por capa; **push solo con confirmación del usuario** (dry-run primero).
- HTTP API de OpenCode, no CLI/TUI (0 tokens). Hermes genera el código; la API lo escribe en laptop 1.
- Windows: `;` no `&&`; `py` no `python`; venv `.venv/Scripts/python.exe` si existe; URL-encode completo del path.
- El output de `/api/shell` es UTF-8 (`errors='replace'`); si sale mojibake CJK, re-codificar a UTF-16LE.
- Procesos largos: detach con `Start-Process` + PID file + log; matar instancias previas antes de relanzar.

## Nota de atribución

El plano de contenido C2–C9 y el plano de servicio `api/`/`eval/` fueron implementados por OpenCode en sesiones previas (estaban sin commitear). Esta sesión (Hermes) implementó **L10 frontend**, la **base de release** (C9 autocontenido, áreas, layout, imports TS) y **L10b** (dedup de relaciones, grafo 3D client-side, puente chat↔grafo, motion), y commiteó el conjunto v2 funcional en `v2/L10-frontend` para preservarlo. Sin push.

## Deploy público (Vercel) — canal vigente
- Sitio: https://it-knowledge-map-v2.vercel.app (front + chat).
- Proyecto `it-knowledge-map-v2` (team hobby). Functions: `ikm/web/api/chat.ts`, `ikm/web/api/health.ts`; rewrites SPA en `ikm/web/vercel.json`.
- Deploy: ver `ikm/HANDOFF.md` §"Deploy a Vercel" (temp fuera del repo git + `vercel --prod` por restricción del plan Hobby).
- API alternativa: Render (`render.yaml`, servicio `ikm-api`).
- Tests frontend 74/74. JS inicial ~131.5 KB gz (< 250 KB), chunk 3D lazy ~131.6 KB gz.

## Hardening pass — HANDOFF_coding_agent.md (2026-12-07)

- Rama `v2/handoff-hardening` creada desde `main`. **Sin commit ni push** (spec §6: solo si el usuario lo pide). Vault `IT-Mind-Map/` intacto (fuera de `git status`).
- **P0:** PYEOF eliminado (cli + config.example); fixture vault restaurada en `ikm/fixtures/vault/` (opción A, asserts intactos); `render_p1` interpola el contexto; `procesar_consulta` libera concurrencia/reserva en `finally` (+ rollback en `verificar_limites_baratos`).
- **P1:** verifier carga relation/record uids reales y sin remove-while-iterating; `X-Forwarded-For` solo con `IKM_TRUST_PROXY=1` (seteado en `render.yaml`); pending OIDC con TTL 600s podado en cada acceso; stub renombrado `verificar_id_token_SOLO_TESTS`; v1 `cli.py validate` corregido y `exe/*` con guarda DEPRECATED.
- **P2:** job CI `test-v2` (backend + import smoke + frontend); budget con `provider_tokens_per_minute`/`global_tokens_per_day` explícitos y TPM por tokens reales; manifest con `content_hash`; chunking por spans del texto original + aceptación de modelos Pydantic; BM25 reutiliza `lexical-index.json` si el release lo trae (fallback en memoria construido una vez); golden set `ikm/eval/chat.yml` (12 casos) + `run_golden_set.py` — reglas duras 12/12 sobre el release vigente, recall N/A (sin ids inventados).
- **Verificación:** backend 124 passed (base 99 + 25 nuevos), frontend 65 tests + build OK, v1 `test_imports` 3 passed.
- **Pendientes/notas:** (1) commitear a decisión del usuario; (2) el próximo release build recoge chunking nuevo + `content_hash`, y debería decidir si shippea `lexical-index.json` en payloads (hoy solo va a `workdir/derivados/`); (3) `clasificar_alcance` matchea términos por substring: "ganó"→`gano` contiene `go` y clasifica in-topic (hallazgo del golden set, no corregido: fuera del scope del paso 15); (4) defaults de budget son estimaciones a calibrar con el plan real del proveedor.
- **Commit del hardening:** `9452640` en `v2/handoff-hardening` (sin push), a pedido del usuario.

## Lote C1–C6 — HANDOFF responsabilidades (2026-12-07)

Rama `v2/c1-c6-fixes` desde `v2/handoff-hardening`. Sin commit todavía (charter A.4: solo si lo ordena el usuario).
- **C1:** labels de relación alineados al enum del contrato (`Record<RelationType,string>` en `format.ts`; fuera `builds_on/part_of/...` inventados).
- **C2:** hooks del release con `staleTime/gcTime: Infinity` declarados en `lib/release.tsx` (el default global de `main.tsx` ya existía; ahora es explícito por hook). Test de remontado sin refetch.
- **C3:** `clasificar_alcance` por word boundaries (`_contiene_termino`): "ganó" ya no cuenta como "go". Tests en `test_chat.py`.
- **C4:** docs `v2_13/16/17/19/20/21/26` actualizados (PYEOF, contexto, leak, verifier, budget, XFF/TTL, suite verde). Queda una mención stale fuera de la lista C4: `v2_12_c9_package_release.md:326` (PYEOF).
- **C5:** `JourneyRecordView` renderiza un registro desde `journey/records.json` cuando existe (título, kind, período+basis, descripción, decisiones, resultados, herramientas, evidencia placeholder, links a conceptos); ausente → estado vacío honesto. Índice de registros en `/journey` cuando hay. Fixture + tests en `src/test/`.
- **C6:** auditoría a11y — foco visible en el textarea del chat (`focus-within`), `aria-label` en el toggle 2D/3D, íconos decorativos `aria-hidden`, y `--c-faint` corregido a AA en ambos temas (era 4.34/3.03:1 sobre raised; ahora ≥5.1:1, con test de contraste).
- **C7 (Playwright): NO ejecutado** — requiere aprobación explícita (charter A.3). Propuesta en el reporte de la sesión.
- **Verificación:** backend 127 passed · frontend 71 passed + build OK · golden set 12/12 reglas duras.

## Motion GSAP + Lenis — adaptación REA (2026-12-12)

Rama `v2/motion-gsap-lenis` desde `main`. Sin commit ni push todavía (solo si el usuario lo pide). Detalle completo en `ikm/docs/motion-gsap-lenis.md`.

- **REA re-ejecutado** con `capture_browser_scenario` sobre pagxstudio.com (`ev_e8299bb2…`) y fibery.com (`ev_9b5fc99c…`, cobertura de red incompleta tras req-190); implementación desde las skills destiladas, knobs re-derivados para ikm.
- **Sistema nuevo** en `web/src/lib/motion/` (`gates.ts`, `initScrollMotion.ts`, `canvasEngine.ts`) + hook `useScrollMotion`: gates de capacidad (`data-tier` pre-paint en `index.html`, reduced-motion hard-off, puntero fino para magnético/Lenis), `gsap.context` por ruta con `ctx.revert()` al desmontar, imports dinámicos (GSAP/ScrollTrigger/SplitText/Lenis fuera del bundle inicial).
- **Página ejemplo** `/motion-example` (lazy, fuera del Shell): hero con canvas generativo (tokens en runtime, DPR≤2, pausa off-screen), split enmascarado, CTA magnético, stagger, comparador `--split` con ARIA/teclado, scrub parallax y panel de gates en vivo.
- **Landing promovida:** Lenis + canvas + split en H2 + stagger en Mecanismo/Prueba + drift de hero + magnético en CTAs; la escena SVG conserva su CSS por `.is-visible`. Copy y tests de conversión intactos.
- **Shell sin Lenis a propósito** (scroll interno en chat/grafo): se retiene Framer `AnimatePresence`, con exit 0.12s easeIn < enter 0.22s easeOut. Tokens Fibery adaptados: `--shadow-m` único por tema en `.panel`, `--ease-out`, fallback `prefers-reduced-transparency` en paneles y header `.shell-glass`.
- **Verificación:** frontend **105 tests passed** (97 + 5 gates + 2 slider + 1 ejemplo) · build OK, inicial 136.92 KB gz (<250) · smoke Chromium real (REA sobre preview): headings/slider accesibles intactos en `/` y `/motion-example`. Playwright e2e NO ejecutado (charter A.3).
- **Iteración 2 (2026-12-12, feedback del usuario):** comparador y escena de la Landing arrancan con UN solo nodo (TCP); optimizaciones según web.dev/GSAP: rect cacheado en magnético, `ignoreMobileResize`, re-split de SplitText ante resize. Commit `304baad` + commit de iteración 2 en la misma rama, sin push.
- **Iteración 3/4 (fondo de la Landing):** el canvas fijo del intento anterior se veía mal (render 0.65×, líneas uniformes, paneles sin blur). Versión final: SOLO la Landing lleva fondo fijo a pantalla completa con el motor restaurado de `304baad` (DPR completo, fade por distancia), opacidad 40% y blur de paneles intacto; `/motion-example` solo-hero. Aurora restaurada. Pendiente de confirmación visual del usuario.
- **UX mobile del grafo (2026-12-12):** pinch a nivel app en 2D y 3D (`touch-none` + bloqueo de `touchmove`/`gesturestart` del navegador: el zoom ya no pixela); panel de detalle mobile como banda horizontal inferior (máx 42dvh) con relaciones en tira horizontal con snap, en vez del cajón vertical de alto completo; el panel se cierra sin perder el nodo ancla (`panelVisible` separado de `selected`: ✕, fondo y volver de vecindad conservan el resaltado; chip de ancla para reabrir/quitar). Vista anclada (`100dvh` sin scroll de página: body lock + `overscroll-none`, el swipe mueve solo el grafo) y botonera `GraphNav` colapsable («Abrir botonera», cerrada por defecto en mobile). Conteo de la toolbar corregido a datos reales del release (**255 conceptos · 472 relaciones**; antes `view.edges` del modo Obsidian sumaba la jerarquía: 992 aristas rotuladas «relaciones»). Tests de regresión `GraphPage.anchor.test.tsx` + botonera en `graph-nav.test.tsx`. Frontend 108 tests passed + build OK.
- **Unificación motion (2026-12-12):** `/motion-example` BORRADA (ruta, página y test; fuera el enlace del footer). Su `CompareSlider` se mudó a la sección del problema de la Landing reemplazando la escena SVG estática, con conexiones **borde a borde** (puertos en el perímetro: las líneas ya no cruzan etiquetas ni nodos). Todas las entradas Framer del Shell migradas a GSAP (reveals de página + hook `useGsapEntrance` para dinámicos); `framer-motion` desinstalado. Detalle en `ikm/docs/motion-gsap-lenis.md`.
- **Deploy Vercel producción (2026-12-12):** `dpl_4cA4rHjdn816FhPqZSoCrWBxGdJ4` READY desde `b1462de` (copia `git archive` fuera del repo + `vercel --prod`, proyecto `it-knowledge-map-v2` SIN conexión Git: el push no deploya solo). Verificado: `/` 200, `/health` ok (release `2026-11-19-95e94e92`), `/graph` 200. Rama `v2/motion-gsap-lenis` (9 commits) sigue pendiente de push/merge a `main` por el usuario.
- **Migración al team propio (2026-12-12):** proyecto nuevo `it-knowledge-map-v2` (`prj_O2AzaTAGg4f8zhyyLpTByQccZdQq`) en `daniel-german-vitellos-projects`, deployado READY en https://it-knowledge-map-v2-three.vercel.app con `GROQ_API_KEYS` migrada desde las vars locales de la laptop (2 keys únicas; `/health` → `llm_disponible:true`). El proyecto viejo de gojiraf (`prj_YyFaWjdhJJaSswyGioPbUuW6gQaa`) sigue sirviendo https://it-knowledge-map-v2.vercel.app con el mismo commit: el token CLI no puede leer sus env vars ni borrarlo (403, ver HANDOFF). Para liberar la URL limpia: el dueño de gojiraf transfiere el proyecto a `daniel-german-vitellos-projects` desde el dashboard (Settings → Transfer; la aceptación se puede hacer por MCP) o lo borra y se agrega el dominio al proyecto nuevo. Push/merge a `main`: hecho por el usuario (`origin/main` = `b1462de`), queda 1 commit docs en la rama.
