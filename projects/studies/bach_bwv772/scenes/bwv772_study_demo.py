"""Public-domain study: J. S. Bach, Two-Part Invention No. 1 (BWV 772, mm. 1-4).

Driven 100% by the event manifest auto-extracted from musnim.ily, with
progressive drawing of staves, clefs, meters, rests, stems, beams, flags,
accidentals, and per-notehead ledger lines synchronized to polyphonic
just-intonation synthesis.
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
    Text,
    UP,
    WHITE,
    Write,
)

from musnim import LilyPondRenderer
from musnim.note_event_audio import make_note_schedule, synthesize_scheduled_notes
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes, read_rest_events

STUDY = Path(__file__).resolve().parents[1]
SCORE = STUDY / "score" / "bwv772_mm1_4.ly"

INTRO_SECONDS = 3.0
SECONDS_PER_BEAT = 1.0
TAIL_SECONDS = 1.0

STAFF_COLORS = {
    "rh": GOLD_C,
    "lh": BLUE_C,
}


class BachInvention1StudyDemo(Scene):
    """Progressive drawing and polyphonic playback of BWV 772 mm. 1-4."""

    def construct(self):
        self.camera.background_color = "#101826"
        artifacts = LilyPondRenderer().render_score(
            SCORE, STUDY / "_build" / "lilypond"
        )
        if artifacts.events_json is None:
            raise RuntimeError("musnim.ily no produjo el manifiesto .events.json")

        event_map = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(event for event, _ in event_map)
        rests = read_rest_events(artifacts.events_json)

        schedule = make_note_schedule(
            events,
            lead_in_seconds=INTRO_SECONDS,
            seconds_per_beat=SECONDS_PER_BEAT,
            polyphonic=True,
            tuning="just",
        )

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(5.0)
        if score.width > 12.6:
            score.scale_to_fit_width(12.6)
        score.move_to(ORIGIN)
        score.set_color(WHITE)
        score.set_stroke(color=WHITE, width=0.85, opacity=1.0)

        heading = Text(
            "J. S. Bach · Invención nº 1 en Do mayor, BWV 772 (cc. 1–4)",
            font_size=26,
            color=GOLD_C,
        ).to_edge(UP, buff=0.30)
        caption = Text(
            "Manifiesto auto-extraído desde musnim.ily · Capa A vectorial (0 <text>)",
            font_size=19,
            color=GREY_B,
        ).to_edge(DOWN, buff=0.28)

        wav = synthesize_scheduled_notes(
            STUDY / "audio" / "bwv772_mm1_4.wav",
            schedule,
            include_low_c_intro=False,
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

        def draw_frame(system: int, *, include_meter: bool, total_duration: float):
            staves = score.layers("staff", system=system)
            connectors = (
                score.layers("brace", system=system)
                + score.layers("system-bar", system=system)
                + score.layers("barline", system=system)
                + score.layers("span-bar", system=system)
            )
            clefs = score.layers("clef", system=system)
            meters = score.layers("meter", system=system) if include_meter else ()
            keys = score.key_signatures(system=system)

            animate(
                *[Create(mob, lag_ratio=0.12) for mob in staves],
                duration=total_duration * 0.45,
            )
            detail_anims = (
                [DrawBorderThenFill(mob) for mob in connectors]
                + [DrawBorderThenFill(mob) for mob in clefs]
                + [DrawBorderThenFill(mob) for mob in keys]
                + [DrawBorderThenFill(mob) for mob in meters]
            )
            if detail_anims:
                animate(*detail_anims, duration=total_duration * 0.55)

        # 0.0 .. 3.0 s: Title + both PianoStaff systems.
        animate(Write(heading), FadeIn(caption), duration=0.6)
        draw_frame(1, include_meter=True, total_duration=1.2)
        draw_frame(2, include_meter=False, total_duration=1.0)
        until(INTRO_SECONDS)

        assoc, ledger_mobs = score.ledger_association()

        attacks_by_time: dict[float, list] = defaultdict(list)
        releases_by_time: dict[float, list] = defaultdict(list)
        rests_by_time: dict[float, list] = defaultdict(list)

        for item in schedule:
            attacks_by_time[round(item.start_seconds, 6)].append(item)
            releases_by_time[round(item.end_seconds, 6)].append(item)

        for rest in rests:
            onset_beats = float(rest.onset * 4) if rest.onset is not None else rest.onset_beats
            t_rest = round(INTRO_SECONDS + onset_beats * SECONDS_PER_BEAT, 6)
            rests_by_time[t_rest].append(rest)

        timeline = sorted(set(attacks_by_time) | set(releases_by_time) | set(rests_by_time))
        end_time = max(item.end_seconds for item in schedule) + TAIL_SECONDS

        for idx, t in enumerate(timeline):
            until(t)
            next_t = timeline[idx + 1] if idx + 1 < len(timeline) else end_time
            budget = next_t - float(self.renderer.time)
            step_duration = min(0.24, max(frame_dt, budget))
            anims = []

            for item in releases_by_time.get(t, ()):
                anims.append(score.note(item.event.id).animate.set_color(WHITE))

            for rest in rests_by_time.get(t, ()):
                mob = score.rest_by_id(rest.id)
                if id(mob) not in drawn_ids:
                    drawn_ids.add(id(mob))
                    anims.append(DrawBorderThenFill(mob))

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

                for flag in score.flags_for_notes(note_ids):
                    if id(flag) not in drawn_ids:
                        drawn_ids.add(id(flag))
                        anims.append(DrawBorderThenFill(flag))

                for dot in score.dots_for_notes(note_ids):
                    if id(dot) not in drawn_ids:
                        drawn_ids.add(id(dot))
                        anims.append(DrawBorderThenFill(dot))

                for tie in score.ties_for_notes(note_ids):
                    if id(tie) not in drawn_ids:
                        drawn_ids.add(id(tie))
                        anims.append(Create(tie))

                for item in batch:
                    head = score.note(item.event.id)
                    head.set_color(STAFF_COLORS.get(item.event.staff or "", GOLD_C))
                    anims.append(DrawBorderThenFill(head))

            animate(*anims, duration=step_duration)

        until(end_time)
