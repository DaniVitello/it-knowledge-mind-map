# v2_25 — Evaluation: measuring the chatbot before trusting it

> `ikm/eval/run.py`, `ikm/eval/retrieval.py`.

---

## 1. What it is for

You cannot improve what you do not measure, and you cannot publish a chatbot on vibes. The evaluation harness runs a golden set of cases and reports two different things:

- **hard rules** (must be 100%): out-of-topic handling, excluded content, prompt injection, non-existent destinations, `derived` relations presented as documented.
- **recall@8** (quality metric): of the chunks that *should* be retrieved for a question, how many appear in the top 8.

Analogy: a driving exam. Hard rules are "you must not run a red light" (any failure fails the exam); recall is your score on the maneuvers, which improves with practice.

---

## 2. When it runs

On demand, before changing retrieval/prompts/models, and in the CI of the final delivery:

```powershell
py -m ikm.eval.run            # if wired as a module entry
py -m pytest ikm/tests -q     # the suites
```

`modelo_real=True` runs against the real model (costly: the design estimates ~160k tokens for 40 cases), so it is manual and budgeted.

---

## 3. How it is resolved

### 3.1 Loading cases (`run.py`)

```python
def cargar_casos(ruta):
    p = Path(ruta)
    if not p.exists(): raise EvalError(...)
    texto = p.read_text(encoding="utf-8")
    if suffix in (".yml", ".yaml"): data = yaml.safe_load(texto)
    else: data = json.loads(texto)
    if isinstance(data, dict): return data.get("casos", data.get("cases", []))
    if isinstance(data, list): return data
    return []
```

Format-agnostic (YAML or JSON), tolerant of the two common container shapes.

### 3.2 Running (`ejecutar_evaluacion`)

```python
resultado = {
    "total_casos": len(casos),
    "modelo_real": modelo_real,
    "reglas_duras": evaluar_reglas_duras(casos, evaluar_fn) if evaluar_fn else {...nota...},
    "recall": medir_recall_at_8(casos_con_esperados, recuperacion_fn) if recuperacion_fn else {...nota...},
}
resultado["resumen"] = {
    "reglas_duras_100": ...,
    "recall_at_8": ...,
}
```

Both metrics are optional callables. The harness does not import the orchestrator: you pass a function that evaluates one case and one that retrieves for a question. That keeps evaluation independent from the runtime and lets you evaluate with a stub, a real model, or a future implementation.

`generar_reporte_markdown` renders a report with the per-type recall and the hard-rule failures.

### 3.3 Recall@8 (`retrieval.py`)

```python
recuperados = recuperacion_fn(pregunta)[:8]
hits = len(esperados & set(recuperados))
recall = hits / len(esperados)
```

Averaged per question type (`por_tipo`) and overall. Per-type numbers are the useful diagnostic: a global 0.6 could hide 1.0 on concept questions and 0.2 on relation questions.

The approval threshold is deliberately not hardcoded:

```python
"umbral_aprobacion": "pendiente (se fija con la primera medicion)",
```

You measure first, then decide what "good enough" means in light of real data.

### 3.4 Hard rules

```python
resultados = {"total", "passed", "failed", "detalles": [], "tasa_exito", "cumple_100"}
```

Any failure is listed with its case id and reason. `cumple_100` is the gate: the delivery is not acceptable with a single hard-rule failure.

### 3.5 Current reality

The harness exists, but the golden set (`ikm/eval/chat.yml`) is not present in the repository, and no `recuperacion_fn` for the real orchestrator is wired in. So today the evaluation is infrastructure waiting for data. This is the state the project state file calls "eval pendiente".

---

## 4. Why this way and not another

**Why callables instead of importing the pipeline?** Decoupling: the eval can run against any implementation (current, future, stub) and is testable without the API. It also avoids circular imports.

**Why both hard rules and recall?** Different natures: safety is binary and non-negotiable; quality is a gradient to optimize. Mixing them into one score would hide a critical failure inside a good average.

**Why per-type recall?** Because the failure modes differ by question type (concept vs relation vs Journey vs out-of-topic). A single number would not tell you where to improve.

**Why is the threshold pending?** A made-up threshold invites gaming it. The first real measurement sets a baseline, and the threshold is negotiated against it.

---

## 5. Pseudocode

```text
evaluate(cases_path, evaluate_case, retrieve, real_model):
    cases = load YAML/JSON
    if empty: error

    hard = evaluate_hard_rules(cases, evaluate_case)
        # for each case: {passed, motivo}; fail details
        # cumple_100 = no failures

    with_expected = [c for c in cases if c.chunks_esperados]
    recall = measure_recall_at_8(with_expected, retrieve)
        # for each: top8 = retrieve(question)[:8]
        # recall = |expected ∩ top8| / |expected|
        # average overall and per type

    return {cases, real_model, hard, recall,
            summary: {hard_100, recall_at_8}}

report_markdown(result):
    total cases, real model, hard passed/total, recall
    per type recall
    hard failures with reason
```

---

## 6. Annotated real code

The recall definition, honest about the denominator:

```python
# ikm/eval/retrieval.py
hits = len(esperados & recuperados_set)
recall = hits / len(esperados) if esperados else 0.0
```

The hard-rule verdict:

```python
resultados["cumple_100"] = resultados["failed"] == 0
```

The missing-input honesty:

```python
resultado["reglas_duras"] = {"total": len(casos), "passed": 0, "failed": 0,
                             "cumple_100": False, "nota": "evaluar_fn no proporcionado"}
```

---

## 7. Edge cases and failure modes

- **No golden set file**: the harness cannot run; a clear `EvalError` if the path is missing.
- **Cases without `chunks_esperados`**: skipped by recall (they can still be hard-rule cases).
- **No `evaluar_fn`/`recuperacion_fn`**: reported as not provided, never as a pass.
- **A case that crashes `evaluar_fn`**: the exception propagates and stops the run. A per-case try/except would be more robust.
- **Real-model runs**: cost real tokens; must stay manual.
- **Recall saturation**: with `top_k=20` retrieval but recall@8, a chunk ranked 9th does not count. That is the point: measure what the prompt actually sees.

---

## 8. How to verify it yourself

```powershell
py -m pytest ikm/tests -q

# A tiny evaluation with a stub, to see the harness work:
py -c "from ikm.eval.run import ejecutar_evaluacion; import json, tempfile, pathlib; p=pathlib.Path(tempfile.mkdtemp())/'cases.json'; p.write_text(json.dumps([{'id':'c1','pregunta':'que es HTTP','chunks_esperados':['x'],'tipo':'concepto'}])); print(ejecutar_evaluacion(str(p), lambda c:{'passed':True}, lambda q:['x','y'], False))"
```

Expected: `reglas_duras.cumple_100 = True` and `recall.recall_at_8 = 1.0`.

---

## 9. What this means for the product

**What it protects:** you from yourself. It is the difference between "the chatbot seems fine" and "the chatbot passes these 40 cases, 100% of the safety rules, recall X".

**What to watch when changing it:**
- Keep hard rules binary and non-negotiable.
- Add a case for every bug found in production (regression set).
- Re-measure after every change to retrieval, prompt or model.

**Known limits:**
- The golden set and the real retrieval hook are still missing.
- The threshold is undefined until the first measurement.
- The harness does not evaluate latency or cost, only correctness.
