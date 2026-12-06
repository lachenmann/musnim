"""Comprehensive unit and geometry tests for selection, timeline, playback, and analysis primitives."""
from fractions import Fraction
from pathlib import Path
import shutil

import pytest

from musnim.engraving import LilyPondError, LilyPondRenderer
from musnim.score_layers import ScoreGraphic
from musnim.selection import (
    ScoreLayerIndex,
    ScoreSelection,
    parse_pitch_class,
    pitch_class_semitone,
)
from musnim.semantic_notes import NoteEvent, RestEvent, SVGNoteRef, read_note_events
from musnim.timeline import (
    ScoreTimeline,
    frame_locked_step_budget,
    simulate_frame_locked_clock,
)

ROOT = Path(__file__).resolve().parents[3]


def _sample_poly_events() -> tuple[NoteEvent, ...]:
    return (
        NoteEvent("sujeto-1", "C4", 0.25, 0.25, staff="rh", voice="right", measure=1, onset=Fraction(1, 16), duration=Fraction(1, 16)),
        NoteEvent("n-2", "D4", 0.50, 0.25, staff="rh", voice="right", measure=1, onset=Fraction(1, 8), duration=Fraction(1, 16)),
        NoteEvent("n-3", "Eb4", 0.75, 0.25, staff="rh", voice="right", measure=1, onset=Fraction(3, 16), duration=Fraction(1, 16)),
        NoteEvent("n-4", "F#4", 1.00, 1.00, staff="rh", voice="right", measure=1, onset=Fraction(1, 4), duration=Fraction(1, 4)),
        NoteEvent("b-1", "C2", 0.00, 2.00, staff="lh", voice="left", chord_id="ch-1", measure=1, onset=Fraction(0, 1), duration=Fraction(1, 2)),
        NoteEvent("b-2", "C3", 0.00, 2.00, staff="lh", voice="left", chord_id="ch-1", measure=1, onset=Fraction(0, 1), duration=Fraction(1, 2)),
        NoteEvent("b-3", "G2", 4.00, 2.00, staff="lh", voice="left", measure=2, onset=Fraction(1, 1), duration=Fraction(1, 2)),
        NoteEvent("n-5", "Gb4", 4.00, 2.00, staff="rh", voice="right", measure=2, onset=Fraction(1, 1), duration=Fraction(1, 2)),
        NoteEvent("n-6", "Gb4", 6.00, 2.00, staff="rh", voice="right", measure=2, onset=Fraction(3, 2), duration=Fraction(1, 2), tie_from="n-5", is_tied_continuation=True),
    )


def _sample_layer_index() -> ScoreLayerIndex:
    refs = {
        "sujeto-1": SVGNoteRef("sujeto-1", "note-sujeto-1", "g", staff="rh", voice="right", system=1),
        "n-2": SVGNoteRef("n-2", "note-n-2", "g", staff="rh", voice="right", system=1),
        "n-3": SVGNoteRef("n-3", "note-n-3", "g", staff="rh", voice="right", system=1),
        "n-4": SVGNoteRef("n-4", "note-n-4", "g", staff="rh", voice="right", system=1),
        "b-1": SVGNoteRef("b-1", "note-b-1", "g", staff="lh", voice="left", system=1),
        "b-2": SVGNoteRef("b-2", "note-b-2", "g", staff="lh", voice="left", system=1),
        "b-3": SVGNoteRef("b-3", "note-b-3", "g", staff="lh", voice="left", system=2),
        "n-5": SVGNoteRef("n-5", "note-n-5", "g", staff="rh", voice="right", system=2),
        "n-6": SVGNoteRef("n-6", "note-n-6", "g", staff="rh", voice="right", system=2),
    }
    layers = (
        ScoreGraphic("beam", "beam-1", owner="sujeto-1,n-2,n-3", staff="rh", voice="right", system=1),
        ScoreGraphic("tie", "tie-1", owner="n-5,n-6", staff="rh", voice="right", system=2),
    )
    return ScoreLayerIndex(layers=layers, note_refs=refs)


# ---------------------------------------------------------------------------
# Pure Python: ScoreSelection & ScoreLayerIndex
# ---------------------------------------------------------------------------

