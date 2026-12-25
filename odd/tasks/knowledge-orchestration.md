# Knowledge orchestration

Objective: turn the project into a usable product that finds knowledge, completes it, publishes it and shows the user what they need.
Branch: `feat/knowledge-orchestration` (local commits, no push). Delivery: `ask-on-risk`, sliced by task. Runners: `py -m pytest ikm/tests`, `py -m pytest` (in `it-concept-map/`), `npm test` and `npx playwright test` (in `ikm/web/`).
Baseline: `b1462de`. The Obsidian vault is not on this machine, so releases are enriched from the published release. Engram, gentle-ai and codegraph are unavailable: mirror pending, no native review.

## Specs

- S1 Public chat: size caps, rate limits, restricted origin; accent-insensitive search; glossary by whole word; "constructor" does not break search; a limited service says so.
- S2 Release integrity: hashes match on Windows checkouts; the API reports a missing release; the Render start command imports the app.
- S3 Python backend: graph context reaches the model, word-boundary entity links, malformed model output degrades, budget counts reservations, history is used, login is bound to the browser, spoofed forwarding headers do not bypass limits.
- S4 Site bugs: exploration history survives reload, "Quitar el ancla" clears the path, pinch is not a tap, wikilinks work.
- S5 Connections: links resolve by folder, relations are typed and explained with quoted evidence, prerequisites exist, missing links are suggested for human approval, graph health gates a release.
- S6 Learning: ordered learning path to a concept, quizzes from the review questions, progress on the map.
- S7 Search: Spanish aliases per concept; expected sources in the evaluation set so recall is measured. Foundation for RAG ("we gonna use rag next").
- S8 v1 pipeline: one orchestrator where each state has one handler, preflight check, pause and resume when a service goes down, stale notes refreshed, full test with fake services, CLI passes the LLM.
- S9 Knowledge orchestrator: detect gaps, plan jobs, complete them, publish through the gate, make the result available to the site.

## Tasks

- [ ] T1 (S1) inline
- [ ] T2 (S2) inline
- [ ] T3 (S3) inline
- [ ] T4 (S4) inline
- [ ] T5 (S5) inline
- [ ] T6 (S7) inline
- [ ] T7 (S6) inline
- [ ] T8 (S8) inline
- [ ] T9 (S9) inline
- [ ] T10 (all) independent verification: S3 touches auth, S5 changes published data

## Log

- L1 (2026-12-24, user, verbatim): "by now its ok, lets turn the actual project into a real usable one . all the features proposed, there gonna be coded. please start and iterate until ending. it is important to the project itself had the orchestration capacity to find knowledge and complete it, disponibilice it, and show the user what they need ( we gonna use rag next )"
- L2: "by now its ok" answers whether the current 255 concepts are enough.
