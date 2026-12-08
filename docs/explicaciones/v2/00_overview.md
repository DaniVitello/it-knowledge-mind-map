# 00 — The whole system on one page

> IT Career / IT Knowledge Map. This is the map before the territory: what the
> project is, why it has two generations, and how the pieces fit together.
> Each following document zooms into one area.

---

## 1. The problem this project solves

You have an Obsidian vault with ~255 notes about IT concepts (backend, frontend,
networking, databases, AI, product, UX...). Each note explains one concept and
links to related ones. The vault is private and lives only on your machine.

Knowing a lot of disconnected concepts is not the same as knowing how they
connect. The goal of this project is to turn the vault into a **navigable map**
you can explore (graph, search, concept pages) and **ask questions to** (a
chatbot that answers from your own notes), while keeping the private material
private.

Two hard constraints shape every decision:

1. **The vault is the source of truth, and it is read-only.** The pipeline never
   rewrites your notes. If a run changes the vault, the run aborts.
2. **Nothing private reaches the public site.** Everything is classified
   `private` by default; only explicitly approved material is published.

---

## 2. Two generations

The repository contains two pipelines. They are not competitors: v1 built the
content, v2 rebuilt the system around it.

### v1 — `it-concept-map/` (the content factory)

A Python pipeline that, for one concept at a time:

```
registry finds the concept in the vault
   └─ research asks NotebookLM for material about it
        └─ synthesis asks an LLM (Groq) to write the note
             └─ validation reviews the result
                  └─ writer writes it into the vault (atomically)
                       └─ state records where it stopped (restartable)
```

That is how the vault got its 255 notes. v1 is now **legacy**: it is still the
only thing that generated content, so its used core is documented here, but new
development happens in v2.

### v2 — `ikm/` (the system around the content)

v2 does not rewrite the notes. It reads the vault once, transforms it into a
**release** (a folder of JSON files), serves that release as a website, and adds
a chatbot on top. It is organized in five planes:

```
CONTRACTS (L0)      ikm/contracts/   data schemas, ids, hashes, config
      │
      ▼
CONTENT   (L1)      ikm/content/     vault ─► C0 … C9 ─► release/
      │
      ▼
SERVICE   (L2-L3)   ikm/api/         release loader, auth, limits,
      │                              retrieval, verify, llm, chat
      ▼
WEB       (L4)      ikm/web/         React site (works with no backend)
      │
      ▼
EVAL      (L5)      ikm/eval/        golden set, recall, hard rules
```

---

## 3. The central idea: vault → release → consumers

The most important architectural decision in v2 is the **release**: an
immutable, versioned, self-contained folder of JSON produced by the content
pipeline.

```
IT-Mind-Map/  (read-only vault)
      │
      │  C0 inventory   (list files, hashes, classify private)
      │  C1 parse       (frontmatter, sections, wikilinks, marks)
      │  C2 identity    (stable uid per concept, rename detection)
      │  C3 graph       (resolve wikilinks → directed relations)
      │  C4 relations   (type + explanation status)
      │  C5 journey     (validate curated records + evidence)
      │  C6 links       (Journey ↔ concepts)
      │  C7 gate        (blocking checks: approval, secrets, canary, refs)
      │  C8 derivados   (chunks, BM25 index, graph positions)
      │  C9 package     (manifest, hashes, release_id)
      ▼
workdir/releases/<release_id>/
   manifest.json  concepts/<uid>.json  relations.json
   graph.json     chunks.json         client-index.json  ...
      │
      ├─► WEB: reads the release as static files. Works with the backend OFF.
      └─► API: loads the same release to answer chat questions.
               (retrieval → verify → llm → chat orchestrator)
```

Why this shape:

- **One producer, many consumers.** The site and the chatbot can never disagree
  about what a concept is: both read the same release.
- **The site is useful without the backend.** The first publishable milestone is
  the navigable site (Entrega 1). The chatbot is an addition, not a dependency.
- **Immutability gives safe publishing.** A release is hashed and never edited
  in place; publishing means pointing at a new folder. Rolling back is trivial.
- **The vault is never touched.** All transformation happens in `workdir/`.

