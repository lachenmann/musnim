"""Editorial 720p30 live-writing pilot: F. Chopin Op. 28 No. 20 (mm. 1-5).

Demonstrates Manim-style calligraphic score writing synchronized with polyphonic
audio (ff -> p) and parallel pitch-space views:
1. write_score_frame draws the empty staves (left-to-right), braces, clefs,
   3-flat key signatures, 4/4, Largo, bar numbers, and barlines.
2. ScorePlayer(..., mode='draw') writes every chord live on its attack beat
   (accidentals, outward ledgers, outline->fill noteheads, dots, stems, beams,
   hairpins, ff, rit., p) while HarmonicRow writes Roman numerals and
   PianoKeyboardView + TonnetzView illuminate in real time at 30 fps.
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
    ScorePlayer,
    TonnetzView,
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
MUTED = "#8A98B0"
RULE_COLOR = "#24324A"


class ChopinPrelude20WritePilotDemo(Scene):
    """Live calligraphic 720p30 pilot with Score + PianoKeyboardView + TonnetzView."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(e for e, _ in event_map)
        dynamics = read_dynamic_events(artifacts.events_json)

        # --- 1. Editorial header & footer ---
        title = Text(
            "Chopin — Preludio en Do menor, op. 28 nº 20 · cc. 1–5",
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
            "Escritura caligráfica en vivo · Dinámica real ff → p · Reloj frame-locked 30 fps",
            font_size=13,
            color="#6E7D96",
        ).move_to([0.0, -3.68, 0.0])

        # --- 2. Engraved score (keep filled glyphs at crisp native stroke_width=0) ---
        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(2.68)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to([0.0, 1.56, 0.0])
        score.set_color(IVORY)
        for mob in (*score.layers("staff"), *score.layers("hairpin")):
            mob.set_stroke(color=IVORY, width=0.82, opacity=1.0)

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
        row1_y = min(3.12, sys1_top + 0.22)
        harmonic_row_1 = HarmonicRow.from_chords(
            score,
            sys1_items,
            system=1,
            baseline_y=row1_y,
            color=GOLD,
            font_size=15,
            min_gap=0.10,
        )

        sys2_bot = float(score.get_bottom()[1])
        row2_y = sys2_bot - 0.19
        harmonic_row_2 = HarmonicRow.from_chords(
            score,
            sys2_items,
            system=2,
            baseline_y=row2_y,
            color=GOLD,
            font_size=15,
            min_gap=0.10,
        )

        label_by_beat = {
            ch.onset_beats: lbl
            for (ch, _), lbl in (
                list(zip(sys1_items, harmonic_row_1.labels))
                + list(zip(sys2_items, harmonic_row_2.labels))
            )
        }

        # --- 3. Lower panels: PianoKeyboardView + TonnetzView ---
        mid_rule = Line(
            [-6.45, -0.34, 0.0],
            [6.45, -0.34, 0.0],
            color=RULE_COLOR,
            stroke_width=1.1,
        )
        panel_sep = Line(
            [0.0, -0.50, 0.0],
            [0.0, -3.38, 0.0],
            color=RULE_COLOR,
            stroke_width=1.0,
        )
        kb_caption = Text(
            "TECLADO  ·  M.D. (oro)  ·  M.I. (carmín)",
            font_size=13,
            color=MUTED,
        ).move_to([-3.35, -0.62, 0.0])
        keyboard = PianoKeyboardView(
            low="F1",
            high="C5",
            width=5.85,
            height=1.80,
            staff_colors={"rh": GOLD, "lh": CARMINE},
            active_color=GOLD,
            white_key_fill=IVORY,
            bezel_fill="#121A2B",
            bezel_stroke="#2D3D59",
            felt_color="#7B2234",
            show_octave_labels=True,
        ).move_to([-3.35, -1.96, 0.0])

        tn_caption = Text(
            "RED DE TONNETZ  ·  Tríadas en Do menor",
            font_size=13,
            color=MUTED,
        ).move_to([3.35, -0.62, 0.0])
        tonnetz = TonnetzView(
            tonic="C",
            q_range=(-1, 3),
            r_range=(-1, 1),
            spacing=0.96,
            language="es",
            major_color=GOLD,
            minor_color=CARMINE,
            triangle_fill_opacity=0.46,
            active_node_color="#F7E4B2",
            show_triad_labels=True,
            show_legend=True,
        )
        if tonnetz.width > 5.75:
            tonnetz.scale_to_fit_width(5.75)
        if tonnetz.height > 2.50:
            tonnetz.scale_to_fit_height(2.50)
        tonnetz.move_to([3.35, -2.06, 0.0])

        # --- 4. Opening choreography: header -> empty chalkboard frame -> parallel views ---
        self.play(Write(title), FadeIn(top_rule), FadeIn(footer), run_time=0.85)
        self.add(score)
        self.play(write_score_frame(score, run_time=2.0, draw_stroke_width=1.45))
        self.play(
            FadeIn(mid_rule),
            FadeIn(panel_sep),
            FadeIn(kb_caption),
            FadeIn(keyboard),
            FadeIn(tn_caption),
            FadeIn(tonnetz),
            run_time=0.85,
        )
        self.wait(0.25)

        # --- 5. Live calligraphic drawing synchronized with Largo 54 BPM audio (ff -> p) ---
        player = ScorePlayer(
            self,
            score,
            events,
            dynamics=dynamics,
            bpm=54.0,
            staff_colors={"rh": GOLD, "lh": CARMINE},
            default_color=GOLD,
            base_color=IVORY,
            playhead_color=GOLD,
            views=[keyboard, tonnetz],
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
            audio_path=STUDY / "audio" / "chopin_write_pilot_mm1_5.wav",
            on_step=write_harmony,
        )

        self.wait(1.2)
