"""Source-level and provenance tests for the J. S. Bach BWV 772 mm. 1-4 public-domain study."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STUDY = ROOT / "projects" / "studies" / "bach_bwv772"


def test_bwv772_uses_auto_manifest_without_handwritten_json():
    ly_source = (STUDY / "score" / "bwv772_mm1_4.ly").read_text(encoding="utf-8")
    assert r'\version "2.26.0"' in ly_source
    assert r'\include "musnim.ily"' in ly_source
    assert r"\musnimLayout" in ly_source
    assert r"\musnimAlias" in ly_source
    assert r"\break" in ly_source
    # No hand-written JSON manifest committed in the score folder.
    assert list((STUDY / "score").glob("*.json")) == []


def test_bwv772_provenance_and_scripts_parse_without_manim():
    readme = (STUDY / "README.md").read_text(encoding="utf-8").lower()
    assert "bwv 772" in readme
    assert "dominio público" in readme

    for path in (
        STUDY / "scenes" / "bwv772_study_demo.py",
        ROOT / "scripts" / "inspect_bwv772.py",
        ROOT / "scripts" / "qa_bwv772_video.py",
    ):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
