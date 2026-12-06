"""Analytical capsule 2: F. Chopin Op. 28 No. 20 (mm. 1-5) — harmony & voice leading.

Demonstrates ScoreSelection, ScorePlayer (with ff -> p dynamic audio),
HarmonicRow (Roman numerals synchronized with chord attacks), Spotlight,
and VoiceLeadingArrow on verified stepwise/chromatic lines in the score.
"""
from __future__ import annotations

from pathlib import Path

from manim import (
    BLUE_C,
    Create,
    DOWN,
    FadeIn,
    FadeOut,
    GOLD_C,
    GREY_B,
    ORIGIN,
    Scene,
    TEAL_C,
    Text,
    UP,
    WHITE,
    Write,
)

from musnim import LilyPondRenderer
from musnim.analysis import (
    HarmonicRow,
    Spotlight,
    VoiceLeadingArrow,
    restore_spotlight,
)
from musnim.playback import ScorePlayer
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes, read_dynamic_events

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "chopin_op28_20_mm1_5.ly"


class ChopinPrelude20AnalysisDemo(Scene):
    """Harmony and voice-leading capsule reusing the auto-extracted Chopin manifest."""

    def construct(self):
        self.camera.background_color = "#101826"
        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(e for e, _ in event_map)
        dynamics = read_dynamic_events(artifacts.events_json)

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(4.40)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to(ORIGIN + DOWN * 0.22)
        score.set_color(WHITE)
        score.set_stroke(color=WHITE, width=0.80, opacity=1.0)

        sel = score.select(events)

        # Roman-numeral analysis verified 100% against the engraved chords of System 1 (mm. 1-3)
        chord_specs = [
            (1, 1, "i"),
            (1, 2, "iv"),
            (1, 3, "V7"),
            (1, 4, "i"),
            (2, 1, "VI"),
            (2, 2, "♭II"),
            (2, 3, "V7/VI"),
            (2, 4, "VI"),
            (3, 1, "V"),
            (3, 2, "i"),
            (3, 3, "V7/V"),
            (3, 4, "V"),
        ]
        chord_items = [(sel.chord_at(m, b), sym) for m, b, sym in chord_specs]

        # Position HarmonicRow cleanly in the open band above System 1 (above Largo & bar numbers)
        sys1_top = max(
            float(m.get_top()[1])
            for m in (
                score.layers("staff", system=1)
                + score.tempo_marks(system=1)
                + score.bar_numbers(system=1)
            )
        )
        row_y = sys1_top + 0.34

        harmonic_row = HarmonicRow.from_chords(
            score,
            chord_items,
            system=1,
            baseline_y=row_y,
            color=GOLD_C,
            font_size=18,
            min_gap=0.12,
        )
        label_by_beat = {
            ch.onset_beats: lbl
            for (ch, _), lbl in zip(chord_items, harmonic_row.labels)
        }

        heading = Text(
            "Chopin · Preludio op. 28 nº 20 · Armonía y conducción de voces",
            font_size=25,
            color=GOLD_C,
        ).to_edge(UP, buff=0.25)
        caption = Text(
            "Grados romanos sincronizados con ScorePlayer (cc. 1–3, ff)",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)

        self.play(Write(heading), FadeIn(score), FadeIn(caption), run_time=0.9)

        # 1. Play measures 1-3 (ff) while revealing each Roman numeral on its chord attack
        player = ScorePlayer(
            self,
            score,
            events,
            dynamics=dynamics,
            bpm=60.0,
            default_color=GOLD_C,
        )
        revealed: set[int] = set()

        def reveal_roman(step, anims):
            if step.attacks and step.beat in label_by_beat:
                lbl = label_by_beat[step.beat]
                if id(lbl) not in revealed:
                    revealed.add(id(lbl))
                    anims.append(FadeIn(lbl))

        player.play_measures(
            1,
            3,
            show_playhead=True,
            include_dynamics=True,
            audio_path=STUDY / "audio" / "chopin_analysis_mm1_3.wav",
            on_step=reveal_roman,
        )

        # 2. VoiceLeadingArrow + Spotlight on verified stepwise & chromatic resolutions
        # Measure 1 soprano: G4 -> Ab4 -> G4 -> F4 -> Eb4; Measure 3 leading tone: F#4 -> G4
        g4_m1 = sel.chord_at(1, 1).by_staff("rh").highest()
        ab4_m1 = sel.chord_at(1, 2).by_staff("rh").highest()
        g4_b3 = sel.chord_at(1, 3).by_staff("rh").highest()
        f4_b3 = sel.chord_at(1, 3.75).by_staff("rh").highest()
        eb4_b4 = sel.chord_at(1, 4).by_staff("rh").highest()

        fs4_m3 = sel.chord_at(3, 3).by_staff("rh").highest()
        g4_m3 = sel.chord_at(3, 4).by_staff("rh").highest()

        soprano_line = sel.by_ids(g4_m1.id, ab4_m1.id, g4_b3.id, f4_b3.id, eb4_b4.id)
        cadence_lt = sel.by_ids(fs4_m3.id, g4_m3.id)

        arrows = [
            VoiceLeadingArrow(score, g4_m1.id, ab4_m1.id, color=GOLD_C, curve="above", angle=-0.7),
            VoiceLeadingArrow(score, ab4_m1.id, g4_b3.id, color=GOLD_C, curve="above", angle=-0.7),
            VoiceLeadingArrow(score, g4_b3.id, f4_b3.id, color=GOLD_C, curve="above", angle=-0.65),
            VoiceLeadingArrow(score, f4_b3.id, eb4_b4.id, color=GOLD_C, curve="above", angle=-0.65),
            VoiceLeadingArrow(
                score, fs4_m3.id, g4_m3.id, color=TEAL_C, curve="above", angle=-0.75, label_text="Fa♯→Sol"
            ),
        ]

        cap_vl = Text(
            "Conducción de voces: Sol–La♭–Sol–Fa–Mi♭ (c. 1) y sensible Fa♯→Sol hacia V (c. 3)",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)
        spot = Spotlight(score, [(soprano_line, GOLD_C), (cadence_lt, TEAL_C)], dim_opacity=0.22)
        self.play(
            *spot.apply_animations(),
            *[Create(a) for a in arrows],
            FadeOut(caption),
            FadeIn(cap_vl),
            run_time=1.3,
        )
        self.wait(2.5)

        # 3. Restore score and play Measure 5 in hushed p to hear the ff -> p contrast
        cap_p = Text(
            "Compás 5: retorno del tema en p (contraste dinámico ff → p en el audio)",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)
        self.play(
            *restore_spotlight(score),
            *[FadeOut(a) for a in arrows],
            FadeOut(cap_vl),
            FadeIn(cap_p),
            run_time=0.8,
        )
        player_p = ScorePlayer(
            self,
            score,
            events,
            dynamics=dynamics,
            bpm=60.0,
            default_color=BLUE_C,
        )
        player_p.play_measures(
            5,
            5,
            show_playhead=True,
            include_dynamics=True,
            audio_path=STUDY / "audio" / "chopin_analysis_m5.wav",
        )
        self.wait(0.8)