def test_selection_chainable_filters_and_set_algebra():
    sel = ScoreSelection.from_events(_sample_poly_events(), layer_index=_sample_layer_index())
    assert len(sel) == 9
    assert sel.measures == (1, 2)
    assert sel.staves == ("lh", "rh")
    assert sel.systems == (1, 2)

    rh_m1 = sel.by_staff("rh").by_measures(1)
    assert rh_m1.ids == ("sujeto-1", "n-2", "n-3", "n-4")
    assert sel.by_alias("sujeto-1").ids == ("sujeto-1",)
    assert rh_m1.window("sujeto-1", 3).ids == ("sujeto-1", "n-2", "n-3")
    assert sel.by_beat_range(0, 1).ids == ("b-1", "b-2", "sujeto-1", "n-2", "n-3")

    # Pitch class strict vs enharmonic
    assert parse_pitch_class("F#4") == "F#"
    assert pitch_class_semitone("F#4") == pitch_class_semitone("Gb4") == 6
    assert sel.by_pitch_class("F#").ids == ("n-4",)
    assert sel.by_pitch_class("F#", enharmonic=True).ids == ("n-4", "n-5", "n-6")

    # Set algebra preserves chronological ordering
    a = sel.by_ids("n-3", "b-1")
    b = sel.by_ids("b-1", "n-5")
    assert (a | b).ids == ("b-1", "n-3", "n-5")
    assert (a & b).ids == ("b-1",)
    assert (a - b).ids == ("n-3",)

    # System filtering
    assert sel.by_system(2).ids == ("b-3", "n-5", "n-6")
    assert sel.layer_index.owned_layers(("sujeto-1", "n-2"), role="beam", exclusive=True) == ()
    assert len(sel.layer_index.owned_layers(("sujeto-1", "n-2"), role="beam", exclusive=False)) == 1
    assert len(sel.layer_index.owned_layers(("sujeto-1", "n-2", "n-3"), role="beam", exclusive=True)) == 1


def test_selection_chords_and_chord_at():
    sel = ScoreSelection.from_events(_sample_poly_events(), layer_index=_sample_layer_index())
    assert sel.chord_at(1, 1).ids == ("b-1", "b-2")
    assert sel.chord_at(2, 1).ids == ("b-3", "n-5")
    assert sel.chord_at(1, Fraction(5, 4)).ids == ("sujeto-1",)
    assert len(sel.chord_at(2, 4)) == 0

    vertical = sel.by_measures(2).chords(by_voice=False)
    assert [c.ids for c in vertical] == [("b-3", "n-5"), ("n-6",)]

    by_voice = sel.by_measures(1).by_beat_range(0, 1).chords(by_voice=True)
    assert by_voice[0].ids == ("b-1", "b-2")


# ---------------------------------------------------------------------------
# Pure Python: ScoreTimeline, CursorTrack, and drift-free frame clock
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("fps", [15.0, 30.0, 60.0])
def test_frame_locked_clock_zero_cumulative_drift_over_64_sixteenths(fps):
    # 64 consecutive 16th notes at 60 BPM (0.25 s each) -> 16.0 s total
    step_times = [3.0 + i * 0.25 for i in range(65)]
    end_time = 20.0
    max_drift, final_time = simulate_frame_locked_clock(step_times, end_time, fps)
    assert max_drift <= (1.0 / fps) + 1e-6
    assert abs(final_time - end_time) <= (1.0 / fps) + 1e-6


