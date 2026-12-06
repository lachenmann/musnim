"""Unit and Manim integration tests for writing_plan.py, writing.py, and ScorePlayer(mode='draw')."""
from __future__ import annotations

import ast
from fractions import Fraction
from pathlib import Path
import shutil

import pytest

from musnim.ledger_lines import (
    BoundingBox,
    LedgerAssociation,
    LedgerSegment,
    StaffRegion,
)
from musnim.score_layers import ScoreGraphic
from musnim.selection import ScoreLayerIndex
from musnim.semantic_notes import NoteEvent, RestEvent, SVGNoteRef
from musnim.writing_plan import (
    FRAME_ROLE_ORDER,
    build_score_writing_plan,
    draw_style_for_role,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
WRITING_PLAN_FILE = (
    REPO_ROOT / "extensions" / "musnim" / "src" / "musnim" / "writing_plan.py"
)
BACH_LY = REPO_ROOT / "projects" / "studies" / "bach_bwv772" / "score" / "bwv772_mm1_4.ly"
CHOPIN_LY = REPO_ROOT / "projects" / "studies" / "chopin_op28_20" / "score" / "chopin_op28_20_mm1_5.ly"


# ---------------------------------------------------------------------------
# Pure-Python writing_plan.py tests (CI-safe, zero Manim dependency)
# ---------------------------------------------------------------------------


def test_writing_plan_has_no_manim_import():
    tree = ast.parse(WRITING_PLAN_FILE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("manim")
        elif isinstance(node, ast.ImportFrom):
            assert not (node.module or "").startswith("manim")


def _synthetic_polyphonic_fixture():
    """Synthetic Layer A + Layer B polyphonic score with shared chord stem, beam, and ledgers."""
    layers = (
        # Intentionally scrambled order to verify deterministic frame sorting
        ScoreGraphic("barline", "bar-1", system=1, staff="rh", measure=1),
        ScoreGraphic("span-bar", "sbar-1", system=1, measure=1),
        ScoreGraphic("bar-number", "bnum-2", system=1, measure=2, text="2"),
        ScoreGraphic("tempo", "tempo-1", system=1, measure=1, text="Largo"),
        ScoreGraphic("meter", "meter-rh", system=1, staff="rh"),
        ScoreGraphic("key", "key-rh", system=1, staff="rh"),
        ScoreGraphic("clef", "clef-rh", system=1, staff="rh"),
        ScoreGraphic("brace", "brace-1", system=1),
        ScoreGraphic("staff", "staff-rh", system=1, staff="rh"),
        ScoreGraphic("staff", "staff-lh", system=1, staff="lh"),
        # Musical layers (Layer A + Layer B)
        ScoreGraphic("rest", "rest-1", system=1, staff="lh", voice="left", rest_id="r-1"),
        ScoreGraphic("accidental", "acc-1", owner="n-1", system=1, staff="rh"),
        ScoreGraphic("stem", "stem-chord-1", owner="n-1,n-2", system=1, staff="rh"),
        ScoreGraphic("stem", "stem-3", owner="n-3", system=1, staff="rh"),
        ScoreGraphic("beam", "beam-1", owner="n-1,n-2,n-3", system=1, staff="rh"),
        ScoreGraphic("dots", "dot-1", owner="n-1", system=1, staff="rh"),
        ScoreGraphic("articulation", "art-1", owner="n-1", system=1, staff="rh", subtype="staccato"),
        ScoreGraphic("dynamic", "dyn-1", owner="n-1,n-2", system=1, staff="rh", subtype="ff", measure=1),
        ScoreGraphic("hairpin", "hp-1", owner="n-1,n-3", system=1, staff="rh", subtype="decrescendo"),
        ScoreGraphic("text-script", "ts-1", owner="n-3", system=1, staff="rh", text="rit."),
        ScoreGraphic("stem", "stem-lh-1", owner="n-4", system=1, staff="lh"),
        ScoreGraphic("ledger", "led-lh", system=1, staff="lh"),
    )
    note_refs = {
        "n-1": SVGNoteRef("n-1", "svg-n1", "g", staff="rh", voice="right", system=1),
        "n-2": SVGNoteRef("n-2", "svg-n2", "g", staff="rh", voice="right", system=1),
        "n-3": SVGNoteRef("n-3", "svg-n3", "g", staff="rh", voice="right", system=1),
        "n-4": SVGNoteRef("n-4", "svg-n4", "g", staff="lh", voice="left", system=1),
    }
    events = (
        NoteEvent(id="n-1", pitch="Eb4", onset_beats=0.0, duration_beats=0.5, staff="rh", voice="right", measure=1, onset=Fraction(0), duration=Fraction(1, 8)),
        NoteEvent(id="n-2", pitch="G4", onset_beats=0.0, duration_beats=0.5, staff="rh", voice="right", measure=1, onset=Fraction(0), duration=Fraction(1, 8)),
        NoteEvent(id="n-3", pitch="C5", onset_beats=0.5, duration_beats=0.5, staff="rh", voice="right", measure=2, onset=Fraction(1, 8), duration=Fraction(1, 8)),
        NoteEvent(id="n-4", pitch="C2", onset_beats=0.5, duration_beats=0.5, staff="lh", voice="left", measure=2, onset=Fraction(1, 8), duration=Fraction(1, 8)),
    )
    rests = (
        RestEvent(id="r-1", kind="rest", onset_beats=0.0, duration_beats=0.5, onset=Fraction(0), duration=Fraction(1, 8), measure=1, staff="lh", voice="left"),
    )

    lh_staff = StaffRegion("staff-lh", BoundingBox(0.0, 10.0, 0.0, 1.0), staff="lh", system=1)
    # Deliberately store farther ledger (idx=0, y=-0.50) before closer ledger (idx=1, y=-0.25)
    seg_far = LedgerSegment("led-lh", 0, BoundingBox(2.0, 2.5, -0.52, -0.48))
    seg_near = LedgerSegment("led-lh", 1, BoundingBox(2.0, 2.5, -0.27, -0.23))
    assoc = LedgerAssociation(
        ledgers_by_note={"n-1": (), "n-2": (), "n-3": (), "n-4": (seg_far, seg_near)},
        staff_by_note={"n-4": lh_staff},
        staff_by_spanner={"led-lh": lh_staff},
        unassigned_segments=(),
    )
    return ScoreLayerIndex(layers=layers, note_refs=note_refs), events, rests, assoc


def test_writing_plan_frame_order_dedup_ledgers_and_orders():
    index, events, rests, assoc = _synthetic_polyphonic_fixture()

    plan = build_score_writing_plan(
        index, events, rests=rests, ledger_association=assoc, order="chronological"
    )
    assert plan.unscheduled_layer_ids == ()
    assert len(plan.all_scheduled_keys) == len(set(plan.all_scheduled_keys))

    # Frame role priorities are non-decreasing
    frame_prios = [FRAME_ROLE_ORDER[layer.role] for layer in plan.frame_layers]
    assert frame_prios == sorted(frame_prios)
    assert plan.frame_layers[0].role == "staff"
    assert plan.frame_layers[-1].role in {"barline", "span-bar"}

    # Step 0 has beat 0: rest -> accidental -> noteheads -> dots -> shared stem -> beam -> art -> hp -> dyn
    assert len(plan.steps) == 2
    s0_roles = [layer.role for layer in plan.steps[0].layers]
    assert s0_roles.index("rest") < s0_roles.index("accidental") < s0_roles.index("notehead")
    assert s0_roles.index("notehead") < s0_roles.index("dots") < s0_roles.index("stem")
    assert s0_roles.index("stem") < s0_roles.index("beam") < s0_roles.index("dynamic")
    # Shared chord stem & beam appear exactly ONCE across the entire plan
    assert sum(1 for k in plan.all_scheduled_keys if k == "layer:stem-chord-1") == 1
    assert sum(1 for k in plan.all_scheduled_keys if k == "layer:beam-1") == 1

    # Step 1 ledgers for n-4 are ordered strictly from the staff outward: seg_near (idx=1) before seg_far (idx=0)
    s1_ledgers = [layer for layer in plan.steps[1].layers if layer.role == "ledger"]
    assert [seg.ledger_index for seg in s1_ledgers] == [1, 0]

    # beam_trigger="last" defers beam-1 to step 1 (when n-3 completes the beamed group)
    plan_last = build_score_writing_plan(
        index, events, rests=rests, ledger_association=assoc, beam_trigger="last"
    )
    assert "layer:beam-1" not in [l.key for l in plan_last.steps[0].layers]
    assert "layer:beam-1" in [l.key for l in plan_last.steps[1].layers]
    assert plan_last.unscheduled_layer_ids == ()

    # order="by_voice": all rh steps come before all lh steps
    plan_voice = build_score_writing_plan(
        index, events, rests=rests, ledger_association=assoc, order="by_voice"
    )
    staves_seq = [s.staff for s in plan_voice.steps]
    assert staves_seq == ["rh", "rh", "lh", "lh"]
    assert plan_voice.unscheduled_layer_ids == ()

    # order="by_measure": one step per measure (m. 1, then m. 2)
    plan_meas = build_score_writing_plan(
        index, events, rests=rests, ledger_association=assoc, order="by_measure"
    )
    assert [s.measure for s in plan_meas.steps] == [1, 2]
    assert plan_meas.unscheduled_layer_ids == ()

    # Draw style classification check
    assert draw_style_for_role("staff") == "stroke"
    assert draw_style_for_role("ledger") == "stroke"
    assert draw_style_for_role("notehead") == "calligraphic"
    assert draw_style_for_role("dynamic") == "calligraphic"


def test_writing_plan_real_bach_and_chopin_coverage_and_dedup():
    if shutil.which("lilypond") is None:
        pytest.skip("LilyPond no disponible en este entorno")
    from musnim import LilyPondRenderer
    from musnim.semantic_notes import read_note_events, read_rest_events

    renderer = LilyPondRenderer()
    for ly_path in (BACH_LY, CHOPIN_LY):
        art = renderer.render_score(ly_path, ly_path.parents[1] / "_build" / "lilypond")
        index = ScoreLayerIndex.from_svg(art.svg)
        events = read_note_events(art.events_json)
        rests = read_rest_events(art.events_json)

        for order in ("chronological", "by_voice", "by_measure"):
            plan = build_score_writing_plan(index, events, rests=rests, order=order)
            keys = plan.all_scheduled_keys
            assert len(keys) == len(set(keys)), f"Claves duplicadas en {ly_path.name} ({order})"
            assert plan.unscheduled_layer_ids == (), (
                f"Capas sin planificar en {ly_path.name} ({order}): {plan.unscheduled_layer_ids}"
            )


# ---------------------------------------------------------------------------
# Manim integration tests (skipped cleanly when Manim is absent)
# ---------------------------------------------------------------------------


def test_calligraphic_draw_restores_exact_fill_and_zero_stroke():
    pytest.importorskip("manim")
    from manim import Circle, WHITE

    from musnim.writing import CalligraphicDraw, DirectionalStrokeDraw, ensure_score_styles

    # Simulate a LilyPond SVG glyph: fill_opacity=1.0, stroke_width=0.0
    glyph = Circle(radius=0.35, fill_color=WHITE, fill_opacity=1.0, stroke_width=0.0, stroke_opacity=1.0)
    anim = CalligraphicDraw(glyph, draw_stroke_width=1.8, outline_fraction=0.5)
    anim.begin()

    # Mid-outline phase (alpha=0.25): outline visible, fill still empty
    anim.interpolate(0.25)
    assert glyph.get_fill_opacity() == pytest.approx(0.0, abs=1e-6)
    assert glyph.get_stroke_width() == pytest.approx(1.8, abs=1e-6)
    assert glyph.get_stroke_opacity() == pytest.approx(1.0, abs=1e-6)

    # Completion: exact original fill_opacity=1.0 and stroke_width=0.0 restored!
    anim.interpolate(1.0)
    anim.finish()
    assert glyph.get_fill_opacity() == pytest.approx(1.0, abs=1e-6)
    assert glyph.get_stroke_width() == pytest.approx(0.0, abs=1e-6)
    assert glyph.get_stroke_opacity() == pytest.approx(1.0, abs=1e-6)

    # DirectionalStrokeDraw on a reversed horizontal line orients left-to-right and restores style
    from manim import Line

    rev_line = Line([3.0, 0.0, 0.0], [-3.0, 0.0, 0.0], color=WHITE, stroke_width=0.25, stroke_opacity=1.0)
    s_anim = DirectionalStrokeDraw(rev_line, orient_ltr=True, draw_stroke_width=1.4)
    s_anim.begin()
    s_anim.interpolate(0.5)
    # Left end starts at -3.0 after left-to-right orientation
    assert float(rev_line.points[0][0]) == pytest.approx(-3.0, abs=1e-4)
    s_anim.interpolate(1.0)
    s_anim.finish()
    assert rev_line.get_stroke_width() == pytest.approx(0.25, abs=1e-6)
    assert rev_line.get_stroke_opacity() == pytest.approx(1.0, abs=1e-6)


def test_score_player_draw_mode_drift_and_final_visibility():
    pytest.importorskip("manim")
    if shutil.which("lilypond") is None or not CHOPIN_LY.exists():
        pytest.skip("LilyPond o partitura de Chopin no disponible en este entorno")

    from types import SimpleNamespace
    from manim import GOLD_C, WHITE

    from musnim import LilyPondRenderer, ScorePlayer, write_score_frame
    from musnim.score_drawing_mobject import DrawingScore
    from musnim.semantic_notes import matched_svg_notes

    art = LilyPondRenderer().render_score(
        CHOPIN_LY, CHOPIN_LY.parents[1] / "_build" / "lilypond"
    )
    event_map = matched_svg_notes(art.svg, art.events_json)
    events = tuple(e for e, _ in event_map)
    score = DrawingScore(art.svg)
    score.set_color(WHITE)

    # Lightweight 30 fps clock stub executing animations synchronously without video I/O
    fps = 30.0
    renderer = SimpleNamespace(time=0.0)
    camera = SimpleNamespace(frame_rate=fps)
    step_drifts: list[float] = []

    class _HeadlessScene:
        def __init__(self):
            self.renderer = renderer
            self.camera = camera

        def add(self, *mobs):
            pass

        def add_sound(self, *args, **kwargs):
            pass

        def wait(self, duration: float = 1.0):
            frames = max(1, round(duration * fps))
            self.renderer.time += frames / fps

        def play(self, *anims, run_time: float = 1.0):
            for anim in anims:
                if hasattr(anim, "begin"):
                    anim.begin()
                    anim.interpolate(0.5)
                    anim.interpolate(1.0)
                    anim.finish()
            frames = max(1, round(run_time * fps))
            self.renderer.time += frames / fps

    scene = _HeadlessScene()
    frame_anim = write_score_frame(score, run_time=1.0)
    scene.play(frame_anim, run_time=1.0)

    # Measure 1 notes are hidden right after write_score_frame
    m1_events = [e for e in events if e.measure == 1]
    assert all(
        score.note(e.id).family_members_with_points()[0].get_fill_opacity() == pytest.approx(0.0)
        for e in m1_events
    )

    player = ScorePlayer(scene, score, events, bpm=54.0, default_color=GOLD_C, base_color=WHITE)

    def _record_drift(step, anims):
        del anims
        step_drifts.append(abs(scene.renderer.time - step.time_seconds))

    player.play_measures(
        1,
        1,
        mode="draw",
        play_audio=False,
        show_playhead=False,
        on_step=_record_drift,
    )

    # Frame-locked drift <= 1 frame at 30 fps across every step
    assert step_drifts
    assert max(step_drifts) <= (1.0 / fps) + 1e-6

    # 100% of Measure 1 noteheads finish crisp, visible, and with exact original stroke_width=0.0
    for ev in m1_events:
        leaf = score.note(ev.id).family_members_with_points()[0]
        assert leaf.get_fill_opacity() == pytest.approx(1.0, abs=1e-6)
        assert leaf.get_stroke_width() == pytest.approx(0.0, abs=1e-6)
