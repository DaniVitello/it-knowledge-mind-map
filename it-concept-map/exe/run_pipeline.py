"""Completa conceptos pendientes.

Se mantiene porque esta documentado; equivale a `py cli.py run`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cli  # noqa: E402

if __name__ == "__main__":
    sys.exit(cli.main(["run", *sys.argv[1:]]))
