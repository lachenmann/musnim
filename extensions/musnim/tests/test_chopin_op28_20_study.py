"""Source-level and provenance tests for the Chopin Op. 28 No. 20 Layer B study."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STUDY = ROOT / "projects" / "studies" / "chopin_op28_20"


def test_chopin_study_uses_auto_manifest_and_layer_b_markers():
    ly_source = (STUDY / "score" / "chopin_op28_20_mm1_5.ly").read_text(encoding="utf-8")
    for token in (
        r'\version "2.26.0"',
        r'\include "musnim.ily"',
        r"\key c \minor",
        r'\tempo "Largo"',
        r"\ff",
        r"\p",
        r'_"rit."',
        r"\<",
        r"\>",
        r"\musnimBarNumbers",
        r"\break",
    ):
        assert token in ly_source
    assert list((STUDY / "score").glob("*.json")) == []


def test_chopin_provenance_and_scripts_parse_without_manim():
    readme = (STUDY / "README.md").read_text(encoding="utf-8").lower()
    assert "op. 28" in readme
    assert "dominio público" in readme

    for path in (
        STUDY / "scenes" / "chopin_op28_20_study_demo.py",
        ROOT / "scripts" / "inspect_chopin_op28_20.py",
        ROOT / "scripts" / "qa_chopin_op28_20_video.py",
    ):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
