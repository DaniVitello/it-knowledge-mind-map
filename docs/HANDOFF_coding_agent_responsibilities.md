# HANDOFF 2 — Coding agent charter, next batch and prompt

> Companion to `docs/HANDOFF_coding_agent.md` (the hardening spec, already
> executed). This document defines what the coding agent is responsible for,
> what it must not decide alone, and the next concrete batch of work.
>
> Repository: `C:\Users\DGVit\Proyectos\IT Career` · Windows 11 · PowerShell.

---

## Part A — Charter (what the coding agent actually owns)

### A.1 It owns

- Implementing code changes that are **specified**, with tests.
- Adding regression tests for the bugs it fixes.
- Running the verification commands and reporting real output.
- Updating documentation that its own change invalidated.
- Keeping diffs minimal and consistent with the surrounding code.
- Asking when something is ambiguous instead of guessing.

### A.2 It does not own (human decisions)

| Decision | Owner | Why |
|---|---|---|
| Curating Journey records (dates, decisions, results) | the author | Personal history; the pipeline validates, it must never author it |
| Approving what becomes public | the author | Privacy is a human judgment |
| Typing relations by meaning / approving explanations | the author (or a pilot) | Requires judgment about intent |
| Deployment, domain, billing, secrets | the author | Irreversible, external |
| Declaring a release publishable | the author | The gate blocks, the human approves |

### A.3 The "coding piece" rule (adding anything)

The agent may **propose** additions, but must not add them silently. This
applies to: a new dependency, a new module/package, a new config key, a new
file at the repo root, a new tool in CI.

Before adding anything, it must state:

1. **The problem** it solves (with evidence, not a preference).
2. **Why the existing code cannot do it** (the alternative without the addition).
3. **The cost**: dependency weight, maintenance, security surface, coupling.
4. **The smallest version** of the addition.

Then **wait for explicit approval**. Installing a package, changing
`package.json`/`requirements.txt`, or creating a new top-level module without
approval is out of scope, even if it "seems obviously better".

Allowed without asking: tests, small private helpers inside existing modules,
and doc updates directly caused by the change.

### A.4 It never

- Writes inside `IT-Mind-Map/` or modifies `config.yaml`.
- Weakens or deletes a test to make a suite pass.
- Commits or pushes unless explicitly ordered (then: Spanish message
  `tipo: descripción`, no push without confirmation).
- Refactors unrelated code, renames things, or reformats files.
- Ignores a failing reproduction that contradicts the spec: it stops and
  reports.

---

## Part B — State of the world (verified)

- Hardening pass complete: backend **124 passed** (integration excluded),
  frontend **65 passed**, frontend build OK (initial JS ~120.7 KB gz),
  v1 import tests **3 passed**.
- The navigable site (Entrega 1) is complete: KB, concept pages, 2D/3D graph,
  Obsidian mode, search, command palette, exploration history, chat client.
- The chat backend is real but not production-hardened: auth is optional, the
  LLM prompt now receives context, limits work, sessions are in-memory.

---

## Part C — Next batch (execute in this order)

Read only the files each task names. When done, run the verification commands.

### C1. Align relation type labels with the contract

**Why.** The frontend has a hand-written label map that drifted from the
backend enum: it knows `builds_on`, `part_of`, `contrasts_with`... which the
backend never produces, and misses `depends_on`, `implements`,
`communicates_with`, `complements`, `specializes`, `applied_in`.

**Files.** `ikm/web/src/lib/format.ts` (`relationTypeLabel`),
`ikm/web/src/contracts/RelationType.ts` (generated union).

**Do.** Define the map as `Record<RelationType, string>` so TypeScript fails if
a type is missing or extra. Keep a neutral label for `untyped`. Suggested
labels (Spanish UI): `depends_on: 'Depende de'`, `uses: 'Usa'`,
`implements: 'Implementa'`, `communicates_with: 'Se comunica con'`,
`complements: 'Complementa'`, `prerequisite: 'Prerrequisito'`,
`specializes: 'Especializa'`, `applied_in: 'Se aplica en'`,
`untyped: 'Relación'`.

**Acceptance.** `npm run build` passes (the Record enforces coverage) and
`npm test` passes.

### C2. Honest caching in the release client

**Why.** `release.tsx` says "release immutable → staleTime Infinity, no
refetch", but the queries set no `staleTime` (default 0).

**Files.** `ikm/web/src/lib/release.tsx`.

**Do.** Set `staleTime: Infinity` (and `gcTime` if needed) on the release
queries, or delete the comment. Prefer implementing it: the release is
immutable per deploy.

**Acceptance.** Tests pass; a manual check shows no refetch on window focus.

### C3. Word-boundary scope classification

**Why.** `ikm/api/chat/scope.py` checks terms with `term in pregunta_n`.
"ganó" contains "go", a software term, so an off-topic message is classified
in-topic. The golden set exposed it.

**Files.** `ikm/api/chat/scope.py`, tests in `ikm/tests/test_chat.py`.

**Do.** Match terms on word boundaries (same idea as the frontend
`phraseInText`), keeping accent-insensitive normalization. Multi-word terms
must match with flexible whitespace.

**Acceptance.** A test case: "¿quién ganó el partido?" → `out` (or at least
not `in_general_se`); "que es go" → still in scope.

