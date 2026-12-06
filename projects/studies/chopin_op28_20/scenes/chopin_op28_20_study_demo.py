"""Public-domain study: F. Chopin, Prelude in C minor, Op. 28, No. 20 (mm. 1-5).

Exercises Layer B typography and dynamics (MetronomeMark "Largo", BarNumbers,
DynamicText ff -> p, TextScript "rit.") combined with Layer A (3-flat
KeySignature, dense chords, dotted rhythms, Beams, Hairpins, Accidentals,
and 128 per-notehead ledger lines), 100% driven by the auto-extracted
manifest with frame-locked synchronization and dynamic audio contrast.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from manim import (
    BLUE_C,
    Create,
    DOWN,
    DrawBorderThenFill,
    FadeIn,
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
from musnim.note_event_audio import make_note_schedule, synthesize_scheduled_notes
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
)

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "chopin_op28_20_mm1_5.ly"

INTRO_SECONDS = 3.0
SECONDS_PER_BEAT = 1.0
TAIL_SECONDS = 1.0


class ChopinPrelude20StudyDemo(Scene):
    """Progressive drawing of Chopin Op. 28 No. 20 (mm. 1-5) with ff -> p audio."""

    def construct(self):
        self.camera.background_color = "#101826"
        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        if artifacts.events_json is None:
            raise RuntimeError("musnim.ily no produjo el manifiesto .events.json")

        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(event for event, _ in event_map)
        dynamics = read_dynamic_events(artifacts.events_json)

        schedule = make_note_schedule(
            events,
            lead_in_seconds=INTRO_SECONDS,
            seconds_per_beat=SECONDS_PER_BEAT,
            polyphonic=True,
            tuning="just",
        )

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(5.05)
        if score.width > 12.6:
            score.scale_to_fit_width(12.6)
        score.move_to(ORIGIN + DOWN * 0.05)
        score.set_color(WHITE)
        score.set_stroke(color=WHITE, width=0.80, opacity=1.0)

        heading = Text(
            "F. Chopin · Preludio op. 28 nº 20 en Do menor (cc. 1–5)",
            font_size=26,
            color=GOLD_C,
        ).to_edge(UP, buff=0.28)
        caption = Text(
            "Capa B vectorial (PyCairo): Largo · ff → p · rit. · números de compás · 0 <text>",
            font_size=18,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.25)

        wav = synthesize_scheduled_notes(
            STUDY / "audio" / "chopin_op28_20_mm1_5.wav",
            schedule,
            include_low_c_intro=False,
            dynamics=dynamics,
        )
        self.add_sound(str(wav))

        drawn_ids: set[int] = set()
        frame_dt = 1.0 / float(self.camera.frame_rate)

        def until(target: float):
            gap = target - float(self.renderer.time)
            if gap > frame_dt * 0.5:
                self.wait(gap)

        def animate(*animations, duration: float):
            if not animations:
                return
            self.play(*animations, run_time=max(frame_dt, duration))

        def draw_system_frame(system: int, *, include_meter: bool, total_duration: float):
            staves = score.layers("staff", system=system)
            connectors = (
                score.layers("brace", system=system)
                + score.layers("system-bar", system=system)
                + score.layers("barline", system=system)
                + score.layers("span-bar", system=system)
            )
            clefs = score.layers("clef", system=system)
            keys = score.key_signatures(system=system)
            meters = score.layers("meter", system=system) if include_meter else ()
            tempos = score.tempo_marks(system=system)
            bar_nums = score.bar_numbers(system=system)

            animate(
                *[Create(mob, lag_ratio=0.10) for mob in staves],
                duration=total_duration * 0.42,
            )
            detail_anims = (
                [DrawBorderThenFill(mob) for mob in connectors]
                + [DrawBorderThenFill(mob) for mob in clefs]
                + [DrawBorderThenFill(mob) for mob in keys]
                + [DrawBorderThenFill(mob) for mob in meters]
                + [DrawBorderThenFill(mob) for mob in tempos]
                + [DrawBorderThenFill(mob) for mob in bar_nums]
            )
            if detail_anims:
                animate(*detail_anims, duration=total_duration * 0.58)

        # 0.0 .. 3.0 s: Title + both systems (staves, 3-flat key signatures, Largo, bar numbers).
        animate(Write(heading), FadeIn(caption), duration=0.6)
        draw_system_frame(1, include_meter=True, total_duration=1.2)
        draw_system_frame(2, include_meter=False, total_duration=1.0)
        until(INTRO_SECONDS)

        assoc, ledger_mobs = score.ledger_association()

        attacks_by_time: dict[float, list] = defaultdict(list)
        releases_by_time: dict[float, list] = defaultdict(list)
        for item in schedule:
            attacks_by_time[round(item.start_seconds, 6)].append(item)
            releases_by_time[round(item.end_seconds, 6)].append(item)

        timeline = sorted(set(attacks_by_time) | set(releases_by_time))
        end_time = max(item.end_seconds for item in schedule) + TAIL_SECONDS

        for idx, t in enumerate(timeline):
            until(t)
            next_t = timeline[idx + 1] if idx + 1 < len(timeline) else end_time
            budget = next_t - float(self.renderer.time)
            step_duration = min(0.32, max(frame_dt, budget * 0.85))
            anims = []

            for item in releases_by_time.get(t, ()):
                anims.append(score.note(item.event.id).animate.set_color(WHITE))

            batch = attacks_by_time.get(t, ())
            if batch:
                note_ids = [item.event.id for item in batch]

                for seg in assoc.ledgers_for_notes(note_ids):
                    mob = ledger_mobs[(seg.spanner_id, seg.index)]
                    if id(mob) not in drawn_ids:
                        drawn_ids.add(id(mob))
                        anims.append(Create(mob))

                for acc in score.accidentals_for_notes(note_ids):
                    if id(acc) not in drawn_ids:
                        drawn_ids.add(id(acc))
                        anims.append(DrawBorderThenFill(acc))

                for stem in score.stems_for_notes(note_ids):
                    if id(stem) not in drawn_ids:
                        drawn_ids.add(id(stem))
                        anims.append(Create(stem))

                for beam in score.beams_for_notes(note_ids):
                    if id(beam) not in drawn_ids:
                        drawn_ids.add(id(beam))
                        anims.append(Create(beam))

                for dot in score.dots_for_notes(note_ids):
                    if id(dot) not in drawn_ids:
                        drawn_ids.add(id(dot))
                        anims.append(DrawBorderThenFill(dot))

                for dyn in score.dynamics_for_notes(note_ids):
                    if id(dyn) not in drawn_ids:
                        drawn_ids.add(id(dyn))
                        dyn.set_color(GOLD_C)
                        anims.append(DrawBorderThenFill(dyn))

                for hp in score.hairpins_for_notes(note_ids):
                    if id(hp) not in drawn_ids:
                        drawn_ids.add(id(hp))
                        anims.append(Create(hp))

                for ts in score.text_scripts_for_notes(note_ids):
                    if id(ts) not in drawn_ids:
                        drawn_ids.add(id(ts))
                        ts.set_color(TEAL_C)
                        anims.append(DrawBorderThenFill(ts))

                for item in batch:
                    head = score.note(item.event.id)
                    # Visual dynamic contrast: warm gold for ff (mm. 1-4), cool blue for p (m. 5).
                    color = BLUE_C if (item.event.measure or 1) >= 5 else GOLD_C
                    head.set_color(color)
                    anims.append(DrawBorderThenFill(head))

            animate(*anims, duration=step_duration)

        until(end_time)
