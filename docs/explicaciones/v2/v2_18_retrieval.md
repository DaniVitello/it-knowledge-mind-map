# v2_18 — Retrieval: finding the right pieces of the map

> `ikm/api/retrieval/entities.py`, `bm25.py`, `graph_expand.py`,
> `journey_expand.py`.

---

## 1. What it is for

Before the model can answer, someone must choose a few thousand tokens of context out of the whole knowledge base. That is retrieval:

```
question
   ├─ entities: which concepts are mentioned?
   ├─ BM25: which chunks share its words?
   ├─ graph expansion: what do those concepts connect to, and why?
   └─ journey expansion: did the author live something related?
```

Analogy: a librarian. First they recognize the subject you named (entities), then they pull the matching books (BM25), then they fetch the books those reference (graph), then your own notes about doing it (journey).

---

## 2. When it runs

Inside the chat orchestrator, between scope validation and prompt assembly:

```
limits (cheap) ──► retrieval ──► prompt ──► LLM ──► verify
```

---

## 3. How it is resolved

### 3.1 Entity linking (`entities.py`)

```python
def _normalizar(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().strip()

def enlazar_entidades(pregunta, conceptos):
    pregunta_n = _normalizar(pregunta)
    for c in conceptos:
        title_n = _normalizar(c.title)
        if title_n and title_n in pregunta_n:  # exact-ish: substring
            add(c.uid)
        for alias in c.aliases:
            if _normalizar(alias) in pregunta_n:
                add(c.uid)
```

- Accents and case are ignored (`NFKD` + strip combining marks).
- Matching is by substring: "HTTP" matches inside "HTTP/2".
- A concept with a very short title (e.g. "UI") can match inside unrelated words. There is no word-boundary check.
- `_levenshtein` exists for edit-distance matching (the docstring mentions it), but it is not used yet.

### 3.2 BM25 (`bm25.py`)

Standard BM25 over the chunks:

```
score(q, d) = Σ_t idf(t) · tf(t,d)·(k1+1) / (tf(t,d) + k1·(1 − b + b·|d|/avgdl))
k1 = 1.5, b = 0.75
```

- The index is built in memory from the chunks (`_build`): document frequencies, idf, lengths.
- `buscar(query, top_k=20)` returns only chunks with a positive score, sorted descending.
- It rebuilds the index for every `buscar_bm25` call. The release already contains a precomputed lexical index (C8), but this module does not use it: it recomputes from the chunk texts. Correct, but redundant work per request.

### 3.3 Graph expansion (`graph_expand.py`)

Builds an **undirected** adjacency (a relation can be navigated both ways) and a lookup of relation explanations for both directions.

Two entities:
- BFS from the first to the second, collecting up to 5 simple paths of at most 3 hops (`len(path) >= 4` stops).
- For each path, each hop emits a `relation` item with its explanation text.

One entity:
- The top-5 neighbors by degree, with their relation explanations.

Then it gathers chunks of "involved" concepts:

```python
involved_uids = set(entidades)
for r in relaciones:
    if su in involved_uids or tu in involved_uids:
        involved_uids.add(su); involved_uids.add(tu)
for ch in chunks:
    if ch.entity_uid in involved_uids:
        resultado.append({"type": "chunk", "chunk": ch})
```

Note that `involved_uids` grows while iterating, so it can pull in a whole connected component. For a dense graph this can return many chunks; the orchestrator's token budget trims them later.

### 3.4 Journey expansion (`journey_expand.py`)

```python
record_uids = links.get(uid, [])          # journey/links.json: concept -> records
for ruid in record_uids[:2]:
    reg = registros_por_uid.get(ruid)
    chunk_text = f"Registro: {titulo}\nDescripcion: {description}\nDecisiones: ..."
```

At most 2 records total, summarized into text. This is what lets the answer say "you used this in project X" instead of being generic.

---

## 4. Why this way and not another

**Why BM25 instead of embeddings?** It is deterministic, free, needs no model and is explainable (you can see which terms matched). Embeddings are a deferred feature, activated only if the evaluation proves BM25 insufficient.