def test_score_timeline_measure_slice_ties_and_cursor_track():
    events = _sample_poly_events()
    rests = (RestEvent("r-1", "rest", 0.0, 0.25, onset=Fraction(0, 1), duration=Fraction(1, 16), measure=1, staff="rh", voice="right"),)

    # Full timeline at 120 BPM (0.5 s / beat)
    tl = ScoreTimeline.from_events(events, rests=rests, bpm=120.0, lead_in_seconds=1.0)
    assert tl.start_seconds == pytest.approx(1.0)
    assert tl.end_seconds == pytest.approx(5.0)
    # Tied pair n-5 (beat 4..6 -> 3.0..4.0s) ~ n-6 (beat 6..8 -> 4.0..5.0s) merges into 1 span!
    tied_spans = [s for s in tl.audio_spans if s.origin_id == "n-5"]
    assert len(tied_spans) == 1
    assert tied_spans[0].note_ids == ("n-5", "n-6")
    assert tied_spans[0].start_seconds == pytest.approx(3.0)
    assert tied_spans[0].end_seconds == pytest.approx(5.0)

    # Active notes & spans query at t = 4.5s (inside tied continuation n-6)
    assert [n.event.id for n in tl.active_notes_at(4.5)] == ["n-6"]
    assert [s.origin_id for s in tl.active_spans_at(4.5)] == ["n-5"]

    # Sub-range slice: measure 2 only starts cleanly at lead_in_seconds=0.0
    tl_m2 = ScoreTimeline.from_events(events, bpm=60.0, lead_in_seconds=0.0, measure_range=(2, 2))
    assert tl_m2.beat_offset == Fraction(4, 1)
    assert tl_m2.start_seconds == pytest.approx(0.0)
    assert tl_m2.end_seconds == pytest.approx(4.0)

    # Cursor track does not interpolate across system breaks (system 1 -> system 2)
    x_map = {e.id: float(i) for i, e in enumerate(events)}
    sys_map = {e.id: (1 if e.measure == 1 else 2) for e in events}
    track = tl.build_cursor_track(x_map, sys_map, system_x_bounds={1: (0.0, 5.0), 2: (0.0, 9.0)})
    sys_before, _ = track.position_at(1.2)
    sys_after, _ = track.position_at(3.5)
    assert sys_before == 1
    assert sys_after == 2


# ---------------------------------------------------------------------------
# Integration & geometry tests on real Bach BWV 772 & Chopin Op. 28 No. 20
# (skipped automatically on lightweight CI runners without Manim/LilyPond)
# ---------------------------------------------------------------------------

def _require_manim_and_lilypond():
    pytest.importorskip("manim")
    if shutil.which("lilypond") is None:
        pytest.skip("LilyPond no disponible en este entorno")


