"""Tests for Musnim 0.1.0 package metadata, pure-Python scaffolder, and CLI."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import shutil

import pytest

import musnim
from musnim import (
    AVAILABLE_TEMPLATES,
    create_project,
    inspect_score_file,
    slug_to_pascal_case,
    validate_slug,
)
from musnim.cli import main as cli_main

SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "musnim"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _imports_manim(py_path: Path) -> bool:
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "manim" or alias.name.startswith("manim."):
                    return True
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "manim" or node.module.startswith("manim.")):
                return True
    return False


def _has_lilypond() -> bool:
    env_lp = os.environ.get("MUSNIM_LILYPOND")
    if env_lp and Path(env_lp.strip().strip("'\"")).exists():
        return True
    return shutil.which("lilypond") is not None


# ---------------------------------------------------------------------------
# 1. Pure-Python AST isolation & 0.1.0 package metadata
# ---------------------------------------------------------------------------


def test_scaffold_cli_and_ledger_lines_never_import_manim() -> None:
    """scaffold.py, cli.py, and ledger_lines.py remain 100% pure Python (no Manim imports)."""
    for filename in ("scaffold.py", "cli.py", "ledger_lines.py"):
        path = SRC_DIR / filename
        assert path.is_file(), f"Missing module: {path}"
        assert not _imports_manim(path), f"{filename} must not import manim"


def test_version_is_0_1_0_and_all_pure_exports_resolve() -> None:
    """musnim.__version__ is 0.1.0 and every pure symbol in __all__ resolves without Manim."""
    assert musnim.__version__ == "0.1.0"
    lazy_keys = set(musnim._LAZY_MANIM_EXPORTS.keys())
    all_symbols = set(musnim.__all__)

    # Every lazy Manim export must be listed in __all__
    assert lazy_keys.issubset(all_symbols)
    for required in (
        "DrawingScore",
        "ScoreSelection",
        "ScoreTimeline",
        "TempoMap",
        "ScorePlayer",
        "ScoreCamera",
        "Spotlight",
        "MotifBracket",
        "HarmonicLabel",
        "HarmonicRow",
        "VoiceLeadingArrow",
        "ExtractMotif",
        "PianoKeyboardView",
        "PitchClassCircleView",
        "TonnetzView",
        "write_score_frame",
        "write_score",
        "create_project",
        "inspect_score_file",
    ):
        assert required in all_symbols, f"Missing public symbol in __all__: {required}"

    # Every non-lazy symbol must already be bound on the module without importing Manim
    pure_symbols = all_symbols - lazy_keys
    for sym in pure_symbols:
        assert hasattr(musnim, sym), f"Pure symbol missing from musnim: {sym}"


# ---------------------------------------------------------------------------
# 2. Scaffolder templates, validation, and overwrite safety
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("template", AVAILABLE_TEMPLATES)
def test_create_project_all_templates_structure_and_syntax(tmp_path: Path, template: str) -> None:
    """All 3 templates produce valid Python files, LilyPond score with musnim.ily, and README."""
    slug = f"demo_{template}"
    res = create_project(
        tmp_path,
        slug,
        title="Preludio de Prueba",
        composer="Estudio Test",
        template=template,
    )
    assert res.project_dir == tmp_path / slug
    assert res.class_name == f"{slug_to_pascal_case(slug)}Demo"
    assert res.template == template

    expected_paths = (
        res.project_dir / "README.md",
        res.project_dir / ".gitignore",
        res.project_dir / "audio" / ".gitkeep",
        res.score_ly,
        res.scene_py,
        res.qa_py,
    )
    for path in expected_paths:
        assert path.is_file(), f"Missing scaffolded file: {path}"

    ly_text = res.score_ly.read_text(encoding="utf-8")
    assert '\\include "musnim.ily"' in ly_text
    assert "\\musnimBarNumbers" in ly_text

    # Every generated .py file must parse cleanly with ast.parse
    for py_file in (res.scene_py, res.qa_py):
        src = py_file.read_text(encoding="utf-8")
        ast.parse(src, filename=str(py_file))

    scene_src = res.scene_py.read_text(encoding="utf-8")
    assert f"class {res.class_name}" in scene_src
    if template == "minimal":
        assert "write_score_frame" in scene_src
        assert 'mode="draw"' in scene_src
    elif template == "pilot":
        assert "PianoKeyboardView" in scene_src
        assert "TonnetzView" in scene_src
    elif template == "expressive":
        assert "MovingCameraScene" in scene_src
        assert "ScoreCamera" in scene_src
        assert "TempoMap" in scene_src
        assert "follow_systems=True" in scene_src


@pytest.mark.parametrize(
    "bad_slug",
    [
        "",
        "a",
        "123_abc",
        "UpperCase",
        "has-hyphen",
        "has space",
        "../escape",
        "class",
        "import",
        "dot.name",
    ],
)
def test_validate_slug_rejects_invalid_identifiers(bad_slug: str) -> None:
    with pytest.raises(ValueError):
        validate_slug(bad_slug)


def test_create_project_overwrite_protection(tmp_path: Path) -> None:
    create_project(tmp_path, "sample_study", template="minimal")
    with pytest.raises(FileExistsError):
        create_project(tmp_path, "sample_study", template="minimal", overwrite=False)
    res = create_project(tmp_path, "sample_study", template="pilot", overwrite=True)
    assert "TonnetzView" in res.scene_py.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 3. CLI commands (pure Python)
# ---------------------------------------------------------------------------


def test_cli_help_version_new_and_doctor(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_help:
        cli_main(["--help"])
    assert exc_help.value.code == 0
    assert "musnim" in capsys.readouterr().out

    with pytest.raises(SystemExit) as exc_ver:
        cli_main(["--version"])
    assert exc_ver.value.code == 0
    assert "0.1.0" in capsys.readouterr().out

    rc_new = cli_main(
        [
            "new",
            "cli_study",
            "--dir",
            str(tmp_path),
            "--title",
            "Estudio CLI",
            "--composer",
            "Autor CLI",
            "--template",
            "pilot",
        ]
    )
    assert rc_new == 0
    out_new = capsys.readouterr().out
    assert "CliStudyDemo" in out_new
    assert (tmp_path / "cli_study" / "score" / "cli_study.ly").is_file()

    rc_doc = cli_main(["doctor"])
    assert rc_doc == 0
    out_doc = capsys.readouterr().out
    assert "Musnim Doctor" in out_doc
    assert "0.1.0" in out_doc
    assert "LilyPond:" in out_doc

    # Repo wrapper script parses cleanly without Manim
    wrapper = REPO_ROOT / "scripts" / "new_musnim_project.py"
    assert wrapper.is_file()
    ast.parse(wrapper.read_text(encoding="utf-8"), filename=str(wrapper))


# ---------------------------------------------------------------------------
# 4. LilyPond 2.26 real integration smoke test (macOS, Windows, Linux CI)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not _has_lilypond(), reason="LilyPond 2.26 not available")
def test_scaffold_project_compiles_and_passes_musnim_inspect(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A freshly generated project compiles with LilyPond and passes `musnim inspect` 100%."""
    res = create_project(
        tmp_path,
        "smoke_score",
        title="Smoke Test",
        composer="Musnim CI",
        template="expressive",
    )

    report = inspect_score_file(res.score_ly)
    assert report.ok, f"Inspection errors: {report.errors}"
    assert report.events_json is not None and report.events_json.is_file()
    assert report.note_count == 24
    assert report.remaining_text_nodes == 0
    assert report.unassigned_ledgers == 0
    assert report.systems == (1, 2)

    rc = cli_main(["inspect", str(res.score_ly)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "OK: partitura Musnim verificada" in out
