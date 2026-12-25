"""Reintenta los conceptos fallidos.

Se mantiene porque esta documentado; equivale a `py cli.py retry`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cli  # noqa: E402

if __name__ == "__main__":
    sys.exit(cli.main(["retry", *sys.argv[1:]]))
