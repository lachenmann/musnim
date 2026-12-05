"""Contract and source-level tests for the M3.2 polyphonic multi-system laboratory."""
import ast
from pathlib import Path
import re

from musnim.note_event_audio import make_note_schedule
from musnim.semantic_notes import group_events_by_onset, read_note_events

ROOT = Path(__file__).resolve().parents[3]
PROJECT = ROOT / "projects" / "ZAR-001"


def test_polyphonic_lilypond_and_manifest_match_ids_and_metadata():
    ly_source = (PROJECT / "score" / "polyphonic_ledgers.ly").read_text(encoding="utf-8")
    assert r'\include "musnim.ily"' in ly_source
    assert r"\break" in ly_source
    assert r"\musnimLayout" in ly_source

    ly_ids = re.findall(r'\\musnimNote\s+#"([^"]+)"', ly_source)
    events = read_note_events(PROJECT / "score" / "polyphonic_ledgers_events.json")
    assert len(events) == 22
    assert set(ly_ids) == {e.id for e in events}
    assert len(ly_ids) == len(events)

    staves = {e.staff for e in events}
    voices = {e.voice for e in events}
    assert staves == {"rh", "lh"}
    assert voices == {"soprano", "alto", "bass"}

    groups = group_events_by_onset(events)
    assert [onset for onset, _ in groups] == [0.0, 1.0, 2.0, 4.0, 6.0, 8.0]


def test_polyphonic_schedule_duration_is_22_seconds():
    events = read_note_events(PROJECT / "score" / "polyphonic_ledgers_events.json")
    schedule = make_note_schedule(
        events,
        lead_in_seconds=4.0,
        seconds_per_beat=1.5,
        polyphonic=True,
        tuning="just",
    )
    assert min(n.start_seconds for n in schedule) == 4.0
    assert max(n.end_seconds for n in schedule) == 22.0


def test_polyphonic_scene_and_scripts_parse_without_manim():
    for rel in (
        "projects/ZAR-001/scenes/polyphonic_score_drawing_demo.py",
        "scripts/inspect_polyphonic_score.py",
        "scripts/qa_polyphonic_score_video.py",
    ):
        path = ROOT / rel
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
