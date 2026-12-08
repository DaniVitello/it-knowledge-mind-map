import asyncio, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
print("DEPRECATED (legacy v1): este script importa el paquete `main/` eliminado y ya no se mantiene. Usar `py -m cli ...` desde it-concept-map/ (ver AGENTS.md).", file=sys.stderr)
sys.exit(2)
from main import cli, runner as RN
from main.llm_groq import groq_llm
cfg = cli._load_cfg(type("Args", (), {"config": "config.yaml", "workdir": None, "vault": None})())
area = sys.argv[1] if len(sys.argv) > 1 else "Backend"
concepts = cli._load_concepts(cfg)
concepts = [c for c in concepts if c.area == area]
print(f"Processing {len(concepts)} concepts in '{area}'...")
if len(concepts) == 1:
    rep = asyncio.run(RN.run_concept(concepts[0], cfg=cfg, llm=groq_llm, force=False, workdir=cfg.get("workdir")))
    print(f"{rep.concept_id}: {rep.status} ({rep.duration_ms}ms)")
else:
    batch = asyncio.run(RN.run_batch(concepts, cfg=cfg, llm=groq_llm, force=False, workdir=cfg.get("workdir")))
    print(f"Total: {batch.total} | completed: {batch.completed} | failed: {batch.failed} | skipped: {batch.skipped}")
    for r in batch.results:
        print(f"  {r.concept_id}: {r.status}")
