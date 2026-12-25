"""Regenerate an empty AI block in .md files using synthesis.json.

USAGE: py utility\regen_empty_blocks.py --vault "IT-Mind-Map" --workdir "it-concept-map/workdir" [--dry-run|--apply]
"""
from __future__ import annotations
import argparse, json, re
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--workdir", default="workdir")
    ap.add_argument("--dry-run", action="store_true", default=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    vault = Path(args.vault)
    workdir = Path(args.workdir)
    concepts_dir = workdir / "concepts"
    title_map = {}
    for artifact_dir in concepts_dir.iterdir():
        if not artifact_dir.is_dir():
            continue
        sp = artifact_dir / "synthesis.json"
        if not sp.exists():
            continue
        try:
            d = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            continue
        title = d.get("title")
        md = d.get("markdown", "")
        if title and md:
            title_map[title] = md

    fixed = 0
    for md_path in vault.rglob("*.md"):
        text = md_path.read_text(encoding="utf-8")
        m = re.search(r"<!-- ai:start -->(.*?)<!-- ai:end -->", text, re.S)
        if not m:
            continue
        interior = m.group(1).strip()
        if len(interior) >= 50:
            continue  # block has content
        # extract title
        fm = re.search(r'^title:\s*"(.+?)"', text, re.MULTILINE)
        if not fm:
            continue
        title = fm.group(1)
        if title not in title_map:
            continue
        ai_md = title_map[title]
        block = "<!-- ai:start -->\n" + ai_md.strip() + "\n<!-- ai:end -->"
        new = text[:m.start()] + block + text[m.end():]
        fixed += 1
        if args.apply:
            md_path.write_text(new, encoding="utf-8")
            print(f"FIXED: {md_path}")
        else:
            print(f"WOULD FIX: {md_path}")
    print(f"\nTotal: {fixed} archivos")

if __name__ == "__main__":
    main()
