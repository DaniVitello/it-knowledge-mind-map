# v2_11 — C8 Derivados: everything the consumers need, precomputed

> `ikm/content/derived_data.py`.

---

## 1. What it is for

The release is not only the concepts. The site needs search data and graph
coordinates; the chatbot needs text fragments (chunks) and a lexical index.
Computing those in the browser or on every request would be slow. C8 computes
them once, deterministically, and stores them in the release.

Four artifacts:

| Function | Artifact | Consumer |
|---|---|---|
| `generate_chunks` | `chunks.json` | API retrieval, LLM context |
| `generate_bm25_index` | BM25 index | API retrieval |
| `generate_client_index` | `client-index.json` | frontend search |
| `compute_graph_positions` | `graph-positions.json` | frontend graph layout |

No model is called. Everything is deterministic: stable order, no dates, no
random seeds.

---

## 2. When it runs

```
C7 gate PASSED
      │
      ▼
C8 derivados ──► derived artifacts
      │
      ▼
C9 package (writes the release)
```

---

## 3. How it is resolved

### 3.1 Chunking: one chunk per section

```python
SECCIONES_CONTRATO = ["objetivo", "ideas_clave", ..., "preguntas_repaso"]
TOKENS_POR_CHUNK = 400
SOLAPAMIENTO = 50
```

For each concept and each contract section with text:

- `preguntas_repaso` is skipped: it is a question, not an explanation, and
  would pollute retrieval.
- Long sections are split into ~400-token windows with 50 tokens of overlap,
  so an answer spanning a boundary is still findable.
- Each chunk gets an id `{uid}#{section}#{n}` and a header:

```python
"text": f"Concepto: {titulo} | Area: {area_uid or ''} | Seccion: {seccion}\n{sub}"
```

The header is what lets a chunk be understood out of context: when the LLM
receives it, it knows which concept and section it belongs to.

`content_hash` is the sha256 of the chunk body: it detects changes and supports
citation.

### 3.2 BM25 index

```python
df[t] = number of documents containing t
idf[t] = log((n - df + 0.5) / (df + 0.5) + 1)
postings[t] = [[doc_index, term_frequency], ...]
avg_dl = average document length
```

This is the standard BM25 (k1=1.2, b=0.75 are applied at query time by the API).
It is stored as data, not as a Python object: the API can load it from the
release without rebuilding.

Why BM25 at all: it is a strong, cheap, explainable baseline that needs no
model, no GPU and no embeddings. Embeddings are a deferred feature, activated
only if BM25 + graph expansion fails the evaluation threshold.

### 3.3 Client search index

A compact list of `{chunk_id, entity_uid, area_uid, section, text[:200]}`. The
browser needs enough to show search results and navigate, not the full text
(the concept page loads the full concept on demand). Truncating to 200 chars
keeps the release small.

### 3.4 Graph positions: deterministic phyllotaxis

```python
RADIO_CENTROS = 560.0
PASO_PHYLLOTAXIS = 26.0
ANGULO_AUREO = math.pi * (3.0 - math.sqrt(5.0))
```

Layout algorithm:

1. Group concepts by area.
2. Sort areas alphabetically; place each area center on a big circle
   (`560 * [cos, sin]` of `2π * i / n`).
3. Inside each area, sort uids; place concept `i` at
   `r = 26 * sqrt(i + 0.5)`, `theta = i * golden_angle`.

The golden angle distributes points evenly without overlap (the same pattern
sunflower seeds use). Because everything is sorted, the same input produces the
same coordinates on every machine.

Then it computes each node's degree from the relations and emits:

```json
{"nodes": [{"uid", "title", "slug", "area_uid", "grado", "x", "y"}],
 "edges": [{"uid", "source", "target"}]}
```

The frontend can render immediately with these positions and then run a live
force layout on top (which is what the current 2D graph does).

---

## 4. Why this way and not another

**Why chunk by section instead of fixed windows over the whole note?** Because
sections are semantic units and the contract already defines them. A citation
can point to "HTTP > como_funciona#2", which is meaningful to a human. Fixed
windows would cut across topics.

**Why overlap?** A definition split by a window boundary would be lost by both
halves. 50 tokens of overlap is cheap insurance.

**Why store the BM25 index instead of computing it at startup?** Startup must be
fast and the release immutable. Precomputing also makes the retrieval
reproducible: the same release yields the same index.

