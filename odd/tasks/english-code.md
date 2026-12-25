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
- [x] T3 (S1-S4) inline: `ikm/web` names and comments — 0faf538
- [x] T4 (S1-S4) inline: `it-concept-map` names, comments and docstrings — 1e7f318
- [x] T5 (S2) differential check against `c5883c4`, docs that name renamed files or functions — this commit

## Log

- L1 (2026-12-25, user): "pleas modify all variable names, method names, and every aspect of the code, to english words, and CLEAR for the functionality"
- L2 (baseline at `c5883c4`): `ikm/tests` green in three parts, `it-concept-map` 58 + 7 passed, web 156 passed in 32 files, `tsc` clean. The web suite fails 32 tests when started from a path whose letter case differs from the real folder (`proyectos` instead of `Proyectos`); that is the environment, not the code.
- L3 (isolation): another session is open on the main checkout, so the work happens in a worktree.
- L4 (T1): 93 files, about 5100 name edits through the syntax tree, `content/derivados.py` is now `content/derived_data.py`. Fields of the data models keep their names because they are the keys of saved JSON (S3). `ikm/tests` green in four parts. `verify_signed_id_token` is the real verifier; a test forbids the ambiguous `verify_id_token`.
- L5 (T2): 93 files translated by a tool that compares the syntax tree before and after, so only comments, docstrings and test names changed. Contracts regenerated: three descriptions changed. `ikm/tests` green.
- L6 2026-12-25: T3 names applied with the TypeScript language service (125 symbols, 18 files); a token comparison showed only comments and test titles changed afterwards. tsc clean, 156 web tests passed.
- L7 2026-12-25: T4 `utility/generar_vault_it.py` is now `utility/generate_it_vault.py`; `ConceptMeta.numero` is now `number` (the frontmatter key stays `numero`). 65 tests passed; one missed lazy import in `cli.py` was caught by the suite and fixed.
- L8 2026-12-25: T5 differential check against `c5883c4`, 39 commands: enriched release files, OpenAPI schema, model prompts, saved state and generated notes identical. Only difference: the help placeholder `--from ORIGEN` is now `--from SOURCE`. The release build from the vault was not compared: the vault is not tracked in git.
- L9 2026-12-25: Final run: ikm suite, it-concept-map (65), web (156), tsc, vite build and the CI compile/lint commands all pass. Playwright e2e not run. Engram mirror pending (server not connected).
- L10 2026-12-25: Kept in Spanish on purpose: data keys and config fields, CLI output and help, internal error details, site and chat text, model prompts, notes. `docs/auditoria_spec_vs_impl.md` untouched (it describes an older folder).
- L11 2026-12-25: A full word list of every identifier found the last leftovers (`SECCIONES`, `PlanModelo`, a few locals); renamed. All suites and the comparison with `c5883c4` repeated with the same result.
