"""Expressive 720p30 pilot: F. Chopin Op. 28 No. 20 (mm. 1-5) with TempoMap, piano_warm, and ScoreCamera.

Demonstrates Musnim's expressive performance & cinematography stack:
1. Empty chalkboard score frame drawn via write_score_frame in wide establishing shot.
2. ScoreCamera smoothly zooms into System 1 (mm. 1-3) preserving 16:9 margins.
3. ScorePlayer(..., mode='draw', timbre='piano_warm', tempo_map=TEMPO_MAP, follow_systems=True)
   draws every chord live synchronized with a warm dynamic-sensitive piano timbre and
   an authentic expressive TempoMap: steady Largo (54 BPM) in mm. 1-3, genuine ritardando
   across m. 4 (54 -> 32 BPM), expressive 0.40s breath before m. 5, and hushed p echo (46 BPM).
4. ScoreCamera pans cleanly to System 2 when crossing into m. 4 (framing rit. + m. 5 p)
   and pulls back smoothly to the full wide shot at the close.
"""
from __future__ import annotations

from pathlib import Path

from manim import (
    FadeIn,
    Line,
    MovingCameraScene,
    Text,
    Write,
)

from musnim import (
    LilyPondRenderer,
    ScoreCamera,
    ScorePlayer,
    TempoMap,
    write_score_frame,
)
from musnim.analysis import HarmonicRow
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes, read_dynamic_events

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "chopin_op28_20_mm1_5.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
CARMINE = "#D45668"
RULE_COLOR = "#24324A"

# Shared expressive TempoMap verified by QA:
# - mm. 1-3 (beats 0..12): steady Largo at 54 BPM (4.444s / measure)
# - m. 4 (beats 12..16): smooth ritardando 54 -> 32 BPM (5.710s, +28.5% slower than m. 1)
# - beat 16: 0.40s musical breath / caesura before the hushed p return
# - m. 5 (beats 16..20): calm piano echo at 46 BPM (5.217s)
EXPRESSIVE_TEMPO_MAP = (
    TempoMap.constant(54.0)
    .with_ramp(12.0, 16.0, target_bpm=32.0)
    .with_caesura(16.0, pause_seconds=0.40)
    .with_tempo_change(16.0, bpm=46.0)
)


class ChopinPrelude20ExpressivePilotDemo(MovingCameraScene):
    """Expressive 720p30 MovingCameraScene pilot with ritardando, piano_warm, and ScoreCamera."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(e for e, _ in event_map)
        dynamics = read_dynamic_events(artifacts.events_json)

        # --- 1. Wide establishing header & footer ---
        title = Text(
            "Chopin — Preludio en Do menor, op. 28 nº 20 · cc. 1–5",
            font_size=23,
            color=IVORY,
        ).move_to([0.0, 3.56, 0.0])
        top_rule = Line(
            [-6.45, 3.26, 0.0],
            [6.45, 3.26, 0.0],
            color=RULE_COLOR,
            stroke_width=1.2,
        )
        footer = Text(
            "TempoMap expresivo (rit. en c. 4) · Timbre piano_warm · Cámara analítica ScoreCamera",
            font_size=13,
            color="#6E7D96",
        ).move_to([0.0, -3.65, 0.0])

        # --- 2. Engraved score (generous height for sharp close-up camera framing) ---
        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(4.85)
        if score.width > 12.0:
            score.scale_to_fit_width(12.0)
        score.move_to([0.0, -0.05, 0.0])
        score.set_color(IVORY)
        for mob in (*score.layers("staff"), *score.layers("hairpin")):
            mob.set_stroke(color=IVORY, width=0.84, opacity=1.0)

        sel = score.select(events)
        sys1_chords = [
            (1, 1, "i"), (1, 2, "iv"), (1, 3, "V7"), (1, 4, "i"),
            (2, 1, "VI"), (2, 2, "♭II"), (2, 3, "V7/VI"), (2, 4, "VI"),
            (3, 1, "V"), (3, 2, "i"), (3, 3, "V7/V"), (3, 4, "V"),
        ]
        sys2_chords = [
            (4, 1, "V"), (4, 2, "i"), (4, 3, "V7/V"), (4, 4, "V"),
            (5, 1, "i"), (5, 2, "iv"), (5, 3, "V7"), (5, 4, "i"),
        ]
        sys1_items = [(sel.chord_at(m, b), sym) for m, b, sym in sys1_chords]
        sys2_items = [(sel.chord_at(m, b), sym) for m, b, sym in sys2_chords]

        sys1_top = max(
            float(m.get_top()[1])
            for m in (
                score.layers("staff", system=1)
                + score.tempo_marks(system=1)
                + score.bar_numbers(system=1)
            )
        )
        harmonic_row_1 = HarmonicRow.from_chords(
            score,
            sys1_items,
            system=1,
            baseline_y=min(3.02, sys1_top + 0.30),
            color=GOLD,
            font_size=19,
            min_gap=0.14,
        )

        sys2_bot = float(score.get_bottom()[1])
        harmonic_row_2 = HarmonicRow.from_chords(
            score,
            sys2_items,
            system=2,
            baseline_y=max(-3.30, sys2_bot - 0.30),
            color=GOLD,
            font_size=19,
            min_gap=0.14,
        )

        label_by_beat = {
            ch.onset_beats: lbl
            for (ch, _), lbl in (
                list(zip(sys1_items, harmonic_row_1.labels))
                + list(zip(sys2_items, harmonic_row_2.labels))
            )
        }

        # --- 3. Wide chalkboard intro -> smooth ScoreCamera zoom to System 1 ---
        camera = ScoreCamera(self, min_width=4.0, default_padding=0.42, keep_in_bounds=True)

        self.play(Write(title), FadeIn(top_rule), FadeIn(footer), run_time=0.80)
        self.add(score)
        self.play(write_score_frame(score, run_time=1.80, draw_stroke_width=1.45))
        camera.focus_system(
            score,
            1,
            include_mobjects=[harmonic_row_1],
            padding=0.48,
            run_time=0.95,
        )

        # --- 4. Expressive live drawing with TempoMap (rit. m.4), piano_warm, & ScoreCamera ---
        player = ScorePlayer(
            self,
            score,
            events,
            dynamics=dynamics,
            tempo_map=EXPRESSIVE_TEMPO_MAP,
            timbre="piano_warm",
            sample_rate=44100,
            staff_colors={"rh": GOLD, "lh": CARMINE},
            default_color=GOLD,
            base_color=IVORY,
            playhead_color=GOLD,
            camera=camera,
        )

        revealed: set[int] = set()

        def write_harmony(step, anims):
            if step.attacks and step.beat in label_by_beat:
                lbl = label_by_beat[step.beat]
                if id(lbl) not in revealed:
                    revealed.add(id(lbl))
                    anims.append(Write(lbl))

        player.play_measures(
            1,
            5,
            mode="draw",
            max_anim_seconds=0.26,
            draw_stroke_width=1.55,
            show_playhead=True,
            include_dynamics=True,
            audio_path=STUDY / "audio" / "chopin_expressive_pilot_mm1_5.wav",
            on_step=write_harmony,
            follow_systems=True,
            camera_padding=0.46,
            camera_extra_by_system={1: [harmonic_row_1], 2: [harmonic_row_2]},
            camera_transition_seconds=0.70,
        )

        # --- 5. Smooth pull-back to full establishing shot ---
        camera.reset(run_time=1.0)
        self.wait(1.0)
