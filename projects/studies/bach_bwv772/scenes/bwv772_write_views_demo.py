"""Editorial 720p30 live-writing pilot: J. S. Bach BWV 772 (mm. 1-4) with parallel views.

Constructs the empty two-system score frame via write_score_frame, then runs
ScorePlayer(..., mode='draw') at 30 fps coupled to a bicolor PianoKeyboardView
and live PitchClassCircleView (circle of fifths) as sixteenth notes write in
real time to the two-voice counterpoint.
"""
from __future__ import annotations

from pathlib import Path

from manim import (
    FadeIn,
    Line,
    Scene,
    Text,
    Write,
)

from musnim import (
    LilyPondRenderer,
    PianoKeyboardView,
    PitchClassCircleView,
    ScorePlayer,
    write_score_frame,
)
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes, read_rest_events

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "bwv772_mm1_4.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
SKY = "#5FA8D3"
MUTED = "#8A98B0"
RULE_COLOR = "#24324A"


class BachInvention1WriteViewsDemo(Scene):
    """Live calligraphic 720p30 Bach Invention No. 1 with Keyboard & Circle of Fifths."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(e for e, _ in event_map)
        rests = read_rest_events(artifacts.events_json)

        # --- 1. Header & footer ---
        title = Text(
            "Bach — Invención nº 1 en Do mayor, BWV 772 · cc. 1–4",
            font_size=22,
            color=IVORY,
        ).move_to([0.0, 3.60, 0.0])
        top_rule = Line(
            [-6.45, 3.32, 0.0],
            [6.45, 3.32, 0.0],
            color=RULE_COLOR,
            stroke_width=1.2,
        )
        footer = Text(
            "Escritura caligráfica en vivo · PianoKeyboardView + PitchClassCircleView · 30 fps",
            font_size=13,
            color="#6E7D96",
        ).move_to([0.0, -3.68, 0.0])

        # --- 2. Engraved score (crisp native stroke_width=0 on filled glyphs) ---
        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(2.75)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to([0.0, 1.56, 0.0])
        score.set_color(IVORY)
        for mob in score.layers("staff"):
            mob.set_stroke(color=IVORY, width=0.84, opacity=1.0)

        # --- 3. Lower panels: PianoKeyboardView + PitchClassCircleView ---
        mid_rule = Line(
            [-6.45, -0.08, 0.0],
            [6.45, -0.08, 0.0],
            color=RULE_COLOR,
            stroke_width=1.1,
        )
        panel_sep = Line(
            [1.15, -0.28, 0.0],
            [1.15, -3.35, 0.0],
            color=RULE_COLOR,
            stroke_width=1.0,
        )
        kb_caption = Text(
            "TECLADO  ·  M.D. (oro)  ·  M.I. (azul)",
            font_size=13,
            color=MUTED,
        ).move_to([-2.75, -0.40, 0.0])
        keyboard = PianoKeyboardView(
            low="F2",
            high="A5",
            width=6.60,
            height=1.92,
            staff_colors={"rh": GOLD, "lh": SKY},
            active_color=GOLD,
            white_key_fill=IVORY,
            bezel_fill="#121A2B",
            bezel_stroke="#2D3D59",
            felt_color="#2D4A6B",
            show_octave_labels=True,
        ).move_to([-2.75, -1.85, 0.0])

        circ_caption = Text(
            "CÍRCULO DE QUINTAS  ·  Intervalos en vivo",
            font_size=13,
            color=MUTED,
        ).move_to([3.90, -0.40, 0.0])
        circle = PitchClassCircleView(
            mode="fifths",
            tonic="C",
            radius=1.18,
            language="es",
            staff_colors={"rh": GOLD, "lh": SKY},
            active_color=GOLD,
            polygon_color="#C7DDF0",
            polygon_fill_opacity=0.22,
            tonic_ring_color=GOLD,
        ).move_to([3.90, -1.98, 0.0])

        # --- 4. Opening choreography ---
        self.play(Write(title), FadeIn(top_rule), FadeIn(footer), run_time=0.8)
        self.add(score)
        self.play(write_score_frame(score, run_time=1.8, draw_stroke_width=1.45))
        self.play(
            FadeIn(mid_rule),
            FadeIn(panel_sep),
            FadeIn(kb_caption),
            FadeIn(keyboard),
            FadeIn(circ_caption),
            FadeIn(circle),
            run_time=0.8,
        )
        self.wait(0.2)

        # --- 5. Live calligraphic playback of mm. 1-4 at 30 fps ---
        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            bpm=64.0,
            staff_colors={"rh": GOLD, "lh": SKY},
            default_color=GOLD,
            base_color=IVORY,
            playhead_color=GOLD,
            views=[keyboard, circle],
        )
        player.play_measures(
            1,
            4,
            mode="draw",
            max_anim_seconds=0.14,
            draw_stroke_width=1.45,
            show_playhead=True,
            audio_path=STUDY / "audio" / "bwv772_write_views_mm1_4.wav",
        )
        self.wait(1.0)