**Why precompute graph positions?** The graph has hundreds of nodes; a force
simulation needs iterations. Starting from a good deterministic layout makes the
first render instant and stable, and gives the 3D view a sane initial camera.

**Why no embeddings?** They add a model, a dependency, cost and non-determinism.
The design defers them until the evaluation proves BM25 is not enough.

---

## 5. Pseudocode

```text
generate_chunks(concepts):
    chunks = []
    for concept in concepts:
        for section in CONTRACT_SECTIONS:
            text = concept.sections[section]
            if not text or section == "preguntas_repaso": continue
            for n, part in enumerate(split(text, 400, overlap=50)):
                chunks.append({
                    chunk_id: uid + "#" + section + "#" + n,
                    entity_uid: uid,
                    section: section,
                    text: "Concepto: T | Area: A | Seccion: S\n" + part,
                    content_hash: sha256(part),
                })
    return chunks

bm25(chunks):
    docs = [tokenize(c.text) for c in chunks]
    df = count of docs containing each token
    idf[t] = log((n - df + 0.5) / (df + 0.5) + 1)
    postings[t] = [[doc, tf]]
    return {doc_count, avg_dl, idf, postings, chunk_ids}

graph_positions(relations, concepts):
    by_area = group concepts by area
    for each area in sorted(by_area):
        center = circle_radius * [cos, sin](angle by index)
        for i, uid in enumerate(sorted(uids)):
            r = step * sqrt(i + 0.5)
            theta = i * golden_angle
            position[uid] = center + [r cos theta, r sin theta]
    degree = count endpoints in relations
    return {nodes: [...], edges: [...]}
```

---

## 6. Annotated real code

The chunk header, which makes a fragment self-describing:

```python
# ikm/content/derived_data.py
"text": f"Concepto: {titulo} | Area: {area_uid or ''} | Seccion: {seccion}\n{sub}",
```

The BM25 idf, the standard formula:

```python
idf[t] = math.log((n - d + 0.5) / (d + 0.5) + 1)
```

The determinism trick, repeated three times: sort the areas, sort the uids,
round the coordinates:

```python
areas_orden = sorted(por_area.keys())
uids = sorted((_campo(c, "uid") for c in por_area[area]))
"x": round(cx + r * math.cos(theta), 2),
```

The golden-angle spiral:

```python
r = PASO_PHYLLOTAXIS * math.sqrt(i + 0.5)
theta = i * ANGULO_AUREO
```

---

## 7. Edge cases and failure modes

- **`sections` is a Pydantic model, not a dict**: the code does
  `if not isinstance(sections, dict): sections = {}`, so a `Concept` object
  passed directly produces **zero chunks silently**. Callers must pass
  `model_dump()`ed concepts (the release build does). This is a sharp edge.
- **Tokenization loses punctuation and formatting**: `_split_into_chunks`
  tokenizes with `\w+` and rejoins with spaces. BM25 does not care, but the
  LLM-facing chunk text is less readable than the original prose.
- **Section shorter than the window**: one chunk with the whole text.
- **Empty sections**: skipped.
- **Concept without area**: grouped under `"sin-area"` in the layout.
- **No concepts**: BM25 returns an empty index instead of dividing by zero.
- **Duplicate relation endpoints**: degree counts each endpoint occurrence;
  edges are emitted as given (dedup happens earlier in C4).

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_l1_content.py -k derivados -q

# Inspect the release artifacts
Get-Content ikm/workdir/releases/*/chunks.json -Raw | ConvertFrom-Json |
  Measure-Object -Property Count

Get-Content ikm/workdir/releases/*/graph-positions.json -Raw | ConvertFrom-Json |
  Select-Object -ExpandProperty nodes | Select-Object -First 5
```

Expected on the real vault: 2295 chunks (as recorded in `PROJECT_STATE_v2.md`).

---

## 9. What this means for the product

**What it protects:** consistency. The site's graph, the search and the chatbot's context all come from the same derived data.

**What to watch when changing it:**
- Changing the chunk size/overlap changes retrieval quality: re-run the eval.
- Changing the layout changes the initial position of every node.
- Keep it deterministic: any dict iteration must be sorted.

**Known limits:**
- Chunk splitting is token-based and loses formatting.
- The client index truncates text at 200 chars.
- BM25 is lexical: synonyms ("auth" vs "authentication") are handled by entity linking in the API, not here.
