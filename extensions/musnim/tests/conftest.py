"""Ensure `musnim` is importable even when pytest runs from the Manim repo root.

Manim's root CI runs `uv run python -m pytest` without `-c extensions/musnim/pyproject.toml`
and without installing `extensions/musnim` into the root virtual environment. Adding
`extensions/musnim/src` to `sys.path` here allows root pytest collection to succeed cleanly
without modifying Manim's core `pyproject.toml` or `.github/workflows/ci.yml`.
"""
from __future__ import annotations

from pathlib import Path
import sys

_MUSNIM_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _MUSNIM_SRC not in sys.path:
    sys.path.insert(0, _MUSNIM_SRC)
