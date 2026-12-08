# v2_19 — Verify: checking the model's answer against the evidence

> `ikm/api/verify/verifier.py`.

---

## 1. What it is for

A language model can produce a beautiful answer with a source that does not exist, a relation that was never curated, or an action pointing to a node outside the release. Verification is the deterministic filter between the model and the user.

It implements the V1–V10 rules of the design, in spirit:

| Rule | Intent | Implemented as |
|---|---|---|
| V1 | schema | it is a dict with a `blocks` list |
| V2 | sources must be in the retrieved set | filter source ids |
| V3 | documented block needs a valid source | remove or downgrade |
| V4 | relation claim must reference a real relation | downgrade to inferred |
| V5 | derived/stale never documented | not implemented here |
| V6 | journey claim must match a real record | remove unknown |
| V7 | UI actions use real uids and allowed types | allowlist + uid check |
| V8 | no URLs except Source ones | strips URLs from text |
| V9 | language and length | truncates to 2000 chars |
| V10 | declare when the context does not cover | left to the prompt |

Analogy: a fact-checker with a red pen. They cannot write the article, but they can delete the sentence that claims a source that does not exist.

---

## 2. When it runs

```
LLM output (blocks + basis + sources + claims + actions)
        │
        ▼
ResponseVerifier.verificar
        │
        ▼
corrected answer ──► composed response to the user
```

If the model is unavailable, the orchestrator degrades to retrieval-only and this step is skipped or fed an empty answer.

---

## 3. How it is resolved

### 3.1 The verifier knows two things

```python
class ResponseVerifier:
    def __init__(self, release, retrieved_chunks):
        self.release = release
        self.retrieved_chunks = retrieved_chunks
        self.retrieved_ids = {chunk_id for each chunk}
        self.valid_concept_uids = set()
        self.valid_relation_uids = set()
        self.valid_record_uids = set()
        self._load_valid_uids()
```

The retrieved set is the evidence the model was allowed to use. Anything not in it is not a valid source.

### 3.2 What `_load_valid_uids` actually loads

```python
try:
    graph = self.release.load_json("graph.json")
    for node in graph.get("nodes", []):
        self.valid_concept_uids.add(node["uid"])
except Exception:
    pass
```

Only concept uids are loaded (from `graph.json` nodes). `valid_relation_uids` and `valid_record_uids` are never populated. Consequences:

- V4 (relation claims) cannot succeed: a documented relation claim with a uid is always downgraded to `inferred`.
- V6 (journey claims) cannot succeed: a journey claim with a `record_uid` is always removed.

This is a real gap between the rule's intent and the current data available to the verifier.

### 3.3 V2/V3: sources and documented blocks

```python
for block in blocks:
    sources = block.get("sources", [])
    block["sources"] = [s for s in sources if s in self.retrieved_ids]

for block in blocks:
    if block.get("basis") == "documented" and not block.get("sources"):
        text = block.get("text", "")
        if re.search(r"\bc_[A-Z0-9]+\b", text):
            blocks.remove(block)
        else:
            block["basis"] = "general"
```

Policy: a "documented" claim without surviving sources is either deleted (if it mentions a concrete concept uid) or honestly relabeled "general". It never stays "documented" on faith.

### 3.4 V8/V9: text hygiene

```python
text = re.sub(r"https?://[^\s]+", "", text)   # V8
if len(text) > 2000:
    block["text"] = text[:2000]               # V9
```

V8 removes **all** URLs from block text, including legitimate source URLs. The intent (per the comment) was "except Source ones", but Source URLs live in the `sources` field, not in the prose, so stripping them from the text is defensible; still, it is a blunt instrument.

V9 does not check the language; it only caps the length.

### 3.5 V7: actions and suggestions

Only these action types survive:

```python
("highlight_nodes", "open_concept", "open_record", "open_relation", "open_view", "start_tour")
```

and every uid in `payload.uids` must exist in the release (again, only concept uids are known). An action with an empty uid list is kept. Suggestions are kept if their uid is valid or absent.

