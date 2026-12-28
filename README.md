# IT Knowledge Map

[![CI](https://github.com/DaniVitello/it-knowledge-mind-map/actions/workflows/ci.yml/badge.svg)](https://github.com/DaniVitello/it-knowledge-mind-map/actions/workflows/ci.yml)

A private Obsidian vault of 255 IT concepts, turned into a public, navigable map
and a chatbot that answers from the notes.

---

## The story

It started as a vault: 255 markdown notes about software engineering, each one
explaining a concept and linking to its neighbours. Useful on one machine, in
one Obsidian window.

The notes were never the problem. Everything around them was: the links were
invisible outside Obsidian, the content came out of a research pipeline nobody
could reproduce, and asking a question meant scrolling.

So the project grew a second half. A pipeline that reads the vault and emits an
immutable **release**. A static site that renders that release as pages, a
search index and a 2D/3D graph. A chat API that retrieves from the same release
and answers with provenance instead of confidence.

The vault stays private and read-only. The release is what ships.

---

## What it is

Two systems in one repository:

- **The content pipeline (v2)** turns the vault into a release: hashed,
  validated, deterministic JSON with a content-derived id.
- **The product** on top of it: React frontend, FastAPI chat backend, lexical
  retrieval expanded through the graph, optional LLM (Groq), deterministic
  answer verification.

And the **research pipeline** (`it-concept-map/`), which finds sources, drafts,
validates and writes each note. `knowledge run` drives it: it detects what the
map is missing, completes it and builds a new release.

Current release shape: 255 concepts across 10 areas, 1038 relations
(982 explained with a quote from the notes), 2295 retrieval chunks.

**Known gap:** none of the 255 published notes cites a source yet. The site says
so on every note and on `/status`; `knowledge run` is how it gets fixed.

---

## How it works

```
IT-Mind-Map/  (private vault, read-only)
      |
      |  C0 inventory -> C1 parse -> C2 identity -> C3 graph
      |  -> C4 relations -> C5 journey -> C6 links -> C7 gate
      |  -> C8 derivados -> C9 package
      v
release/  (immutable JSON + manifest with sha256 per file)
     |                      |
     v                      v
web (static files)      api (chat: retrieval -> verify -> llm -> answer)
```

The vault is never written to: the pipeline hashes the tree before and after
every stage and aborts if it changed. Everything is classified `private` by
default; the gate is the only thing that can let an artifact through.

---

## Design principles

- **Contracts first.** One Pydantic definition generates the JSON Schemas and
  the TypeScript types. No layer redefines an id or a hash.
- **Deterministic by construction.** Same vault + same config => same release.
  No timestamps, randomness or filesystem order in content.
- **Fail closed.** A doubtful artifact aborts the build; the gate blocks before
  packaging.
- **Provenance over fluency.** Chat answers are labelled documented, general or
  inferred. The verifier deletes claims that cite a source that was not
  retrieved.
- **Degrade, don't invent.** No model available: answer from retrieval. No
  context: say so.
- **Static first.** The site is navigable with the backend off; the chatbot is
  an addition, not a dependency.

---

## Repository layout

| Path | What it is |
|---|---|
| `ikm/` | Current product: contracts, content pipeline, API, web |
| `ikm/contracts/` | L0 schemas, ids, hashes, config, error taxonomy |
| `ikm/content/` | L1 pipeline C0–C9 + release build + CLI |
| `ikm/api/` | L2–L3 FastAPI: release loader, auth, limits, retrieval, verify, LLM, chat |
| `ikm/web/` | L4 React/Vite/TS frontend: KB, concept pages, graph, chat client |
| `ikm/eval/`, `ikm/tests/` | L5 evaluation harness and test suites |
| `it-concept-map/` | Research pipeline (research → synthesis → validation → writer) |
| `docs/` | Design docs, audits and per-area explanations (`docs/explicaciones/v2/`) |
| `data/archive/` | Raw source text per area |
| `PROJECT_MAP.md` | What is published vs what stays local |
| `IT-Mind-Map/` | The vault. **Local only**, gitignored, never in the remote |

---

## Quickstart

The vault is not in this repository; the frontend builds from the tracked
release in `ikm/web/public/release/`.

### Frontend

```powershell
cd ikm/web
npm install
npm run dev        # http://localhost:5173
npm test           # Vitest
npm run build      # tsc + vite
```

### Planner and chat

The published site runs the functions in `ikm/web/api/`. To try them locally:

```powershell
$env:GROQ_API_KEYS = "..."    # one key is enough: Groq counts limits per organization
$env:GEMINI_API_KEY = "..."   # optional: without it, the search uses example questions
npm run dev:functions         # site + /api/plan + /api/chat
npm run eval:model            # in another terminal: checks the answers of the real model
npm run embed                 # after publishing a release: updates public/rag/concepts.json
npm run landing-map           # after publishing a release: updates the drawings of the landing
```

How it works and why: `odd/tasks/project-planner.md`.

### Chat API (Python, not the published one)

```powershell
py -m uvicorn ikm.api.main:app --port 8000
```

Optional environment variables: `GROQ_API_KEYS`, `IKM_RELEASE_DIR`,
`IKM_CORS_ORIGINS`, `IKM_REQUIRE_AUTH`, `GOOGLE_CLIENT_ID/SECRET`.
Copy `ikm/config.example.yaml` to `ikm/config.yaml` (gitignored) for local values.

### Content pipeline

```powershell
py -m ikm.content.cli release build    # C0..C9 -> ikm/workdir/releases/<release_id>/
py -m pytest ikm/tests -q
```

### Completing the map

```bash
py -m ikm.content.cli knowledge status                 # coverage, and concepts the notes mention but do not exist
py -m ikm.content.cli knowledge add "VLAN" --area networking --idea "Segmentation"
py -m ikm.content.cli knowledge plan                   # what would be completed, in order (free)
py -m ikm.content.cli knowledge run --limit 5          # research, write and build a release (spends quota)
py -m ikm.content.cli release diff                     # what changed against the published one
py -m ikm.content.cli release publish                  # copies it to the site if the map did not get worse
```

`knowledge run` needs the vault (`IKM_VAULT_ROOT`) and `it-concept-map/config.yaml`.
It checks both before spending anything, and if a service runs out of quota it
pauses: repeat the command to resume.

### Research pipeline

```powershell
cd it-concept-map
py -m pytest -q
py cli.py check        # what is missing before a real run (free)
py cli.py plan         # what would run, by phase (free)
py cli.py run --concept "HTTP"
```

---

## Quality

- CI: `.github/workflows/ci.yml` runs the v1 suite and a v2 job (backend tests,
  import smoke test, frontend tests and build, Playwright e2e).
- Backend: pytest suites for contracts, content stages, release loader,
  verifier, LLM adapter and chat orchestrator.
- Frontend: Vitest for graph, search, wikilinks, exploration, chat bridge and
  layout; Playwright for the real browser navigation with the backend off.
- The current tree contains no secrets. `config.yaml` and credentials stay out
  of the repo.

---

## Deployment

- Frontend + serverless chat functions: Vercel
  (https://it-knowledge-map-v2.vercel.app).
- FastAPI backend: Render (`render.yaml`).

The frontend deploy does not depend on the backend: it ships static files.

---

## Documentation

- [Project map](PROJECT_MAP.md) — what goes to the remote and what stays local
- [Per-area explanations (v2)](docs/explicaciones/v2/README.md) — every module,
  why it exists and how it was resolved
- [Technical design](docs/diseno-tecnico-pipeline-v3.md)
- [Master specification](docs/especificacion-maestra-v2.md)
- [Spec vs implementation audit](docs/auditoria_spec_vs_impl.md)

---

## License

MIT. See [LICENSE](LICENSE). The pipeline code is reusable; the vault content is
personal study material and is not distributed.
