"""M3.2 laboratory: progressive vector drawing of a polyphonic multi-system score.

Demonstrates chords with shared stems, two independent voices on one staff,
two staves (PianoStaff), two systems (\\break), a flat accidental, stemless
whole-note chords, and exact per-notehead ledger-line association in both
staves and systems. Audio is original just-intonation synthesis driven by
the same polyphonic event manifest.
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
from musnim.note_event_audio import make_note_schedule, synthesize_scheduled_notes
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes

PROJECT = Path(__file__).resolve().parents[1]
SCORES = PROJECT / "score"

INTRO_SECONDS = 4.0
SECONDS_PER_BEAT = 1.5
ATTACK_ANIM_SECONDS = 0.45
RELEASE_ANIM_SECONDS = 0.20

VOICE_COLORS = {
    "soprano": GOLD_C,
    "alto": TEAL_C,
    "bass": BLUE_C,
}


class PolyphonicScoreDrawingDemo(Scene):
    """Draw a 2-staff, 2-system polyphonic score synchronized with exact ratios."""

    def construct(self):
        self.camera.background_color = "#101826"
        svg = LilyPondRenderer().render_svg(
            SCORES / "polyphonic_ledgers.ly",
            PROJECT / "_build" / "lilypond",
        )
        event_map = matched_svg_notes(
            svg, SCORES / "polyphonic_ledgers_events.json"
        )
        events = tuple(event for event, _ in event_map)
        schedule = make_note_schedule(
            events,
            lead_in_seconds=INTRO_SECONDS,
            seconds_per_beat=SECONDS_PER_BEAT,
            polyphonic=True,
            tuning="just",
        )

        score = DrawingScore(svg)
        score.scale_to_fit_height(5.1)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to(ORIGIN)
        score.set_color(WHITE)
        score.set_stroke(color=WHITE, width=0.9, opacity=1.0)

        heading = Text(
            "Polifonía, acordes y líneas adicionales",
            font_size=30,
            color=GOLD_C,
        ).to_edge(UP, buff=0.30)

        def make_caption(label: str) -> Text:
            return Text(label, font_size=20, color=GREY_B).to_edge(DOWN, buff=0.28)

        caption = make_caption("Grabado LilyPond 2.26 · 2 pentagramas · 2 sistemas")

        wav = synthesize_scheduled_notes(
            PROJECT / "audio" / "polyphonic_ledgers_22s.wav",
            schedule,
            include_low_c_intro=False,
        )
        self.add_sound(str(wav))

        elapsed = 0.0
        drawn_ids: set[int] = set()

        def until(target: float):
            nonlocal elapsed
            if target < elapsed - 1e-6:
                raise ValueError(
                    f"Evento visual ({target:.3f}s) anterior al tiempo actual ({elapsed:.3f}s)"
                )
            if target > elapsed + 1e-6:
                self.wait(target - elapsed)
                elapsed = target

        def animate(*animations, duration: float):
            nonlocal elapsed
            self.play(*animations, run_time=duration)
            elapsed += duration

        def draw_system_frame(system: int, *, include_meter: bool, total_duration: float):
            frame_steps = []
            staves = score.layers("staff", system=system)
            if staves:
                frame_steps.append(
                    ([Create(mob, lag_ratio=0.18) for mob in staves], 0.45)
                )
            connectors = (
                score.layers("brace", system=system)
                + score.layers("system-bar", system=system)
            )
            clefs = score.layers("clef", system=system)
            if connectors or clefs:
                frame_steps.append(
                    (
                        [DrawBorderThenFill(mob) for mob in connectors]
                        + [DrawBorderThenFill(mob) for mob in clefs],
                        0.35 if include_meter else 0.55,
                    )
                )
            if include_meter:
                meters = score.layers("meter", system=system)
                if meters:
                    frame_steps.append(
                        ([DrawBorderThenFill(mob) for mob in meters], 0.20)
                    )
            for anims, weight in frame_steps:
                animate(*anims, duration=total_duration * weight)

        def draw_system_bars(system: int, duration: float, *, max_x: float | None = None):
            bar_mobs = (
                score.layers("barline", system=system)
                + score.layers("span-bar", system=system)
            )
            anims = []
            for mob in bar_mobs:
                if max_x is not None and mob.get_center()[0] > max_x:
                    continue
                if id(mob) not in drawn_ids:
                    drawn_ids.add(id(mob))
                    anims.append(Create(mob))
            if anims:
                animate(*anims, duration=duration)

        # 0.0 .. 4.0 s: Title, caption, and System 1 staff frame.
        animate(Write(heading), FadeIn(caption), duration=0.8)
        draw_system_frame(1, include_meter=True, total_duration=2.8)
        until(INTRO_SECONDS)

        # Group scheduled attacks and releases by timestamp from the single timeline.
        attacks_by_time: dict[float, list] = defaultdict(list)
        releases_by_time: dict[float, list] = defaultdict(list)
        for item in schedule:
            attacks_by_time[round(item.start_seconds, 6)].append(item)
            releases_by_time[round(item.end_seconds - RELEASE_ANIM_SECONDS, 6)].append(item)

        # Precompute exact notehead-to-ledger map once on the scaled score.
        assoc, ledger_mobs = score.ledger_association()

        section_captions = {
            round(INTRO_SECONDS + 2 * SECONDS_PER_BEAT, 6): "Compás 1 · Do mayor (4:5:6) · líneas opuestas entre pentagramas",
            round(INTRO_SECONDS + 4 * SECONDS_PER_BEAT, 6): "Sistema 2 · Do menor (10:12:15) · bemol + líneas adicionales",
            round(INTRO_SECONDS + 6 * SECONDS_PER_BEAT, 6): "Compás 2 · Sol mayor · acordes y voces simultáneas",
            round(INTRO_SECONDS + 8 * SECONDS_PER_BEAT, 6): "Compás 3 · Do mayor · redondas sin plica",
        }

        system2_drawn = False
        sys2_start = round(INTRO_SECONDS + 4 * SECONDS_PER_BEAT, 6)

        all_times = sorted(set(attacks_by_time) | set(releases_by_time))
        for t in all_times:
            # Draw System 1 barlines and System 2 staff frame ahead of Beat 4.
            if not system2_drawn and t >= sys2_start - 0.5:
                until(sys2_start - 2.2)
                draw_system_bars(1, duration=0.35)
                draw_system_frame(2, include_meter=False, total_duration=1.25)
                system2_drawn = True

            until(t)

            if t in releases_by_time:
                release_anims = [
                    score.note(item.event.id).animate.set_color(WHITE)
                    for item in releases_by_time[t]
                ]
                animate(*release_anims, duration=RELEASE_ANIM_SECONDS)

            if t in attacks_by_time:
                batch = attacks_by_time[t]
                note_ids = [item.event.id for item in batch]
                anims = []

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

                for item in batch:
                    head = score.note(item.event.id)
                    color = VOICE_COLORS.get(item.event.voice or "", GOLD_C)
                    head.set_color(color)
                    anims.append(DrawBorderThenFill(head))

                if t == round(INTRO_SECONDS + 8 * SECONDS_PER_BEAT, 6):
                    # Draw interior measure 2-3 barline with the downbeat of Measure 3.
                    m3_x = min(score.note(nid).get_center()[0] for nid in note_ids)
                    for mob in (
                        score.layers("barline", system=2)
                        + score.layers("span-bar", system=2)
                    ):
                        if mob.get_center()[0] < m3_x and id(mob) not in drawn_ids:
                            drawn_ids.add(id(mob))
                            anims.append(Create(mob))

                if t in section_captions:
                    next_caption = make_caption(section_captions[t])
                    anims.append(FadeOut(caption))
                    anims.append(FadeIn(next_caption))
                    caption = next_caption

                animate(*anims, duration=ATTACK_ANIM_SECONDS)

                # Close System 2 with its final double barline during the whole-note hold.
                if t == round(INTRO_SECONDS + 8 * SECONDS_PER_BEAT, 6):
                    until(t + 1.2)
                    draw_system_bars(2, duration=0.65)

        until(max(item.end_seconds for item in schedule))