This is what guarantees "no action points to a destination that does not exist" for the concept case.

---

## 4. Why this way and not another

**Why deterministic checks instead of asking the model to check itself?** Because self-verification is not verification. A regex over uids and a set membership test are reproducible and cannot be talked into approving something.

**Why remove rather than rewrite?** The verifier is not an author. Deleting a bad claim or downgrading its basis is safe; rewriting would require another model and another verification.

**Why keep blocks without a basis?** The contract allows general answers; the verifier only enforces that provenance labels are truthful.

**Why does V3 downgrade to "general" instead of deleting?** Because the information may still be useful and honest as general knowledge. Deleting everything without a source would make the chatbot useless outside the KB.

---

## 5. Pseudocode

```text
verify(answer, retrieved_chunks, release):
    if answer is not a map: return {blocks: [], degraded: true}
    retrieved = set(chunk ids)
    valid_concepts = uids from release graph nodes
    valid_relations = {}      # not loaded
    valid_records = {}        # not loaded

    for block in answer.blocks:
        block.sources = [s for s in block.sources if s in retrieved]

    for block in answer.blocks:
        if block.basis == "documented" and block.sources is empty:
            if block.text mentions "c_...": remove block
            else: block.basis = "general"

    for claim in answer.relation_claims:
        if claim.basis == "documented" and claim.relation_uid not in valid_relations:
            claim.basis = "inferred"

    for claim in answer.journey_claims:
        if claim.record_uid not in valid_records: remove claim

    answer.ui_actions = [
        action for action in answer.ui_actions
        if action.type in ALLOWED and all(uid valid for uid in action.payload.uids)
    ]
    answer.suggestions = [s for s in answer.suggestions if valid or no uid]

    for block in answer.blocks:
        block.text = remove_urls(block.text)
        block.text = block.text[:2000]

    return answer
```

---

## 6. Annotated real code

The source filter, the core of V2:

```python
# ikm/api/verify/verifier.py
sources = block.get("sources", [])
if isinstance(sources, list):
    block["sources"] = [s for s in sources if s in self.retrieved_ids]
```

The honest downgrade:

```python
if basis == "documented" and not sources:
    text = block.get("text", "")
    if re.search(r"\bc_[A-Z0-9]+\b", text):
        blocks.remove(block)
    else:
        block["basis"] = "general"
```

The action allowlist:

```python
if atype not in ("highlight_nodes", "open_concept", "open_record", "open_relation", "open_view", "start_tour"):
    continue
```

---

## 7. Edge cases and failure modes

- **Removing while iterating**: `blocks.remove(block)` inside `for block in blocks` skips the next element. The same happens with `journey_claims.remove(jc)`. A two-pass filter (`[b for b in blocks if ...]`) would be correct.
- **Empty valid relation/record sets**: V4 downgrades every documented relation claim; V6 removes every journey claim with a uid. Correct per the code, wrong per the intent.
- **V8 strips every URL**, including useful ones.
- **V9 is not a language check** despite its label.
- **V5 and V10 are not implemented here**: V5 is delegated to the release loader, V10 to the prompt.
- **Release None**: no valid uids; every uid-bearing action/claim is filtered out.
- **Chunks as models or dicts**: handled by `getattr`/`dict` fallbacks.
- **`blocks` not a list**: replaced by an empty list.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_verify.py -q
```

The tests are the specification: a documented block with a fake source, an action with an unknown uid, a URL in the text. Read them before changing a rule.

---

## 9. What this means for the product

**What it protects:** trust in the chatbot's labels. "Documented" means the release supports it; "general" means the model's own knowledge. The verifier is what makes that distinction more than a promise.

**What to watch when changing it:**
- Populate `valid_relation_uids` and `valid_record_uids` from the release if you want V4/V6 to do their intended job.
- Replace in-loop removals with filters.
- Keep it deterministic and test-driven.

**Known limits:**
- V5/V10 not enforced here.
- Partial uid sets.
- Blunt URL removal.
