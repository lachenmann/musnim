"""Cross-platform portability unit tests for svg_text.py, MUSNIM_LILYPOND, and paths.

Designed to run across Windows, Ubuntu, and macOS in GitHub Actions CI.
"""
from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from musnim.engraving import LilyPondError, _locate_lilypond
from musnim.svg_text import (
    TextStyle,
    cairo_text_to_path,
    count_svg_text_nodes,
    outline_svg_text,
    resolve_font_candidates,
)


def test_resolve_font_candidates_virtual_lilypond_families_across_platforms():
    for plat in ("win32", "darwin", "linux"):
        serif = resolve_font_candidates("LilyPond Serif", platform_name=plat)
        assert serif[0] == "serif"
        assert "LilyPond Serif" not in serif

        sans = resolve_font_candidates("LilyPond Sans Serif", platform_name=plat)
        assert sans[0] == "sans-serif"
        assert "LilyPond Sans Serif" not in sans

        mono = resolve_font_candidates("LilyPond Monospace", platform_name=plat)
        assert mono[0] == "monospace"
        assert "LilyPond Monospace" not in mono


def test_resolve_font_candidates_css_stacks_and_concrete_families():
    stack = resolve_font_candidates("'TeX Gyre Schola', Georgia, serif", platform_name="win32")
    assert stack[0] == "TeX Gyre Schola"
    assert "Georgia" in stack
    assert "serif" in stack
    # Deduplicated
    assert len(stack) == len(set(stack))

    custom = resolve_font_candidates('"EB Garamond"', platform_name="linux")
    assert custom[0] == "EB Garamond"
    assert "serif" in custom


def test_pycairo_text_to_path_cross_platform_styles_and_fallbacks(tmp_path: Path):
    pytest.importorskip("cairo")

    samples = [
        ("Largo", TextStyle(family="LilyPond Serif", font_size=2.2, weight="bold")),
        ("rit.", TextStyle(family="'TeX Gyre Schola', serif", font_size=2.0, style="italic")),
        ("3", TextStyle(family="serif", font_size=1.8, style="oblique", weight="700")),
        ("NonexistentFontXYZ123", TextStyle(family="NonexistentFontXYZ123, serif", font_size=2.0)),
        ("Do♯ → Mi♭", TextStyle(family="LilyPond Sans Serif", font_size=2.0, weight="600")),
    ]
    for text, style in samples:
        d, advance = cairo_text_to_path(text, style)
        assert d, f"PyCairo devolvió trazo vacío para {text!r} ({style})"
        assert advance > 0.0
        assert "M" in d

    # Verify full SVG outlining with UTF-8 content and nested <g data-musnim-*> preservation
    svg_in = tmp_path / "layer_b_utf8.cropped.svg"
    svg_in.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10">\n'
        '  <g id="tempo-1" data-musnim-role="tempo" data-musnim-measure="1">\n'
        '    <text font-family="LilyPond Serif" font-weight="bold" font-size="2.2" x="1" y="4">'
        '<tspan>Largo</tspan></text>\n'
        '  </g>\n'
        '  <g id="ts-1" data-musnim-role="text-script" data-musnim-owner="n-1">\n'
        '    <text font-family="TeX Gyre Schola, serif" font-style="italic" font-size="2.0" x="5" y="7">'
        '<tspan>rit. · espressivo</tspan></text>\n'
        '  </g>\n'
        '</svg>\n',
        encoding="utf-8",
    )
    assert count_svg_text_nodes(svg_in) == 2
    out_svg, count = outline_svg_text(svg_in)
    assert count == 2
    assert out_svg.name == "layer_b_utf8.outlined.svg"
    assert count_svg_text_nodes(out_svg) == 0

    root = ET.parse(out_svg).getroot()
    roles = {el.attrib.get("id"): el.attrib.get("data-musnim-role") for el in root.iter() if "data-musnim-role" in el.attrib}
    assert roles == {"tempo-1": "tempo", "ts-1": "text-script"}


def test_locate_lilypond_respects_musnim_lilypond_env_priority(tmp_path: Path, monkeypatch):
    # Directory pointing to a custom fake lilypond binary (simulating D:\... on Windows or custom Unix dir)
    bin_dir = tmp_path / "lilypond-2.26.0" / "bin"
    bin_dir.mkdir(parents=True)
    fake_exe = bin_dir / "lilypond.exe"
    fake_exe.write_text("", encoding="utf-8")

    # 1. Exact file path (even with surrounding quotes) takes priority over PATH
    monkeypatch.setenv("MUSNIM_LILYPOND", f'"{fake_exe}"')
    assert Path(_locate_lilypond(None)) == fake_exe

    # 2. Directory path resolves nested lilypond.exe
    monkeypatch.setenv("MUSNIM_LILYPOND", str(bin_dir))
    assert Path(_locate_lilypond(None)) == fake_exe

    # 3. Nonexistent explicit MUSNIM_LILYPOND fails loudly instead of silently using C:\ or PATH
    missing_path = tmp_path / "nonexistent" / "lilypond.exe"
    monkeypatch.setenv("MUSNIM_LILYPOND", str(missing_path))
    with pytest.raises(LilyPondError, match="inexistente"):
        _locate_lilypond(None)


def test_verify_platform_parity_subprocess_env_forces_utf8():
    import importlib.util

    script_path = Path(__file__).resolve().parents[3] / "scripts" / "verify_platform_parity.py"
    spec = importlib.util.spec_from_file_location("verify_platform_parity", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    env = module.subprocess_utf8_env({"PATH": "/usr/bin"})
    assert env["PYTHONUTF8"] == "1"
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert env["PATH"] == "/usr/bin"

