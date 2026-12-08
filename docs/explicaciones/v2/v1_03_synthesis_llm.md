# v1_03 — Synthesis and LLM: from raw material to a study guide

> `it-concept-map/synthesis/synthesis.py`, `llm/prompts.py`, `llm/llm_groq.py`.

---

## 1. What it is for

Research returns raw answers and sources. Synthesis turns them into the note that will be written into the vault's AI block: a study guide with the 10 contract sections.

Three pieces:

- **prompts** (`build_prompt`): the instructions given to the model.
- **the adapter** (`groq_llm`): how the model is actually called (Groq, OpenAI-compatible).
- **the phase** (`SynthesisPhase`): reads research artifacts, builds the prompt, calls the model, parses sections, persists `synthesis.json`, moves the state forward.

Analogy: prompts are the recipe, the adapter is the oven, the phase is the cook who checks the ingredients, bakes, and plates the result.

---

## 2. When it runs

```
research done (researched)
      │
      ▼
SynthesisPhase.run ──► synthesis.json ──► validation
```

---

## 3. How it is resolved

### 3.1 The prompt

`build_prompt(concept, raw, sources, area_context)` assembles:

- **Role and context**: "Sos {roles} y un excelente docente", the area framing,
  style example, response mode and the context questions.
- **Concept data**: title, area, author's key ideas, connected concepts, volatility.
- **Available sources**: `source_id: title (url)`.
- **Research answers**: grouped by a/b/c with their qid.
- **Non-negotiable rules**: use only notebook sources; never write "(sin verificar)"
  or "??" in the visible text; invent no URLs/versions/dates/statistics; context
  before definition; 20/80 principle; no endless lists; mention connected
  concepts by name; clear Spanish with English technical terms; exact `##`
  headings, no intro or outro; correct accents; max 6000 chars; cite source URLs
  for verifiable claims.
- **Per-section guide**: what each of the 10 sections must contain (Objetivo in
  first person, 3–5 key ideas, exactly 5 review questions...).

The 10 sections are the contract that validation will later enforce.

### 3.2 The Groq adapter

```python
GROQ_KEYS = _load_keys()          # config.yaml first, then env / User env
GROQ_MODEL = "openai/gpt-oss-120b"

async def groq_llm(prompt: str) -> str:
    payload = {model, messages: [system, user], temperature: 0.3, max_tokens: 4096}
    for attempt in range(len(GROQ_KEYS) + 1):
        req = Request(... Authorization: Bearer current_key ...)
        try:
            return await loop.run_in_executor(None, _do_request)
        except HTTPError as exc:
            if exc.code == 429:
                if rotate_key(): continue
                await asyncio.sleep(65); current = 0; continue
            raise
```

Design choices:

- keys from `config.yaml` first (project-local), then environment;
- rotation on 429, and a 65 s wait when all keys are in cooldown;
- the blocking `urllib` call runs in an executor so the event loop is not blocked;
- a browser-like User-Agent (some providers reject the default `urllib` one).

### 3.3 The phase

```python
# fail-fast: no synthesis without research
if not raw.get("answers"): raise RuntimeError("No hay investigación previa")
if not sources.get("sources"): raise RuntimeError("No hay fuentes registradas")

area_ctx = areas_mod.resolve_for_concept(...)
prompt = build_prompt(concept, raw, sources, area_context=area_ctx)
markdown = await self._call_llm(prompt)
markdown = re.sub(r'\s*\(sin verificar\)', '', markdown)
markdown = re.sub(r'\s*\?\?', '', markdown)
```

Then it parses `## ` headings into a `sections` dict, backs up any previous
`synthesis.json` when forced, validates the artifact schema and writes it
atomically.

The post-processing that removes uncertainty markers deserves attention: the
prompt *forbids* them, and the code *removes* any that slipped through. The
intent is "omit unsupported claims, never show uncertainty markers". The risk
is that a marker signaling missing evidence disappears instead of being
recorded; validation has no way to know a claim was dropped.

---

## 4. Why this way and not another

**Why are prompts centralized in one module?** They are versioned behavior (`PROMPT_VERSION = "1.0.0"`), stored with the synthesis artifact. A/B changes and regressions become traceable.