**Why entity linking before BM25?** Because lexical search alone misses the *structure*: a question about "HTTP and TCP" should bring the relation between them, not just chunks containing both words. Entities are the anchor for graph expansion.

**Why expand through the graph?** The vault's value is in its connections. Retrieving only the directly matching chunks ignores the curated relations. The graph expansion brings the neighbors and their explanations.

**Why expand to the Journey?** Because it is the personal layer: the same concept may have been lived in a project. It is capped at 2 records to avoid flooding the context.

**Why normalize accents?** The vault mixes Spanish/English and accent usage ("métrica"/"metrica"). Normalizing makes matching robust.

---

## 5. Pseudocode

```text
retrieve(question, concepts, relations, chunks, journey_links, records):
    entities = []
    q = normalize(question)
    for c in concepts:
        if normalize(c.title) in q or any(normalize(alias) in q for alias in c.aliases):
            entities.append(c.uid)

    lexical = bm25_top(chunks, question, k=20)

    graph_items = []
    adjacency = undirected(relations)
    if len(entities) >= 2:
        paths = BFS(entities[0], entities[1], max_hops=3, max_paths=5)
        for path in paths:
            for hop in path:
                graph_items.append(relation_explanation(hop))
    elif len(entities) == 1:
        for neighbor in top_5_by_degree(entities[0]):
            graph_items.append(relation_explanation(entities[0], neighbor))

    involved = closure(entities, relations)
    graph_chunks = [ch for ch in chunks if ch.entity_uid in involved]

    journey_items = []
    for entity in entities:
        for record_uid in journey_links.get(entity, [])[:2]:
            journey_items.append(summarize(records[record_uid]))
        break  # result is capped at 2 overall

    return trim_to_budget(lexical, graph_items, graph_chunks, journey_items, 2200 tokens)
```

---

## 6. Annotated real code

Substring entity matching, powerful but blunt:

```python
# ikm/api/retrieval/entities.py
if title_n and title_n in pregunta_n:
    resultado.append(uid)
    vistos.add(uid)
    continue
```

The BM25 score:

```python
# ikm/api/retrieval/bm25.py
numerator = tf * (k1 + 1)
denominator = tf + k1 * (1 - b + b * (dl / self.avg_dl)) if self.avg_dl > 0 else 1
score += idf * (numerator / denominator)
```

The transitive closure that grows while iterating:

```python
# ikm/api/retrieval/graph_expand.py
if su in involved_uids or tu in involved_uids:
    involved_uids.add(su)
    involved_uids.add(tu)
```

---

## 7. Edge cases and failure modes

- **Short titles match inside words**: no word boundaries; "UI" can match "build". Normalization helps with accents, not with this.
- **Same title in several areas**: every concept with that title is linked (no disambiguation), which may bloat the context.
- **`_levenshtein` unused**: edit-distance matching is described in the docstring but not implemented in the flow.
- **BM25 rebuilt per request**: O(chunks) each time. A prebuilt index (already in the release) would be cheaper.
- **Graph expansion transitive closure**: on a dense component, "involved" can become nearly the whole graph; the budget trim is what saves the context.
- **BFS `visited` set is unused**: paths are kept simple by `neighbor not in path`, but the same node can be enqueued many times, which is exponential in the worst case for dense graphs (bounded here by max 3 hops and 5 paths).
- **Journey `kind` may be a list of enums**: the f-string would render Python enum reprs. Cosmetic.
- **Empty chunks**: BM25 returns nothing; the orchestrator must handle an empty context.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_chat.py -q

# Try retrieval evaluation
py -m ikm.eval.retrieval
```

The eval module measures recall@8 on the golden question set, which is the real test of whether retrieval chooses well.

---

## 9. What this means for the product

**What it protects:** answer quality. A model can only be as good as the context it receives.

**What to watch when changing it:**
- Measure with the eval before/after any change (entity matching, k1/b, graph hops).
- Keep retrieval deterministic: same question + same release = same context.
- Watch the context budget: more is not better.

**Known limits:**
- No embeddings, no synonyms, no word-boundary matching.
- BM25 is recomputed per request.
- Graph expansion can over-fetch on dense components.
