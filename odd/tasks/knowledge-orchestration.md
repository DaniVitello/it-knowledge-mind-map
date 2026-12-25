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

- [x] T1 (S1) inline, 90d565e
- [x] T2 (S2) inline, 471cb87
- [x] T3 (S3) inline, 471cb87
- [x] T4 (S4) inline, 2982cf6
- [x] T5 (S5) inline, b536afd (code), c5d4e29 (data)
- [x] T6 (S7) inline, c8f1813
- [x] T7 (S6) inline, 53067ec
- [x] T8 (S8) inline, 8d6f14b
- [x] T9 (S9) inline, df8dc89
- [x] T10 (all) independent verification, corrections in 1cef762 and 24f2388, plus the renamed-note fix that closes this task

## Log

- L1 (2026-12-24, user, verbatim): "by now its ok, lets turn the actual project into a real usable one . all the features proposed, there gonna be coded. please start and iterate until ending. it is important to the project itself had the orchestration capacity to find knowledge and complete it, disponibilice it, and show the user what they need ( we gonna use rag next )"
- L2: "by now its ok" answers whether the current 255 concepts are enough.
- L3 (T8, root causes in v1): the prompt was corrupted by refactor 92de782 (it asked for section names with broken accents that the validator rejects), and nothing searched for sources: every area has an empty `seed_urls` and the planned queries were never used. The runner also marked notes failed when a service was down, and its definition of done failed open; closing it exposed that CRLF notes never matched their own hash.
- L4 (T9): 0 of 255 published notes cite a real source. The 21 that seemed to were URLs from code samples. Release `2026-12-25-6e3e7b27` drops them and carries `knowledge.json`.
- L5 (checks at df8dc89): ikm pytest green (1 skip: integration needs the vault), v1 44 passed, vitest 155 passed, tsc and build clean, e2e 7 passed. Not run: anything against NotebookLM or Groq (no credentials used), and the vault build (vault is not on this machine).
- L6 (delivery): over the 400-line budget, so the slicing strategy is asked at pull request time. Slices are the task commits.
- L7 (T10): the verifier passed auth and published data, and found three blockers: hand edits could be overwritten after a paused, simulated or partial run; outages marked concepts failed; one IP could exhaust the public chat's daily quota. All three rechecked as fixed. The recheck found one regression (a note renamed mid-run aborted the batch), fixed with a test and not rechecked independently.
- L8 (open advisories): on Render, confirm which header carries the client IP; tokens of an unparseable model reply are not counted against the budget; notes with BOM and CRLF fail at writing (already so at the baseline).