### C4. Refresh the documentation invalidated by the hardening

**Why.** Several docs describe the pre-fix state in their "known limits".

**Files.** `docs/explicaciones/v2/`: `v2_13_cli.md`, `v2_16_auth.md`,
`v2_17_limits.md`, `v2_19_verify.md`, `v2_20_llm_adapter.md`,
`v2_21_chat_orchestrator.md`, `v2_26_testing_strategy.md`.

**Do.** Update only the statements that are now false (PYEOF, context dropped,
concurrency leak, verifier uid sets, budget placeholder, XFF trust, OIDC TTL,
red suite). Keep the rest.

**Acceptance.** No remaining "current bug" claim that the code no longer has.

### C5. Journey record views against fixtures (no invented data)

**Why.** `/journey/r/:uid/:slug` is a hard empty state; when C5/C6 produce
records, the UI must already know how to render them.

**Files.** `ikm/web/src/routes/JourneyRecord.tsx`, `Journey.tsx` (index of
records), `ikm/web/src/lib/types.ts`, plus a fixture under
`ikm/web/src/test/`.

**Do.** Render a record from release data when present: title, kind, period
(with its basis), description, decisions, tools, results, linked concepts
(as links), evidence placeholders. When absent: keep the current honest empty
state. Do not invent fields the contract does not have.

**Acceptance.** A component test with a fixture record shows its fields; the
empty case still shows the empty state.

### C6. Accessibility pass on graph and chat

**Why.** The graph has an accessible concept list and the chat uses
`aria-live`, but a real audit has not been done.

**Files.** `ikm/web/src/components/GraphCanvas.tsx`,
`ikm/web/src/routes/GraphPage.tsx`, `ikm/web/src/routes/Chat.tsx`.

**Do.** Check: focus order, visible focus, keyboard-only operation of the
palette and chat, labels for icon buttons, color contrast of text on panels,
`prefers-reduced-motion`. Fix what fails, minimally.

**Acceptance.** A short checklist in the report with pass/fail per item; no
behavior regressions (`npm test` green).

### C7. E2E base with Playwright (requires approval first)

**Why.** The acceptance criterion "with the backend off, everything is
navigable" is only unit-tested today.

**Files.** `ikm/web/package.json`, a new `ikm/web/e2e/` folder,
`playwright.config.ts`, CI job.

**Do.** **Ask before installing.** If approved: add `@playwright/test` as a dev
dependency, one spec that starts the app with no backend and checks: home
loads, KB area opens, a concept page shows its sections, the graph renders,
`/chat` shows `no-disponible`. Wire it in the CI frontend job.

**Acceptance.** `npx playwright test` passes locally and in CI.

---

## Part D — Method

1. Read this document and, if needed, the area doc in `docs/explicaciones/v2/`.
2. Reproduce the issue (test or command).
3. Smallest fix. No unrelated edits.
4. One regression test per fix.
5. Run:

```powershell
py -m pytest ikm/tests -q --ignore=ikm/tests/test_integration.py
cd ikm/web; npm test; npm run build
```

6. Report with the table below. Stop and ask if a task requires a dependency,
   a design decision, or personal data.

## Part E — Definition of done

- Tasks C1–C6 done and verified; C7 done only if approved.
- No weakened tests, no unrelated changes, no dependency added without approval.
- Final report with commands and real output.

## Part F — Report template

```markdown
# Execution report

| ID | Task | Change (file:line) | Test | Status |
|----|------|--------------------|------|--------|
| C1 | relation labels | format.ts:N | format.test.ts | done |

## Commands and output
$ py -m pytest ikm/tests -q ...
$ npm test
$ npm run build

## Proposed additions (awaiting approval)
- Playwright: <problem, alternative, cost, smallest version>

## Blocked / open questions
```

---

## Part G — Copy-paste prompt

```text
You are the coding agent for the IT Knowledge Map repository.

REPO: C:\Users\DGVit\Proyectos\IT Career (Windows 11, PowerShell, use `py`,
never `python`/`python3`).

FIRST read, in this order:
1. docs/HANDOFF_coding_agent_responsibilities.md  (your charter + this batch)
2. docs/HANDOFF_coding_agent.md                   (the hardening spec, already done)
3. AGENTS.md                                     (repo rules)

YOUR JOB: execute the tasks C1-C6 of the batch (C7 only if the user approves the
Playwright dependency). Follow the charter in Part A strictly:
- You may propose additions (dependency, module, config key, CI tool) but you
  MUST justify them (problem, alternative, cost, smallest version) and WAIT for
  approval before adding them.
- Never touch IT-Mind-Map/ or config.yaml.
- Never weaken or delete a test.
- No unrelated refactors, renames or reformatting.
- Do not commit or push unless the user explicitly asks. If asked, commit in
  Spanish: "tipo: descripción".

METHOD per task: read the named files only, reproduce the issue, make the
smallest fix, add one regression test, run the verification commands, report
real output.

VERIFY at the end:
  py -m pytest ikm/tests -q --ignore=ikm/tests/test_integration.py
  cd ikm/web; npm test; npm run build

REPORT using the template in Part F: table (ID, task, file:line, test, status),
commands and output, proposed additions awaiting approval, blocked items.
If a reproduction does not match the document, STOP and report instead of
improvising.
```