---

## 4. The rules that every part obeys

These appear again and again in the code; they are the "constitution" of the
project:

| Rule | Meaning | Where it lives |
|---|---|---|
| Vault read-only | hash before/after; a difference aborts the stage | `content/pipeline.py` |
| Determinism | same vault + same config → same release hash | `content/pipeline.py` |
| Idempotency | a stage is skipped if input+version+config hash did not change | `cache` key in `pipeline.py` |
| Atomic writes | write to temp file, then rename; never a half-written JSON | `contracts/utils.py` |
| Fail-closed | when in doubt, abort; never publish a doubtful artifact | `contracts/errors.py`, `content/gate.py` |
| Provenance | answers distinguish documented / general / inferred | `api/verify/`, chat contracts |
| Degrade, don't invent | no LLM → retrieval-only answer; no context → say so | `api/chat/orchestrator.py` |
| Contracts first | one Pydantic definition generates JSON Schema and TS types | `contracts/generate.py` |
| Minimal publishable first | the static site ships before the chatbot | layering doc |

---

## 5. What each plane is responsible for

### Contracts (L0) — `ikm/contracts/`
The single source of truth for data shapes: `Concept`, `Relation`,
`JourneyRecord`, `ChatResponse`, config, limits, error taxonomy, uid generation,
hashing and atomic file writes. It also generates the JSON Schemas and the
TypeScript types used by the frontend. No other layer is allowed to redefine an
identifier or a hash.

### Content (L1) — `ikm/content/`
The C0–C9 pipeline plus the CLI that runs it. Its output is the release. It
never calls a model (except the deferred relation-drafting stub); everything is
deterministic text processing.

### Service (L2–L3) — `ikm/api/`
A FastAPI backend. It loads a release, enforces limits, retrieves relevant
chunks (BM25 + graph expansion), verifies the model's answer against the
retrieved sources, and orchestrates the chat. Auth (Google OIDC) exists but is
optional today (`IKM_REQUIRE_AUTH=0`); the chat is rate-limited per IP.

### Web (L4) — `ikm/web/`
A React + Vite + TypeScript single-page app. It reads the release directly as
static JSON: concept pages, full-text search, a 2D/3D graph (including an
Obsidian-style mind-map mode), an exploration history in IndexedDB, and a chat
client that talks to the API when it is available.

### Evaluation (L5) — `ikm/eval/` + `ikm/tests/`
A golden set of questions, retrieval scoring (recall@8), and the test suites
that pin every layer's behavior.

---

## 6. Current reality (as documented in `ikm/PROJECT_STATE_v2.md`)

- L0 contracts: implemented and tested.
- L1 content C0–C9: implemented; a release exists (255 concepts, 472 unique
  relations, 2295 chunks, 10 areas).
- L10 web: implemented and deployed (Netlify), with 2D, 3D and Obsidian modes.
- API: real chat pipeline wired (retrieval + verification + Groq adapter), with
  some pieces still stubbed (OIDC token verification, session persistence,
  conversation storage).
- Eval: retrieval evaluation exists; the full golden-set chat evaluation is
  still being completed.

The per-area documents state precisely what is real, what is partial and what
is a stub. Never assume more than the code shows.

---

## 7. How to read this documentation set

```
00_overview.md              ← you are here

v1_*.md                     the legacy pipeline that built the vault
v2_01 … v2_13               content plane: contracts → release
v2_14 … v2_21               service plane: API → chat
v2_22 … v2_24               web plane: data, graph, pages
v2_25 … v2_26               evaluation and tests
```

Each document follows the same template: what it is for, when it runs, how it
is resolved, why this way, pseudocode, annotated code, edge cases, how to
verify it yourself, and what it means for the product.

Vocabulary used consistently:

- **concept** — one note of the vault (e.g. "HTTP").
- **relation** — a directed link between two concepts.
- **release** — the immutable JSON bundle produced by the pipeline.
- **chunk** — a section-sized text fragment used for retrieval.
- **gate** — the blocking quality/safety checks before publishing.
- **journey** — curated records about the author's learning process.
- **provenance** — whether an answer is documented, general, or inferred.