**Why an adapter instead of calling Groq inside the phase?** So the phase takes any callable (`llm`), sync or async. Tests use a fake; production uses Groq; another provider is another function.

**Why fail-fast on missing research/sources?** A synthesis without evidence would invent content, which the whole design forbids.

**Why parse sections into a dict?** Validation checks them by canonical name, the writer renders the markdown, and the UI can index them.

**Why max 6000 chars in the prompt if validation allows 14000?** The prompt is a soft target (good notes), validation is a hard cap (safety). They are different limits for different purposes.

---

## 5. Pseudocode

```text
SynthesisPhase.run(concept):
    state = load or new
    if state in (synthesized..completed) and synthesis.json exists and not force:
        return cached
    if state not in (researched, failed): error unless force
    transition(state, synthesized); save

    raw = read(raw_research.json) or {}
    sources = read(sources.json) or {}
    if not raw.answers: fail "no research"
    if not sources.sources: fail "no sources"

    area_ctx = resolve_area_context(concept)
    prompt = build_prompt(concept, raw, sources, area_ctx)

    try:
        markdown = call(llm, prompt)     # sync or async
        markdown = remove("(sin verificar)", "??")
    catch:
        transition(state, failed); save; raise

    sections = group by "## "
    backup previous if force
    validate(synthesis artifact)
    write synthesis.json atomically
    save state with synthesis_path
```

---

## 6. Annotated real code

The section contract:

```python
# llm/prompts.py
CONTRACT_SECTIONS = [
    "Objetivo", "Ideas clave", "CA3mo funciona", "Detalles", "Ejemplo mA-nimo",
    "Errores comunes", "Estado actual", "Conexiones", "Ruta de estudio",
    "Preguntas de repaso",
]
```

`CA3mo` and `mA-nimo` are mojibake: the file contains encoding-corrupted Spanish
("Cómo", "mínimo"). The model is asked to output these literal headings, while
the validator (`validation.py`) requires the correctly accented `"Cómo funciona"`
and `"Ejemplo mínimo"`. This is a real inconsistency: a note that follows the
prompt literally will fail section validation. The same corruption appears
elsewhere in the prompt (`RespondAc`, `A?`, `GUA`).

Key rotation:

```python
# llm/llm_groq.py
except urllib.error.HTTPError as exc:
    if exc.code == 429:
        if _rotate_key(): continue
        await asyncio.sleep(65)
        _current_key_idx = 0
        continue
    raise
```

The two post-processing lines:

```python
# synthesis/synthesis.py
markdown = _re.sub(r'\s*\(sin verificar\)', '', markdown)
markdown = _re.sub(r'\s*\?\?', '', markdown)
```

---

## 7. Edge cases and failure modes

- **No LLM passed**: `RuntimeError("No se proporciono LLM para la sintesis")`.
- **No research/sources**: fail-fast with a clear message.
- **All Groq keys rate-limited**: waits 65 s and retries; a batch can look hung for a minute.
- **Keys loaded at import time**: a key added to the environment later is not seen until the process restarts.
- **Model returns fewer sections**: validation catches the missing ones.
- **Mojibake headings**: the prompt/validator mismatch described above.
- **`(sin verificar)` removed**: uncertainty disappears from the visible text.
- **Invalid LLM output (not markdown)**: parsed into an empty section map; validation rejects it.

---

## 8. How to verify it yourself

```powershell
cd it-concept-map
py -m pytest test/test_synthesis.py -q

# Inspect a stored synthesis
Get-Content workdir/concepts/<id>/synthesis.json -Raw | ConvertFrom-Json |
  Select-Object concept_id, prompt_version, @{n='sections';e={$_.sections.PSObject.Properties.Name}}
```

---

## 9. What this means for the product

**What it protects:** every generated note is grounded in research and structured by the same contract.

**What to watch when changing it:**
- Fix the mojibake in `CONTRACT_SECTIONS` (it is a one-line change with real consequences).
- Version prompts when you change them.
- Do not remove uncertainty markers without recording why.

**Known limits:**
- One provider, synchronous HTTP in an executor.
- No retry for non-429 errors.
- The prompt asks for 10 sections but validation is the real enforcer.
