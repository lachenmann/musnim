"""Analytical capsule 1: J. S. Bach BWV 772 (mm. 1-4) — counterpoint & motifs.

Demonstrates ScoreSelection, ScorePlayer (playhead + polyphonic audio),
Spotlight, MotifBracket, and ExtractMotif reusing the auto-extracted manifest.
"""
from __future__ import annotations

from pathlib import Path

from manim import (
    BLUE_C,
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
    VGroup,
    WHITE,
    Write,
)

from musnim import LilyPondRenderer
from musnim.analysis import (
    ExtractMotif,
    MotifBracket,
    Spotlight,
)
from musnim.playback import ScorePlayer
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes, read_rest_events

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "bwv772_mm1_4.ly"


class BachInvention1AnalysisDemo(Scene):
    """Counterpoint capsule: subject, imitation, inversion, and motif extraction."""

    def construct(self):
        self.camera.background_color = "#101826"
        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(e for e, _ in event_map)
        rests = read_rest_events(artifacts.events_json)

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(4.35)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to(ORIGIN + DOWN * 0.05)
        score.set_color(WHITE)
        score.set_stroke(color=WHITE, width=0.85, opacity=1.0)

        # Declarative musical selections via ScoreSelection
        all_notes = score.select(events)
        subj_rh = all_notes.by_staff("rh").window("sujeto-rh-do", 7)
        imit_lh = all_notes.by_staff("lh").window("sujeto-lh-do", 7)
        inv_rh = all_notes.by_staff("rh").window("inversion-rh", 7)

        heading = Text(
            "Bach · BWV 772 · Sujeto, imitación e inversión",
            font_size=26,
            color=GOLD_C,
        ).to_edge(UP, buff=0.25)
        caption = Text(
            "Reproducción sincronizada con ScorePlayer (cc. 1–2)",
            font_size=19,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)

        self.play(Write(heading), FadeIn(score), FadeIn(caption), run_time=0.9)

        # 1. Synchronized playback of measures 1-2 with playhead + polyphonic audio
        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            bpm=60.0,
            selection_colors=[(subj_rh, GOLD_C), (imit_lh, BLUE_C)],
            staff_colors={"rh": GOLD_C, "lh": BLUE_C},
        )
        player.play_measures(
            1,
            2,
            show_playhead=True,
            audio_path=STUDY / "audio" / "bwv772_analysis_mm1_2.wav",
        )

        # 2. Spotlight + MotifBracket on Subject (RH) and Imitation (LH)
        cap_imit = Text(
            "Spotlight + MotifBracket: sujeto en mano derecha e imitación a la 8ª baja",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)
        spot_1 = Spotlight(score, [(subj_rh, GOLD_C), (imit_lh, BLUE_C)])
        br_subj = MotifBracket(
            score, subj_rh, "Sujeto (Do)", side="above", color=GOLD_C, font_size=18, buff=0.14
        )
        br_imit = MotifBracket(
            score, imit_lh, "Imitación", side="above", color=BLUE_C, font_size=17, buff=0.08, label_buff=0.08
        )
        self.play(
            *spot_1.apply_animations(),
            *br_subj.create_animations(),
            *br_imit.create_animations(),
            FadeOut(caption),
            FadeIn(cap_imit),
            run_time=1.2,
        )
        self.wait(2.2)

        # 3. Shift Spotlight to Subject vs Inversion (m. 3)
        cap_inv = Text(
            "En el compás 3 aparece la inversión melódica exacta del sujeto",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)
        spot_2 = Spotlight(score, [(subj_rh, GOLD_C), (inv_rh, TEAL_C)])
        br_inv = MotifBracket(
            score, inv_rh, "Inversión", side="above", color=TEAL_C, font_size=18, buff=0.12
        )
        self.play(
            FadeOut(br_imit),
            *spot_2.apply_animations(),
            *br_inv.create_animations(),
            FadeOut(cap_imit),
            FadeIn(cap_inv),
            run_time=1.2,
        )
        self.wait(2.0)

        # 4. ExtractMotif: stack subject above inversion for visual symmetry comparison
        ext_subj = ExtractMotif(score, subj_rh, color=GOLD_C, include_shared_beams=True)
        ext_inv = ExtractMotif(score, inv_rh, color=TEAL_C, include_shared_beams=True)
        self.add(ext_subj.clone, ext_inv.clone)

        _, subj_anims = ext_subj.move_animations(
            ORIGIN + UP * 1.05 + [1.2, 0.0, 0.0],
            scale=1.65,
            label_text="Sujeto (↑)",
            label_side="left",
            label_buff=0.45,
            label_font_size=22,
        )
        _, inv_anims = ext_inv.move_animations(
            ORIGIN + DOWN * 0.95 + [1.2, 0.0, 0.0],
            scale=1.65,
            label_text="Inversión (↓)",
            label_side="left",
            label_buff=0.45,
            label_font_size=22,
        )
        cap_sym = Text(
            "ExtractMotif: simetría interválica (+2 +2 +1 −3 +2 −4  ↔  −2 −2 −1 +3 −2 +4)",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.24)

        self.play(
            FadeOut(br_subj),
            FadeOut(br_inv),
            score.animate.set_opacity(0.08),
            *subj_anims,
            *inv_anims,
            FadeOut(cap_inv),
            FadeIn(cap_sym),
            run_time=1.6,
        )
        self.wait(3.2)
