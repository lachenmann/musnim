#!/usr/bin/env python3
"""Wrapper ligero para invocar `musnim new` desde la raíz del repositorio sin activar PATH."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
MUSNIM_SRC = ROOT / "extensions" / "musnim" / "src"
if str(MUSNIM_SRC) not in sys.path:
    sys.path.insert(0, str(MUSNIM_SRC))

from musnim.cli import main as cli_main  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] in ("new", "inspect", "doctor", "-h", "--help", "--version"):
        return cli_main(raw)
    return cli_main(["new", *raw])


if __name__ == "__main__":
    raise SystemExit(main())
