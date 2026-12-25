# English code

Objective: every name, comment and docstring in the code reads in English and says what it does, with no behavior change.
Branch: `refactor/english-code` (from `feat/rag-embeddings` at `c5883c4`, worktree, local commits, no push). Delivery: `ask-on-risk`. Runners: `python -m pytest ikm/tests`, `python -m pytest` (in `it-concept-map/`), `vitest run` and `tsc --noEmit` (in `ikm/web/`).
Engram mirror pending (server not connected).

## Specs

- S1 User request: "pleas modify all variable names, method names, and every aspect of the code, to english words, and CLEAR for the functionality".
- S2 (assumption) Behavior stays the same: the three suites and the type check give the same results as the baseline (L2).
- S3 (assumption) Data contracts keep their keys: release JSON, saved state, `config.yaml`, CLI flags, environment variables, note headings. Renaming them breaks saved data and the published site.
- S4 (assumption) Text a visitor or the model reads stays in Spanish: site copy, chat answers, prompts, notes.

## Tasks

- [x] T1 (S1-S4) inline: `ikm` Python names (test names follow in T2)
- [x] T2 (S1, S4) inline: `ikm` Python comments and docstrings, regenerated contracts
- [ ] T3 (S1-S4) inline: `ikm/web` names and comments
- [ ] T4 (S1-S4) inline: `it-concept-map` names, comments and docstrings
- [ ] T5 (S2) differential check against `c5883c4`, docs that name renamed files or functions

## Log

- L1 (2026-12-25, user): "pleas modify all variable names, method names, and every aspect of the code, to english words, and CLEAR for the functionality"
- L2 (baseline at `c5883c4`): `ikm/tests` green in three parts, `it-concept-map` 58 + 7 passed, web 156 passed in 32 files, `tsc` clean. The web suite fails 32 tests when started from a path whose letter case differs from the real folder (`proyectos` instead of `Proyectos`); that is the environment, not the code.
- L3 (isolation): another session is open on the main checkout, so the work happens in a worktree.
- L4 (T1): 93 files, about 5100 name edits through the syntax tree, `content/derivados.py` is now `content/derived_data.py`. Fields of the data models keep their names because they are the keys of saved JSON (S3). `ikm/tests` green in four parts. `verify_signed_id_token` is the real verifier; a test forbids the ambiguous `verify_id_token`.
- L5 (T2): 93 files translated by a tool that compares the syntax tree before and after, so only comments, docstrings and test names changed. Contracts regenerated: three descriptions changed. `ikm/tests` green.
