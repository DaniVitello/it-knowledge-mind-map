"""Migration: take the <!-- ai:start -->...<!-- ai:end --> block out of
## Mis notas and put it in its own section.

USAGE: py utility\\migrate_ai_block.py --vault "IT-Mind-Map" [--dry-run]

It does not modify files without --apply. By default it only reports.
"""
from __future__ import annotations
import argparse, re
from pathlib import Path

START = "<!-- ai:start -->"
END = "<!-- ai:end -->"

def migrate_text(text: str) -> tuple[str, bool]:
    if START not in text or END not in text:
        return text, False
    # Extract the whole block (including markers)
    m = re.search(re.escape(START) + r".*?" + re.escape(END), text, re.S)
    if not m:
        return text, False
    block = m.group(0)
    # Remove the block from the original text
    without = text[:m.start()] + text[m.end():]
    # Remove the "## Mis notas" heading if it was left empty/immediate
    # Insert the block after the frontmatter + title + initial navigation.
    # Strategy: insert before "## Relacionados" if it exists, otherwise at the end.
    if "## Relacionados" in without:
        new = without.replace("## Relacionados", block + "\n\n## Relacionados", 1)
    else:
        new = without.rstrip() + "\n\n" + block + "\n"
    # Limpiar lineas vacias dobles
    new = re.sub(r"\n{3,}", "\n\n", new)
    return new, True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--dry-run", action="store_true", default=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    vault = Path(args.vault)
    changed = 0
    for md in vault.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        # Only migrate if the block is inside Mis notas
        if "## Mis notas" not in text:
            continue
        # Check that the block is inside Mis notas
        notes_index = text.find("## Mis notas")
        block_index = text.find(START)
        if block_index < notes_index:
            continue  # the block is already outside
        new, did = migrate_text(text)
        if not did:
            continue
        changed += 1
        if args.apply:
            md.write_text(new, encoding="utf-8")
            print(f"MIGRATED: {md}")
        else:
            print(f"WOULD MIGRATE: {md}")
    print(f"\nTotal: {changed} archivos")

if __name__ == "__main__":
    main()
