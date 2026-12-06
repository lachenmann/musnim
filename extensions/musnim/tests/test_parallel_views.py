"""Unit and integration tests for pitch_space.py, views.py, and ScorePlayer view binding."""
from __future__ import annotations

import ast
from fractions import Fraction
import math
from pathlib import Path
import shutil

import pytest

from musnim.pitch_space import (
    ActivePitchState,
    active_pitch_state_from_step,
    build_keyboard_layout,
    build_pitch_class_circle,
    build_tonnetz_layout,
    detect_triads,
    format_pitch_name,
    pitch_class_name,
    pitch_to_midi,
    pitch_to_pitch_class,
    relative_pitch_ratios,
)
from musnim.semantic_notes import NoteEvent
from musnim.timeline import ScoreTimeline

REPO_ROOT = Path(__file__).resolve().parents[3]
PITCH_SPACE_FILE = REPO_ROOT / "extensions" / "musnim" / "src" / "musnim" / "pitch_space.py"
CHOPIN_LY = REPO_ROOT / "projects" / "studies" / "chopin_op28_20" / "score" / "chopin_op28_20_mm1_5.ly"


# ---------------------------------------------------------------------------
# Pure-Python pitch_space.py tests (run in headless CI without Manim)
# ---------------------------------------------------------------------------


