# v2_07 — C4 Relations: type and explanation without guessing

> `ikm/content/relations.py`.

---

## 1. What it is for

C3 produced relations with no meaning: `untyped`, no explanation. C4 adds two
things to each relation:

- a **type** (one of 8, or `untyped`),
- an **explanation** with a **status** (`quoted`, `authored`, `derived`,
  `reviewed`, `stale`).

And it does one structural cleanup: **collapsing reciprocal pairs**.

Analogy: C3 drew arrows between books; C4 reads the sentence around each arrow
and writes "this book *depends on* that one, per the author's own words on page
X" — or honestly writes "unknown" when the sentence says nothing.

---

## 2. When it runs

```
C3 graph (Relation[] untyped)
      │
      ▼
C4 relations ──► typed/explanied Relation[]
      │
      ▼
C7 gate (checks refs) ──► C8 derivados ──► C9 package
```

The dedup step (`colapsar_reciprocas`) runs before the release is assembled, so
the published graph has one connection per pair.

---

## 3. How it is resolved

### 3.1 Type: explicit marks only

```python
MARCAS_TIPO = {
    "depends_on": ["depende de", "depends on", "depende"],
    "uses": ["usa", "uses", "utiliza"],
    "implements": ["implementa", "implements"],
    "communicates_with": ["se comunica con", "communicates with", "comunica"],
    "complements": ["complementa", "complements"],
    "prerequisite": ["prerequisito", "prerequisite", "requiere"],
    "specializes": ["especializa", "specializes", "es un tipo de"],
    "applied_in": ["se aplica en", "applied in", "aplicado en"],
}

def _detectar_tipo_explicito(oracion: str) -> Optional[str]:
    oracion_n = _normalizar(oracion)
    for tipo, marcas in MARCAS_TIPO.items():
        for marca in marcas:
            if marca in oracion_n:
                return tipo
    return None
```

If the sentence contains an explicit phrase, the type is set with
`type_basis = explicit`. Otherwise:

```python
rel.type = RelationType.untyped
rel.type_basis = TypeBasis.none
```

The rule is the philosophical core of the project: **never infer a type
without review**. A wrong `depends_on` is worse than an honest `untyped`,
because the UI would present a guess as knowledge.

### 3.2 Explanation: quoted from the source sentence

```python
def extraer_quoted(rel, oracion, seccion):
    texto = _extraer_quoted(oracion, seccion)   # "[Section] sentence"
    if texto:
        rel.explanation = Explanation(
            text=texto,
            status=ExplanationStatus.quoted,
            evidence_chunk_ids=[],
        )
```

`quoted` means: this text is a literal fragment of the vault. The section is
included so a reader knows where it came from. This is the cheapest, most
trustworthy explanation: no model, no invention.

The other statuses exist in the contract for later:

| Status | Meaning | Implemented? |
|---|---|---|
| `quoted` | literal fragment from the vault | yes |
| `authored` | explicit structured explanation in the vault | contract only |
| `derived` | model draft, not reviewed | stub (`generar_borrador`) |
| `reviewed` | human approved | contract only |
| `stale` | one of the notes changed after review | contract only |

### 3.3 Enriching relations

```python
def enriquecer_relaciones(relaciones, wikilinks_info):
    info_index = {}
    for info in wikilinks_info:
        clave = (info["source_uid"], info["target_uid"])
        if clave not in info_index:
            info_index[clave] = info
    for rel in relaciones:
        info = info_index.get((rel.source_uid, rel.target_uid), {})
        asignar_tipo(rel, info.get("oracion", ""))
        extraer_quoted(rel, info.get("oracion", ""), info.get("seccion", ""))
    return relaciones
```

If a pair is mentioned several times, the **first** mention wins. That keeps the
explanation deterministic (input order is stable).

### 3.4 Collapsing reciprocal pairs

The vault lists relations on both concept pages: if HTTP links to TCP, TCP's
page usually links back to HTTP. In the graph that is two directed edges, which
would render as a double line and double counts.

```python
def colapsar_reciprocas(relaciones):
    por_par = {}
    for r in relaciones:
        if r.source_uid == r.target_uid:
            continue
        clave = tuple(sorted((r.source_uid, r.target_uid)))
        por_par.setdefault(clave, []).append(r)

    out = []
    for clave in sorted(por_par):
        grupo = por_par[clave]
        a, b = clave
        base = next((r for r in grupo if r.source_uid == a), grupo[0])
        otro = next((r for r in grupo if r is not base), None)
        ...
        out.append(Relation(uid=uid_relacion(a, b), source_uid=a, target_uid=b, ...))
    return out
```

Design decisions inside:

