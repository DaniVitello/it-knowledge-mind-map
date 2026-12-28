# PROJECT MAP — what is in the repo, what goes to the remote

> One page to stop guessing. Rules for what is published (tracked by git) vs
> what stays on the machine. Verify any claim with the commands in §6.

---

## 1. Top level

```
IT Career/
├── ikm/                CURRENT product (v2): contracts, content, api, web, eval, tests
├── it-concept-map/     LEGACY v1 pipeline (it generated the vault content)
├── docs/               Documentation: design specs, audits, per-area explanations
├── data/archive/       Source .txt per area (tracked today: decide if it should be public)
├── IT-Mind-Map/        Obsidian vault. LOCAL ONLY, gitignored, read-only
├── .github/workflows/  CI (v1 job + v2 job)
├── render.yaml         Render blueprint for the FastAPI backend
├── AGENTS.md           Rules for agents working here
├── PROJECT_MAP.md      This file
├── README.md           Project overview
├── CHANGELOG.md        History (note: mentions old secrets in git history)
├── LICENSE             MIT, for the code
└── CONTENT-LICENSE.md  All rights reserved, for the content of the map
```

Two generations live side by side on purpose: `it-concept-map/` produced the
vault, `ikm/` is the system built around it. Do not mix them.

---

## 2. What is in the remote (tracked by git)

776 files at the time of writing. Grouped by purpose:

| Path | Files | Why it is published |
|---|---|---|
| `ikm/web/` | ~395 | Frontend source **and** `public/release/` (the static release the site builds from; versioned on purpose) |
| `ikm/contracts/` | ~72 | Contract source + generated JSON Schema / TS types (committed so the frontend builds without running Python) |
| `ikm/api/` | ~25 | FastAPI service |
| `ikm/content/` | ~19 | Content pipeline C0–C9 |
| `ikm/tests/` | ~16 | Test suites |
| `ikm/areas/` | ~10 | Per-area YAML (framing, roles, seeds) |
| `ikm/docs/` | ~9 | Layer explanations and decision records |
| `ikm/fixtures/` | ~8 | Synthetic test vault |
| `ikm/eval/` | ~5 | Evaluation harness + golden set |
| `ikm/deploy/` | ~4 | Deploy notes |
| `ikm/` root | ~10 | `README`, `HANDOFF.md`, `PROJECT_STATE_v2.md`, `pyproject.toml`, `requirements.txt`, `config.example.yaml`, `_regen_ts.py`, `.gitignore`, `releases/.gitkeep` |
| `it-concept-map/` | 128 | Legacy v1 pipeline (includes 32 test-temp files and 3 workdir artifacts that should probably go) |
| `docs/` | 58 | All documentation, including `docs/explicaciones/v2/` |
| `data/archive/` | 10 | Raw source text per area |
| Root | 8 | `README.md`, `AGENTS.md`, `CHANGELOG.md`, `LICENSE`, `CONTENT-LICENSE.md`, `.gitignore`, `render.yaml`, CI workflow |

**Never tracked (verified):** `IT-Mind-Map/` (0 files), `config.yaml`, `.env`,
`.venv/`, `node_modules/`, `workdir/` content, `releases/` content.

---

## 3. What stays local (gitignored)

| Path | Size (approx) | Why local |
|---|---|---|
| `IT-Mind-Map/` | 1.7 MB | Private vault; only approved content goes out through a release |
| `.venv/` | 208 MB | Python environment |
| `ikm/web/node_modules/` | 197 MB | Node dependencies |
| `ikm/workdir/` | 32 MB | Pipeline state, parsed notes, derivados, releases |
| `ikm/api_release/` | 4.7 MB | API release copy |
| `ikm/deploy/ikm/`, `ikm/deploy/release/` | 5 MB | Deploy copies |
| `ikm/web/dist/` | 6 MB | Frontend build output |
| `ikm/web/.vercel/`, `test-results/` | small | Deploy link and e2e output |
| `ikm/_local/` | small | One-off scripts and logs moved out of the way |
| `it-concept-map/config.yaml` | small | Secrets (Groq/NotebookLM) |
| `it-concept-map/workdir/**` | varies | Pipeline artifacts |
| `.opencode/`, `.agents/` | small | Local agent configuration |
| `__pycache__/`, `.pytest_cache/`, `.ruff_cache/` | small | Caches |

---

## 4. Rules going forward

1. **The vault never goes to the remote.** It is the private source; the
   release in `ikm/web/public/release/` is the approved, derived copy.
2. **Secrets never go to the remote.** `config.yaml`, `.env*`, keys. Use
   `config.example.yaml` as a template with empty values.
3. **Generated artifacts are not source.** `workdir/`, `releases/`, `dist/`,
   `test-results/`, deploy copies: they can be rebuilt.
4. **Local one-offs go to `_local/`** (ignored), not to the project root.
5. **New product code goes to its plane**: `ikm/contracts`, `ikm/content`,
   `ikm/api`, `ikm/web`, `ikm/eval`, `ikm/tests`.
6. **Documentation goes to `docs/`** (or `ikm/docs/` for layer-level docs).
7. **v1 is legacy.** Fix it only when asked; do not grow it.

---

## 5. Known pending cleanups (need an owner decision)

- **Git history contains old secrets.** `CHANGELOG.md` records a server
  password and Groq keys in commits `a6f3027`, `a64ef73`, `85e17a6`, `9c44ef9`,
  `721aa6a` of the public repo. The current tree is clean, but history is not:
  rotate the credentials, purge the history or make the repo private.
- **Tracked test artifacts in v1:** `it-concept-map/test_backup/` (32 temp
  files) and `it-concept-map/workdir/` (`audit.csv`, `audit_summary.md`,
  `run.jsonl`). They are generated, not source.
- **Inconsistent agent config:** root `.opencode/` is ignored, but
  `it-concept-map/.opencode/` (13 files) and one `ikm/.opencode` file are
  tracked. Decide one policy.
- **Empty leftover folder:** `ikm/.git/` is empty; git resolves to the parent
  repo. It confuses tools and should be removed.
- **README drift:** fixed in the same pass as this file.
- **Fake AWS key in a fixture:** `ikm/fixtures/vault/01 - Area A/03 - Gamma.md`
  contains `AKIA1234567890ABCDEF` to exercise the secret scanner. GitHub secret
  scanning may flag it; it is not a real credential.

---

## 6. How to verify

```powershell
# What the remote would receive
git ls-files | Measure-Object                      # total tracked
git ls-files IT-Mind-Map | Measure-Object          # must be 0
git ls-files data | Measure-Object                 # sources (decision pending)

# What is local only
git status --ignored --short | Select-String '^!!'

# Current working tree state
git status --short
```
