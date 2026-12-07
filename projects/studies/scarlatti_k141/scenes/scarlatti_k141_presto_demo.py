"""720p60 Presto stress-test pilot: Domenico Scarlatti — Sonata in D minor, K. 141 (mm. 1–18).

Exercises the full musnim engine under high-speed Presto demands (~92.6 ms per 16th note,
10.8 attacks/s, 63 repeated-note re-articulations, 5-note Spanish acciaccatura chords):
1. Calligraphic chalkboard frame (`write_score_frame`) for all 3 systems (mm. 1–18).
2. Agile `ScoreCamera` framing lock + wide closing pullback (`MovingCameraScene`).
3. `ScorePlayer(..., mode="draw", timbre="harpsichord", sample_rate=44100)` with a
   60 fps frame-locked clock and `TempoMap` (steady Presto dotted-quarter = 108 BPM,
   subtle idiomatic baroque cadence broadening at m. 17).
4. Live `PianoKeyboardView(low="C2", high="E6")` synchronized to every step with
   alternating luminous/deep harpsichord-jack re-articulation pulses on repeated notes.
"""
from __future__ import annotations

from pathlib import Path

from manim import (
    FadeIn,
    FadeOut,
    Line,
    MovingCameraScene,
    Text,
    UP,
    VGroup,
    Write,
)

from musnim import (
    LilyPondRenderer,
    PianoKeyboardView,
    ScoreCamera,
    ScorePlayer,
    TempoMap,
    write_score_frame,
)
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_rest_events,
)

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "scarlatti_k141_mm1_18.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
CARMINE = "#D45668"
MUTED = "#7C8BA6"
RULE_COLOR = "#24324A"

# Shared Presto TempoMap verified by QA:
# - mm. 1–16 (beats 0..24 in 3/8 => 1.5 quarter-beats per bar):
#   steady Presto at 162 qBPM (dotted quarter = 108 BPM, 16th = 92.6 ms)
# - m. 17 (beats 24..25.5): subtle baroque cadence broadening 162 -> 132 qBPM
# - m. 18 (beats 25.5..27): tonic cadence chord at 132 qBPM
PRESTO_TEMPO_MAP = (
    TempoMap.constant(162.0)
    .with_ramp(24.0, 25.5, target_bpm=132.0)
    .with_tempo_change(25.5, bpm=132.0)
)


class ScarlattiK141PrestoDemo(MovingCameraScene):
    """720p60 Presto stress-test pilot for Scarlatti K. 141 (mm. 1–18)."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(e for e, _ in event_map)
        rests = read_rest_events(artifacts.events_json)
        dynamics = read_dynamic_events(artifacts.events_json)

        # --- 1. Editorial header & subtle divider ---
        title = Text(
            "Domenico Scarlatti — Sonata en Re menor, K. 141 · cc. 1–18",
            font_size=22,
            color=IVORY,
        ).move_to([0.0, 3.60, 0.0])
        subtitle = Text(
            "Presto (negra con puntillo = 108) · Clave (harpsichord) · 60 fps",
            font_size=13,
            color=GOLD,
        ).move_to([0.0, 3.30, 0.0])
        top_rule = Line(
            [-6.55, 3.12, 0.0],
            [6.55, 3.12, 0.0],
            color=RULE_COLOR,
            stroke_width=1.2,
        )

        # --- 2. Engraved 3-system score (upper ~60% of canvas) ---
        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(4.25)
        if score.width > 12.6:
            score.scale_to_fit_width(12.6)
        score.move_to([0.0, 0.90, 0.0])
        score.set_color(IVORY)
        for mob in (*score.layers("staff"), *score.layers("slur")):
            mob.set_stroke(color=IVORY, width=0.80, opacity=1.0)

        # --- 3. Synchronized PianoKeyboardView (C2..E6 covers 100% of RH + LH) ---
        keyboard = PianoKeyboardView(
            low="C2",
            high="E6",
            width=11.8,
            height=1.52,
            staff_colors={"rh": GOLD, "lh": CARMINE},
            active_color=GOLD,
        ).move_to([0.0, -2.35, 0.0])

        legend_rh = Text("■ Mano derecha (re-ataque alternado)", font_size=12, color=GOLD)
        legend_sep = Text("·", font_size=12, color=MUTED)
        legend_lh = Text("■ Mano izquierda (acordes y acciaccaturas)", font_size=12, color=CARMINE)
        legend = VGroup(legend_rh, legend_sep, legend_lh).arrange(buff=0.22)
        legend.move_to([0.0, -3.45, 0.0])

        # --- 4. Camera setup + calligraphic chalkboard intro ---
        camera = ScoreCamera(self, min_width=4.0, default_padding=0.35, keep_in_bounds=True)

        self.play(
            Write(title),
            FadeIn(subtitle),
            FadeIn(top_rule),
            run_time=0.65,
        )
        self.add(score)
        self.play(
            write_score_frame(score, run_time=1.35, draw_stroke_width=1.35),
            FadeIn(keyboard, shift=UP * 0.15, run_time=0.80),
            FadeIn(legend, run_time=0.60),
        )

        # Subtle agile camera focus framing score + keyboard + legend cleanly (no cropped header)
        header_group = VGroup(title, subtitle, top_rule)
        self.play(
            camera.focus_mobjects_animation(
                [score, keyboard, legend],
                padding=0.34,
                extra_top=0.14,
                extra_bottom=0.14,
                run_time=0.50,
            ),
            FadeOut(header_group, run_time=0.35),
        )

        # --- 5. Full Presto live calligraphic draw + harpsichord audio + keyboard pulses ---
        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            dynamics=dynamics,
            tempo_map=PRESTO_TEMPO_MAP,
            timbre="harpsichord",
            sample_rate=44100,
            staff_colors={"rh": GOLD, "lh": CARMINE},
            default_color=GOLD,
            base_color=IVORY,
            playhead_color=GOLD,
            views=[keyboard],
            camera=camera,
        )
        player.play(
            mode="draw",
            show_playhead=True,
            play_audio=True,
            draw_stroke_width=1.35,
            beam_trigger="first",
            include_dynamics=True,
            clear_views_on_end=True,
        )

        # Smooth closing pullback to full editorial canvas
        self.play(
            camera.reset_animation(run_time=0.65),
            FadeIn(header_group, run_time=0.55),
        )
        self.wait(0.85)