- **Key = sorted pair**: `(A,B)` and `(B,A)` land in the same group.
- **Canonical direction = smaller uid → larger uid**: deterministic, independent
  of iteration order.
- **Prefer a typed relation** over `untyped`, and **prefer an explanation with
  text** over an empty one. Nothing is lost.
- **The resulting uid is recomputed for the canonical direction**, so the
  collapsed relation has a consistent identity.

Effect on the real vault: 913 directed edges → 472 unique connections.

---

## 4. Why this way and not another

**Why not ask an LLM to type every relation?** Cost, non-determinism and trust.
A model-typed relation would be a `derived` draft requiring human review
anyway. Explicit marks are free, deterministic and honest.

**Why is `quoted` the first explanation status?** Because the vault already
contains the explanation in prose: the sentence around the link. Extracting it
is zero-risk. Everything richer (`derived`, `authored`) can come later.

**Why collapse reciprocals instead of keeping both directions?** The curated
links in `## Relacionados` are symmetric by nature ("related to"). Displaying
two arrows for one mutual connection doubles the visual noise and the counts.
Direction is still preserved in the canonical form, and the original typed
info is merged, not discarded.

**Why does `cross_area` come from the base relation after collapsing?**
`cross_area` is symmetric (area A ≠ area B), so either direction gives the
same answer. It is safe.

---

## 5. Pseudocode

```text
enrich(relations, wikilink_info):
    index = first info per (source, target)
    for rel in relations:
        sentence, section = index.get((rel.source, rel.target), ("", ""))
        if explicit_mark(sentence):
            rel.type, rel.type_basis = mark_type, "explicit"
        else:
            rel.type, rel.type_basis = "untyped", "none"
        if sentence:
            rel.explanation = Explanation(
                text = "[" + section + "] " + sentence,
                status = "quoted")
    return relations

collapse_reciprocals(relations):
    groups = {}
    for r in relations:
        if r.source == r.target: continue
        groups[sorted_pair(r.source, r.target)].append(r)

    out = []
    for pair in sorted(groups):
        a, b = pair
        group = groups[pair]
        base = first r in group with source == a, else group[0]
        other = another r in group
        typed = base if base.type != "untyped" else (other if other typed)
        explanation = base.explanation with text, else other's
        out.append(Relation(uid = hash(a|b), source = a, target = b,
                            type = typed.type, explanation = explanation,
                            cross_area = base.cross_area))
    return out
```

---

## 6. Annotated real code

The honesty rule in two lines:

```python
# ikm/content/relations.py
rel.type = RelationType.untyped
rel.type_basis = TypeBasis.none
```

The pre-existing stub, documented as deferred:

```python
def generar_borrador(rel: Relation, conceptos: dict) -> Relation:
    """Diferido/priorizado: borrador con modelo (P2). Stub por ahora."""
    # Se implementara cuando haya presupuesto de revision humana.
    return rel
```

The canonical key that makes reciprocity collapse deterministic:

```python
clave = tuple(sorted((r.source_uid, r.target_uid)))
```

---

## 7. Edge cases and failure modes

- **No explanation available**: the relation stays without one; the UI shows
  "no explanation", which is honest.
- **Type marks in the wrong context**: "usa" inside a sentence that is not
  about the linked concept can mis-type a relation. It is a heuristic; the
  `type_basis = explicit` records that it came from text.
- **Multiple marks in one sentence**: the first type in `MARCAS_TIPO` iteration
  order wins (dict order). Deterministic, but not semantically prioritized.
- **Reciprocal pair with different types**: the typed one wins; the other type
  is lost. Accepted: no type is "merged".
- **Two mentions with different explanations**: the first wins.
- **Self-loop**: skipped in both C3 and the collapse.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests/test_relations_dedup.py ikm/tests/test_l1_content.py -q

# Count relations before/after dedup in a release
Get-Content ikm/workdir/releases/*/relations.json -Raw | ConvertFrom-Json |
  Group-Object status | Select-Object Name, Count
```

Expected: 472 unique relations, all with `quoted` explanations, 14 typed.

---

## 9. What this means for the product

**What it protects:** trust. Every relation shown is either literally quoted
from the vault or explicitly marked as untyped. Nothing is invented.

**What to watch when changing it:**
- Adding automatic typing (a model) means adding a `derived` status and a review
  queue; do not silently upgrade `derived` to `explicit`.
- The collapse is display-oriented; if you ever need direction semantics for
  reasoning, keep the original directed list too.

**Known limits:**
- Type detection is a keyword heuristic.
- Only `quoted` explanations are produced; authored/reviewed/stale are
  contracts waiting for implementation.
- Reciprocal collapse loses the second direction's distinct type when both are
  typed differently.