def test_real_bach_and_chopin_selectors_bundles_and_analysis_primitives():
    _require_manim_and_lilypond()
    from manim import BLUE_C, GOLD_C, ORIGIN, UP
    from musnim.analysis import (
        ExtractMotif,
        HarmonicRow,
        MotifBracket,
        Spotlight,
        VoiceLeadingArrow,
    )
    from musnim.score_drawing_mobject import DrawingScore

    renderer = LilyPondRenderer()

    # 1. Bach BWV 772: subject window, imitation, inversion, bundle, MotifBracket, ExtractMotif
    bach_art = renderer.render_score(
        ROOT / "projects" / "studies" / "bach_bwv772" / "score" / "bwv772_mm1_4.ly",
        ROOT / "projects" / "studies" / "bach_bwv772" / "_build" / "lilypond",
    )
    bach_events = read_note_events(bach_art.events_json)
    bach_score = DrawingScore(bach_art.svg)
    bach_score.scale_to_fit_width(11.4)
    bach_sel = bach_score.select(bach_events)

    subj_rh = bach_sel.by_staff("rh").window("sujeto-rh-do", 7)
    imit_lh = bach_sel.by_staff("lh").window("sujeto-lh-do", 7)
    inv_rh = bach_sel.by_staff("rh").window("inversion-rh", 7)
    assert subj_rh.pitches == ("C4", "D4", "E4", "F4", "D4", "E4", "C4")
    assert imit_lh.pitches == ("C3", "D3", "E3", "F3", "D3", "E3", "C3")
    assert inv_rh.pitches == ("A5", "G5", "F5", "E5", "G5", "F5", "A5")

    bundle = bach_score.bundle(subj_rh)
    assert len(bundle.noteheads) == 7
    assert len(bundle.ledgers) == 2  # Two C4 ledger lines!
    assert len(bundle.mobjects) == len(set(id(m) for m in bundle.mobjects))

    bracket_top = MotifBracket(bach_score, subj_rh, "Sujeto (Do)", side="above", color=GOLD_C)
    assert bracket_top.width > 0 and bracket_top.height > 0
    assert bracket_top.bracket.get_bottom()[1] > bach_score.note("sujeto-rh-do").get_top()[1]

    # Cross-system selection rejected by MotifBracket by default
    with pytest.raises(LilyPondError, match="múltiples sistemas"):
        MotifBracket(bach_score, bach_sel.by_staff("rh"), "Todo")

    # Spotlight produces non-empty dim + highlight animations
    spot = Spotlight(bach_score, [(subj_rh, GOLD_C), (imit_lh, BLUE_C)])
    assert len(spot.apply_animations()) == 3  # dimmed + 2 highlighted groups
    assert len(spot.restore_animations()) == 1

    # ExtractMotif clones without mutating original score coordinates
    orig_center = bach_score.note("sujeto-rh-do").get_center().copy()
    extractor = ExtractMotif(bach_score, subj_rh, color=GOLD_C)
    extracted_group, move_anims = extractor.move_animations(ORIGIN + UP * 2.0, scale=1.4, label_text="Sujeto")
    assert len(move_anims) == 2
    assert len(extracted_group) == 2
    assert bach_score.note("sujeto-rh-do").get_center() == pytest.approx(orig_center)

    # 2. Chopin Op. 28 No. 20: chord_at, HarmonicRow alignment & overlap check, VoiceLeadingArrow
    chopin_art = renderer.render_score(
        ROOT / "projects" / "studies" / "chopin_op28_20" / "score" / "chopin_op28_20_mm1_5.ly",
        ROOT / "projects" / "studies" / "chopin_op28_20" / "_build" / "lilypond",
    )
    chopin_events = read_note_events(chopin_art.events_json)
    chopin_score = DrawingScore(chopin_art.svg)
    chopin_score.scale_to_fit_width(11.6)
    chopin_sel = chopin_score.select(chopin_events)

    m1_chords = [
        (chopin_sel.chord_at(1, 1), "i"),
        (chopin_sel.chord_at(1, 2), "iv"),
        (chopin_sel.chord_at(1, 3), "V7"),
        (chopin_sel.chord_at(1, 4), "i"),
    ]
    assert all(len(c) >= 5 for c, _ in m1_chords)
    row = HarmonicRow.from_chords(chopin_score, m1_chords, system=1)
    assert len(row.labels) == 4
    ys = [lbl.get_center()[1] for lbl in row.labels]
    assert max(ys) - min(ys) < 1e-6  # Exact common baseline
    xs = [lbl.get_center()[0] for lbl in row.labels]
    assert xs == sorted(xs)
    for i in range(1, len(row.labels)):
        assert row.labels[i].get_left()[0] >= row.labels[i - 1].get_right()[0]

    # VoiceLeadingArrow between two distinct notes keeps endpoints outside both noteheads
    src_note = chopin_sel.chord_at(1, 1).by_staff("rh").highest()
    dst_note = chopin_sel.chord_at(1, 2).by_staff("rh").highest()
    assert src_note.pitch == "G4"
    assert dst_note.pitch == "Ab4"  # Highest pitch despite lexicographic n-10 < n-7!
    assert chopin_sel.chord_at(1, 2).by_staff("lh").lowest().pitch == "F1"
    arrow = VoiceLeadingArrow(chopin_score, src_note.id, dst_note.id, color=GOLD_C, curve="above")
    assert arrow.width > 0 and arrow.height > 0
    assert arrow.start_point[0] > chopin_score.note(src_note.id).get_center()[0]
    assert arrow.end_point[0] < chopin_score.note(dst_note.id).get_center()[0]


def test_analysis_capsules_and_qa_scripts_parse_without_manim():
    import ast

    for rel in (
        "projects/studies/bach_bwv772/scenes/bwv772_analysis_demo.py",
        "projects/studies/chopin_op28_20/scenes/chopin_op28_20_analysis_demo.py",
        "scripts/qa_bwv772_analysis_video.py",
        "scripts/qa_chopin_analysis_video.py",
    ):
        path = ROOT / rel
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