def test_pitch_space_has_no_manim_import():
    tree = ast.parse(PITCH_SPACE_FILE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("manim")
        elif isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith("manim")


def test_midi_and_enharmonic_equivalences():
    assert pitch_to_midi("C4") == 60
    assert pitch_to_midi("A4") == 69
    assert pitch_to_midi("C-1") == 0

    # Standard and double-accidental enharmonics
    assert pitch_to_midi("Eb4") == pitch_to_midi("D#4") == 63
    assert pitch_to_midi("Fb4") == pitch_to_midi("E4") == 64
    assert pitch_to_midi("F##4") == pitch_to_midi("G4") == 67
    assert pitch_to_midi("B#3") == pitch_to_midi("C4") == 60
    assert pitch_to_midi("Cb4") == pitch_to_midi("B3") == 59
    assert pitch_to_midi("Abb3") == pitch_to_midi("G3") == 55

    assert pitch_to_pitch_class("Eb4") == pitch_to_pitch_class("D#") == 3
    assert pitch_to_pitch_class("F##") == 7

    assert pitch_class_name(3, language="en", prefer_flats=True) == "E♭"
    assert pitch_class_name(3, language="es", prefer_flats=True) == "Mi♭"
    assert pitch_class_name(6, language="es", prefer_flats=False) == "Fa♯"
    assert format_pitch_name("F##4", language="es", include_octave=True) == "Fa♯♯4"
    assert format_pitch_name("Ab3", language="en", include_octave=False) == "A♭"

    with pytest.raises(ValueError):
        pitch_to_midi("H4")
    with pytest.raises(ValueError):
        pitch_to_midi("C")


def test_keyboard_layout_ranges_and_geometry():
    kb = build_keyboard_layout("C2", "C6")
    assert kb.low_midi == 36
    assert kb.high_midi == 84
    assert len(kb.keys) == 49
    assert len(kb.white_keys) == 29
    assert len(kb.black_keys) == 20
    assert kb.total_width == pytest.approx(29.0)

    # White keys strictly increasing left to right
    white_xs = [k.x for k in kb.white_keys]
    assert white_xs == sorted(white_xs)
    assert len(set(white_xs)) == 29

    # C#4 sits between C4 and D4, positioned in the upper portion of the keybed
    c4 = kb.key("C4")
    cs4 = kb.key("C#4")
    d4 = kb.key("D4")
    assert c4.x < cs4.x < d4.x
    assert cs4.is_black and not c4.is_black
    assert cs4.y > c4.y

    # Black-key boundary range shifts cleanly to min_x == 0
    kb_black = build_keyboard_layout("F#3", "F#4")
    assert min(k.x - k.width / 2.0 for k in kb_black.keys) == pytest.approx(0.0)
    assert len(kb_black.keys) == 13

    with pytest.raises(KeyError):
        kb.key("C7")
    with pytest.raises(ValueError):
        build_keyboard_layout("C5", "C4")


def test_pitch_class_circle_chromatic_and_fifths():
    chrom = build_pitch_class_circle("chromatic", radius=2.0, tonic="C")
    assert len(chrom.nodes) == 12
    # C at 12 o'clock (0, +2), F# at 6 o'clock (0, -2)
    assert chrom.by_pc[0].x == pytest.approx(0.0, abs=1e-9)
    assert chrom.by_pc[0].y == pytest.approx(2.0, abs=1e-9)
    assert chrom.by_pc[6].x == pytest.approx(0.0, abs=1e-9)
    assert chrom.by_pc[6].y == pytest.approx(-2.0, abs=1e-9)
    # Clockwise polygon ordering for C minor {0, 3, 7}
    assert chrom.ordered_pitch_classes([7, 0, 3, 0]) == (0, 3, 7)
    assert len(chrom.polygon_vertices([7, 0, 3])) == 3
    assert chrom.polygon_edges([7, 0, 3]) == ((0, 3, 3), (3, 7, 4), (7, 0, 5))

    fifths = build_pitch_class_circle("fifths", radius=1.5, tonic="C")
    order = [n.pitch_class for n in fifths.nodes]
    assert order == [0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5]
    # In circle of fifths, C minor {0, 3, 7} orders clockwise as C(pos 0), G(pos 1), Eb(pos 9)
    assert fifths.ordered_pitch_classes([3, 7, 0]) == (0, 7, 3)
    # Dyad produces a single edge
    assert len(fifths.polygon_edges([0, 7])) == 1
    assert fifths.polygon_edges([0]) == ()


def test_tonnetz_geometry_and_chopin_triads():
    tonnetz = build_tonnetz_layout(tonic="C", q_range=(-1, 3), r_range=(-1, 1))
    assert len(tonnetz.nodes) == 15
    # Centered visually around (0, 0)
    xs = [n.x for n in tonnetz.nodes]
    ys = [n.y for n in tonnetz.nodes]
    assert (min(xs) + max(xs)) / 2.0 == pytest.approx(0.0, abs=1e-9)
    assert (min(ys) + max(ys)) / 2.0 == pytest.approx(0.0, abs=1e-9)

    # All 7 Chopin Op. 28 No. 20 triads detected accurately in both detect_triads & Tonnetz
    chopin_chords = [
        (["G3", "C4", "Eb4", "G4", "C2"], (0, "minor")),    # i  (Cm)
        (["Ab3", "C4", "F4", "Ab4", "F1"], (5, "minor")),   # iv (Fm)
        (["G3", "B3", "D4", "G4", "G1"], (7, "major")),     # V  (G)
        (["Eb3", "Ab3", "C4", "Eb4", "Ab1"], (8, "major")), # VI (Ab)
        (["F3", "Ab3", "Db4", "F4", "Db2"], (1, "major")),  # bII (Db)
        (["G3", "Bb3", "Eb4", "Eb2"], (3, "major")),        # V/VI (Eb)
        (["A3", "C4", "D4", "F#4", "D2"], (2, "major")),    # V7/V (D)
    ]
    for pitches, expected_triad in chopin_chords:
        pcs = [pitch_to_pitch_class(p) for p in pitches]
        assert expected_triad in detect_triads(pcs)
        tris = tonnetz.active_triangles(pcs)
        assert any(
            (t.root_pc, t.quality) == expected_triad for t in tris
        ), f"Falta tríada {expected_triad} en Tonnetz para {pitches}"


def test_tonnetz_against_real_chopin_events_json():
    if shutil.which("lilypond") is None or not CHOPIN_LY.exists():
        pytest.skip("LilyPond o partitura de Chopin no disponible en este entorno")
    from musnim import LilyPondRenderer
    from musnim.semantic_notes import read_note_events

    art = LilyPondRenderer().render_score(
        CHOPIN_LY, CHOPIN_LY.parents[1] / "_build" / "lilypond"
    )
    events = read_note_events(art.events_json)
    tl = ScoreTimeline.from_events(events, bpm=60.0)
    tonnetz = build_tonnetz_layout(tonic="C")

    # Verify measure 1 beats 1, 2, 3, 4 on the real extracted manifest
    expected_m1 = {
        Fraction(0): (0, "minor"),  # Cm
        Fraction(1): (5, "minor"),  # Fm
        Fraction(2): (7, "major"),  # G
        Fraction(3): (0, "minor"),  # Cm
    }
    by_beat = {step.beat: step for step in tl.steps}
    for beat, expected in expected_m1.items():
        state = active_pitch_state_from_step(by_beat[beat], timeline=tl)
        tris = tonnetz.active_triangles(state.active_pitch_classes)
        assert any((t.root_pc, t.quality) == expected for t in tris)


def test_active_pitch_state_with_ties_and_ratios():
    events = (
        NoteEvent(
            id="n-1", pitch="C3", onset_beats=0.0, duration_beats=2.0,
            staff="lh", voice="left", measure=1,
            onset=Fraction(0), duration=Fraction(1, 2),
        ),
        NoteEvent(
            id="n-2", pitch="C3", onset_beats=2.0, duration_beats=2.0,
            staff="lh", voice="left", measure=1,
            onset=Fraction(1, 2), duration=Fraction(1, 2),
            tie_from="n-1", is_tied_continuation=True,
        ),
        NoteEvent(
            id="n-3", pitch="Eb4", onset_beats=0.0, duration_beats=4.0,
            staff="rh", voice="right", measure=1,
            onset=Fraction(0), duration=Fraction(1),
        ),
        NoteEvent(
            id="n-4", pitch="G4", onset_beats=2.0, duration_beats=2.0,
            staff="rh", voice="right", measure=1,
            onset=Fraction(1, 2), duration=Fraction(1, 2),
        ),
    )
    tl = ScoreTimeline.from_events(events, bpm=60.0)
    steps_by_beat = {s.beat: s for s in tl.steps}

    # Beat 0: C3 (lh) + Eb4 (rh), both fresh attacks
    s0 = active_pitch_state_from_step(steps_by_beat[Fraction(0)], timeline=tl)
    assert s0.active_midis == frozenset({48, 63})
    assert s0.bass_pitch == "C3"
    assert s0.midi_to_staves[48] == ("lh",)
    assert s0.midi_to_staves[63] == ("rh",)
    assert all(not n.is_sustained for n in s0.notes)

    # Beat 2: C3 sustained via tie (n-2), Eb4 sustained from beat 0, G4 fresh attack
    s2 = active_pitch_state_from_step(steps_by_beat[Fraction(2)], timeline=tl)
    assert s2.active_midis == frozenset({48, 63, 67})
    by_id = {n.note_id: n for n in s2.notes}
    assert by_id["n-2"].is_sustained is True
    assert by_id["n-3"].is_sustained is True
    assert by_id["n-4"].is_sustained is False

    # Pedagogical just ratios relative to bass C3
    ratios = s2.relative_ratios(tuning="just", reduce_to_octave=True)
    assert ratios["C3"] == Fraction(1, 1)
    assert ratios["Eb4"] == Fraction(6, 5)
    assert ratios["G4"] == Fraction(3, 2)
    assert relative_pitch_ratios(["C4", "G4"], tuning="pythagorean")["G4"] == Fraction(3, 2)

    # Beat 4 (end): all released -> empty state
    s4 = active_pitch_state_from_step(steps_by_beat[Fraction(4)], timeline=tl)
    assert s4.is_empty
    assert s4.active_midis == frozenset()


# ---------------------------------------------------------------------------
# Manim integration tests (skipped cleanly when Manim is not installed)
# ---------------------------------------------------------------------------


def _assert_finite_bbox(mob) -> None:
    assert mob.width > 0 and math.isfinite(mob.width)
    assert mob.height > 0 and math.isfinite(mob.height)
    center = mob.get_center()
    assert all(math.isfinite(float(v)) for v in center)


def test_manim_parallel_views_construction_and_updates():
    pytest.importorskip("manim")
    import numpy as np

    from musnim import PianoKeyboardView, PitchClassCircleView, TonnetzView
    from musnim.playback import bind_views

    kb = PianoKeyboardView(
        low="F1", high="C5",
        staff_colors={"rh": "#E6B450", "lh": "#5FA8D3"},
    )
    circ_chrom = PitchClassCircleView(mode="chromatic", radius=1.2)
    circ_fifths = PitchClassCircleView(mode="fifths", radius=1.2)
    tonnetz = TonnetzView(tonic="C")

    for view in (kb, circ_chrom, circ_fifths, tonnetz):
        _assert_finite_bbox(view)

    # Move and scale PitchClassCircleView after construction to verify polygon tracks live centers
    circ_fifths.scale(0.85).shift(np.array([2.5, -1.2, 0.0]))

    events = (
        NoteEvent(id="n-1", pitch="C2", onset_beats=0.0, duration_beats=1.0, staff="lh", voice="left", measure=1),
        NoteEvent(id="n-2", pitch="Eb4", onset_beats=0.0, duration_beats=1.0, staff="rh", voice="right", measure=1),
        NoteEvent(id="n-3", pitch="G4", onset_beats=0.0, duration_beats=1.0, staff="rh", voice="right", measure=1),
        NoteEvent(id="n-4", pitch="G1", onset_beats=1.0, duration_beats=1.0, staff="lh", voice="left", measure=1),
        NoteEvent(id="n-5", pitch="B3", onset_beats=1.0, duration_beats=1.0, staff="rh", voice="right", measure=1),
        NoteEvent(id="n-6", pitch="D4", onset_beats=1.0, duration_beats=1.0, staff="rh", voice="right", measure=1),
    )
    tl = ScoreTimeline.from_events(events, bpm=60.0)
    on_step = bind_views(kb, circ_chrom, circ_fifths, tonnetz, timeline=tl)

    # Step 0: C minor chord
    on_step(tl.steps[0], [])
    assert kb.active_midis == frozenset({36, 63, 67})
    assert circ_chrom.active_pitch_classes == frozenset({0, 3, 7})
    assert any((t.root_pc, t.quality) == (0, "minor") for t in tonnetz.active_triads)

    # Polygon vertices of moved circ_fifths must sit right on its moved node centers
    poly_start = circ_fifths._polygon.get_start()
    c_center = circ_fifths._node_circles[0].get_center()
    assert float(np.linalg.norm(poly_start - c_center)) < 1e-6

    # Step 1: G major chord
    on_step(tl.steps[1], [])
    assert kb.active_midis == frozenset({31, 59, 62})
    assert any((t.root_pc, t.quality) == (7, "major") for t in tonnetz.active_triads)
    assert not any((t.root_pc, t.quality) == (0, "minor") for t in tonnetz.active_triads)

    # Clear all views
    for view in (kb, circ_chrom, circ_fifths, tonnetz):
        view.clear()
    assert kb.active_midis == frozenset()
    assert circ_chrom.active_pitch_classes == frozenset()
    assert tonnetz.active_triads == ()
