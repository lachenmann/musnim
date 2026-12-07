"""Contract and musicological tests for the 3-staff Zarathustra Particell (mm. 1–21)."""
from __future__ import annotations

from fractions import Fraction
import ast
import os
from pathlib import Path
import shutil

import pytest

from musnim import (
    JUST,
    ScoreSelection,
    ScoreTimeline,
    TempoMap,
    inspect_score_file,
    pitch_to_midi,
    pitch_to_pitch_class,
    pitch_to_ratio,
    simulate_frame_locked_clock,
)
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_rest_events,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
PARTICELL_LY = (
    REPO_ROOT / "projects" / "ZAR-001" / "score" / "zarathustra_particell_mm1_21.ly"
)


def _has_lilypond() -> bool:
    env_lp = os.environ.get("MUSNIM_LILYPOND")
    if env_lp and Path(env_lp.strip().strip("'\"")).exists():
        return True
    return shutil.which("lilypond") is not None


@pytest.mark.skipif(
    (not _has_lilypond()) or (not PARTICELL_LY.is_file()),
    reason="LilyPond 2.26 or Zarathustra Particell score not available",
)
def test_zarathustra_particell_inspect_and_musicological_structure(tmp_path: Path) -> None:
    """Verify engraving purity, 3 staves, 21 measures, Naturmotiv 2:3:4, and modal clashes."""
    report = inspect_score_file(PARTICELL_LY, output_dir=tmp_path / "lp")
    assert report.ok, f"musnim inspect errors: {report.errors}"
    assert report.events_json is not None and report.events_json.is_file()
    assert report.remaining_text_nodes == 0
    assert report.unassigned_ledgers == 0
    assert report.systems == (1, 2, 3, 4, 5)

    matched = matched_svg_notes(report.svg, report.events_json)
    events = tuple(ev for ev, _ in matched)
    rests = read_rest_events(report.events_json)
    dynamics = read_dynamic_events(report.events_json)

    # Exact 3 staves and exact 21 measures (1..21)
    staves = {ev.staff for ev in events}
    measures = sorted({ev.measure for ev in events})
    assert staves == {"trumpets", "harmony", "foundation"}
    assert measures == list(range(1, 22))
    assert len(dynamics) >= 10

    sel = ScoreSelection.from_events(events)

    # 1. Three Naturmotiv expositions in Staff 1 (trumpets): C4 -> G4 -> C5 (0 -> 7 -> 12 semitones)
    #    corresponding to the 2:3:4 overtone ratios (3:2 fifth and 2:1 octave in ratios.py)
    assert pitch_to_ratio("C4", tuning="just") == Fraction(1, 1)
    assert pitch_to_ratio("G4", tuning="just") == Fraction(3, 2)
    assert pitch_to_ratio("C5", tuning="just") == Fraction(2, 1)
    c4_midi = pitch_to_midi("C4")
    for m_start, m_end in ((5, 6), (9, 10), (13, 14)):
        motif = sel.by_staff("trumpets").by_measures(m_start, m_end)
        pitches = tuple(ev.pitch for ev in motif.events)
        assert pitches == ("C4", "G4", "C5"), (
            f"Unexpected Naturmotiv pitches in mm. {m_start}-{m_end}: {pitches}"
        )
        intervals = tuple(pitch_to_midi(p) - c4_midi for p in pitches)
        assert intervals == (0, 7, 12)

    # 2. Modal exchange in Staff 2 (harmony):
    #    - Exposition 1 (m. 7): C major (E natural, PC 4) -> C minor (Eb, PC 3)
    #    - Exposition 2 (m. 11): C minor (Eb, PC 3) -> C major (E natural, PC 4)
    m7_chords = sel.by_staff("harmony").by_measures(7).chords()
    assert len(m7_chords) >= 2
    m7_first_pcs = {pitch_to_pitch_class(e.pitch) for e in m7_chords[0].events}
    m7_second_pcs = {pitch_to_pitch_class(e.pitch) for e in m7_chords[1].events}
    assert 4 in m7_first_pcs and 3 not in m7_first_pcs, f"m. 7 chord 1 should be C major: {m7_first_pcs}"
    assert 3 in m7_second_pcs and 4 not in m7_second_pcs, f"m. 7 chord 2 should be C minor: {m7_second_pcs}"

    m11_chords = sel.by_staff("harmony").by_measures(11).chords()
    assert len(m11_chords) >= 2
    m11_first_pcs = {pitch_to_pitch_class(e.pitch) for e in m11_chords[0].events}
    m11_second_pcs = {pitch_to_pitch_class(e.pitch) for e in m11_chords[1].events}
    assert 3 in m11_first_pcs and 4 not in m11_first_pcs, f"m. 11 chord 1 should be C minor: {m11_first_pcs}"
    assert 4 in m11_second_pcs and 3 not in m11_second_pcs, f"m. 11 chord 2 should be C major: {m11_second_pcs}"

    # 3. Deceptive turn to A minor in m. 15 ({A=9, C=0, E=4}) with bass A in foundation
    m15_harmony_pcs = {pitch_to_pitch_class(e.pitch) for e in sel.by_staff("harmony").by_measures(15).events}
    m15_bass_pcs = {pitch_to_pitch_class(e.pitch) for e in sel.by_staff("foundation").by_measures(15).events}
    assert {9, 0, 4}.issubset(m15_harmony_pcs)
    assert 9 in m15_bass_pcs

    # 4. Climax in m. 21: C major tutti {0, 4, 7} + organ pedal holding all 4 beats after orchestral cutoff
    m21_harmony = sel.by_staff("harmony").by_measures(21).events
    m21_pedal = sel.by_staff("foundation").by_voice("pedal").by_measures(21).events
    assert {0, 4, 7}.issubset({pitch_to_pitch_class(e.pitch) for e in m21_harmony})
    assert all(e.duration_exact_beats == Fraction(2, 1) for e in m21_harmony)
    assert all(e.duration_exact_beats == Fraction(4, 1) for e in m21_pedal)

    # 5. Frame-locked solemn TempoMap stays strictly within 1 frame at 30 fps
    tmap = TempoMap.constant(72.0).with_ramp(72.0, 84.0, target_bpm=54.0)
    timeline = ScoreTimeline.from_events(events, rests=rests, tempo_map=tmap)
    drift_30, _ = simulate_frame_locked_clock(
        [s.time_seconds for s in timeline.steps],
        timeline.end_seconds,
        fps=30.0,
    )
    assert drift_30 <= (1.0 / 30.0) + 1e-6


def test_zarathustra_particell_scene_and_qa_scripts_parse_without_manim() -> None:
    """Scene and QA scripts exist and parse cleanly without importing Manim."""
    for rel in (
        "projects/ZAR-001/scenes/zarathustra_particell_demo.py",
        "scripts/qa_zarathustra_particell_video.py",
    ):
        path = REPO_ROOT / rel
        assert path.is_file(), f"Missing file: {path}"
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
