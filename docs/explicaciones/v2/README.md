# Explicaciones v2 — IT Career / IT Knowledge Map

Human-oriented documentation of the whole project: what each area does, how it
was resolved, and **why** it was resolved that way. Every document follows the
same template: purpose → when it runs → how it is resolved → why → pseudocode →
annotated code → edge cases → how to verify → what it means for the product.

The v2 documents describe the current system (`ikm/`). The v1 documents
describe the legacy pipeline (`it-concept-map/`) that generated the vault,
covering only the parts that are actually used.

---

## Start here

| Doc | What it answers |
|---|---|
| [00_overview.md](00_overview.md) | What the project is, the two generations, the five planes, the data flow |

## v1 — the legacy content factory (`it-concept-map/`)

| Doc | Area |
|---|---|
| [v1_01_registry_state_models.md](v1_01_registry_state_models.md) | Vault registry, data models, state machine |
| [v1_02_sources_research.md](v1_02_sources_research.md) | Research backend (Fake / NotebookLM) and research phase |
| [v1_03_synthesis_llm.md](v1_03_synthesis_llm.md) | Prompt construction, Groq adapter, synthesis phase |
| [v1_04_validation_writer.md](v1_04_validation_writer.md) | Deterministic validation and the safe vault writer |
| [v1_05_runner_cli_areas.md](v1_05_runner_cli_areas.md) | Orchestrator, CLI, per-area context |

## v2 content plane (`ikm/content/`, `ikm/contracts/`)

| Doc | Area |
|---|---|
| [v2_01_contracts.md](v2_01_contracts.md) | L0: schemas, ids, hashes, config, generated TS |
| [v2_02_pipeline_rules.md](v2_02_pipeline_rules.md) | L1.0: read-only vault, determinism, idempotency, run log |
| [v2_03_c0_inventory.md](v2_03_c0_inventory.md) | C0: inventory, hashes, private-by-default, scan signals |
| [v2_04_c1_parse.md](v2_04_c1_parse.md) | C1: zones, sections, wikilinks, marks |
| [v2_05_c2_identity.md](v2_05_c2_identity.md) | C2: stable uids and rename detection |
| [v2_06_c3_graph.md](v2_06_c3_graph.md) | C3: wikilink resolution, directed relations, cross-area |
| [v2_07_c4_relations.md](v2_07_c4_relations.md) | C4: relation types, quoted explanations, reciprocal dedup |
| [v2_08_c5_journey.md](v2_08_c5_journey.md) | C5: Journey records, publication states, evidence |
| [v2_09_c6_links.md](v2_09_c6_links.md) | C6: KB ↔ Journey links |
| [v2_10_c7_gate.md](v2_10_c7_gate.md) | C7: blocking publication checks |
| [v2_11_c8_derivados.md](v2_11_c8_derivados.md) | C8: chunks, BM25, client index, graph layout |
| [v2_12_c9_package_release.md](v2_12_c9_package_release.md) | C9 + release assembly + the full build |
| [v2_13_cli.md](v2_13_cli.md) | The content CLI and its current state |

## v2 service plane (`ikm/api/`)

| Doc | Area |
|---|---|
| [v2_14_api_overview.md](v2_14_api_overview.md) | FastAPI app, endpoints, lazy singletons, configuration |
| [v2_15_release_loader.md](v2_15_release_loader.md) | Loading and hash-verifying a release |
| [v2_16_auth.md](v2_16_auth.md) | OIDC + PKCE, sessions, CSRF |
| [v2_17_limits.md](v2_17_limits.md) | Cheap limits, token budgets, abuse control |
| [v2_18_retrieval.md](v2_18_retrieval.md) | Entity linking, BM25, graph and Journey expansion |
| [v2_19_verify.md](v2_19_verify.md) | Deterministic answer verification (V1–V10) |
| [v2_20_llm_adapter.md](v2_20_llm_adapter.md) | Groq adapter, key rotation, prompt templates |
| [v2_21_chat_orchestrator.md](v2_21_chat_orchestrator.md) | The L0–L11 request pipeline and scope classification |

## v2 web plane (`ikm/web/`)

| Doc | Area |
|---|---|
| [v2_22_web_data_layer.md](v2_22_web_data_layer.md) | Release client, types, search, wikilinks, exploration state |
| [v2_23_web_graph.md](v2_23_web_graph.md) | Graph operations, 2D/3D rendering, Obsidian mode |
| [v2_24_web_pages_chat.md](v2_24_web_pages_chat.md) | Routes, shell, concept page, markdown, palette, chat client + bridge |

## v2 evaluation and tests

| Doc | Area |
|---|---|
| [v2_25_eval.md](v2_25_eval.md) | Golden set harness, recall@8, hard rules |
| [v2_26_testing_strategy.md](v2_26_testing_strategy.md) | The suites, what they pin, and the coverage gaps |

---

## Suggested reading paths

- **New to the project:** `00_overview` → `v2_01_contracts` → `v2_02_pipeline_rules` → `v2_12_c9_package_release` → `v2_22_web_data_layer`.
- **Want to build a content stage:** C0 → C1 → C2 → C3 → C4, then C7/C8/C9.
- **Want to work on the chatbot:** `v2_15_release_loader` → `v2_18_retrieval` → `v2_19_verify` → `v2_20_llm_adapter` → `v2_21_chat_orchestrator`.
- **Want the frontend:** `v2_22` → `v2_23` → `v2_24`.
- **Want the origin story:** the five `v1_*` docs.

---

## Conventions

- Language: English prose; code identifiers and file contents remain as written
  in the repository (mostly Spanish).
- Every claim about behavior is grounded in the source; where the code differs
  from the design, the document says so explicitly.
- Status words used consistently: **implemented**, **partial**, **stub**,
  **designed but not wired**.
