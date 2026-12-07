"""Analytical 720p30 pilot: R. Strauss — Also sprach Zarathustra, Op. 30 (mm. 1–21, 3-staff Particell).

Demonstrates Musnim 0.1.0 on the complete 21-measure Sunrise introduction:
1. Editorial title card -> calligraphic chalkboard frame (`write_score_frame`).
2. `ScoreCamera(keep_in_bounds=False)` following all 5 phrase-aligned systems (`follow_systems=True`),
   with non-active systems dimmed gracefully so every system's 3 staves, badges, `MotifBracket`,
   and `HarmonicRow` read razor-clean in 16:9 with zero collisions.
3. Solemn `TempoMap` (*Sehr breit* at 84 BPM, broadening to 60 BPM across mm. 19–21).
4. Closing wide pullback restoring all 5 systems (21 measures) at 100% ivory clarity with
   clean editorial header and structural summary footer.
"""
from __future__ import annotations

from pathlib import Path

from manim import (
    FadeIn,
    FadeOut,
    Line,
    MovingCameraScene,
    SurroundingRectangle,
    Text,
    VGroup,
    Write,
)

from musnim import (
    DrawingScore,
    HarmonicRow,
    LilyPondRenderer,
    MotifBracket,
    ScoreCamera,
    ScorePlayer,
    TempoMap,
    write_score_frame,
)
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_rest_events,
)

PROJECT = Path(__file__).resolve().parents[1]
SCORE = PROJECT / "score" / "zarathustra_particell_mm1_21.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
AZURE = "#5BA8D6"
CARMINE = "#D45668"
MUTED = "#8B9BB6"
RULE_COLOR = "#24324A"

# Shared solemn TempoMap (*Sehr breit*) verified by QA:
# - mm. 1–18 (beats 0..72): steady broad pulse at 84 BPM (~2.86s/measure)
# - mm. 19–21 (beats 72..84): grand broadening 84 -> 60 BPM into the fff tutti & solo organ
ZARATHUSTRA_TEMPO_MAP = (
    TempoMap.constant(84.0)
    .with_ramp(72.0, 84.0, target_bpm=60.0)
)


def _system_staff_bounds(score: DrawingScore, sys_idx: int) -> tuple[float, float, float, float]:
    """Return (x_min, x_max, y_min, y_max) across the 3 staves of one system."""
    staves = list(score.layers("staff", system=sys_idx))
    if not staves:
        staves = list(score.layers("staff"))
    x_min = min(float(m.get_left()[0]) for m in staves)
    x_max = max(float(m.get_right()[0]) for m in staves)
    y_min = min(float(m.get_bottom()[1]) for m in staves)
    y_max = max(float(m.get_top()[1]) for m in staves)
    return x_min, x_max, y_min, y_max


def _with_backdrop(mob, *, buff: float = 0.08, corner_radius: float = 0.08) -> VGroup:
    """Wrap an overlay text/row in a clean dark translucent pill for zero clash over dimmed staves."""
    bg = SurroundingRectangle(
        mob,
        buff=buff,
        fill_color=BG_COLOR,
        fill_opacity=0.92,
        stroke_color=RULE_COLOR,
        stroke_width=0.9,
        corner_radius=corner_radius,
    )
    return VGroup(bg, mob)


_FRAME_ROLES = frozenset(
    {"staff", "clef", "meter", "key", "barline", "brace", "bracket", "span-bar", "bar-number", "tempo"}
)


def _system_frame_mobjects(score: DrawingScore, sys_idx: int) -> list:
    """Collect only structural frame layers (never undrawn notes) for ``sys_idx``."""
    seen: set[int] = set()
    out: list = []
    for ref in score.score_layers:
        if ref.system == sys_idx and ref.role in _FRAME_ROLES:
            mob = score._try_resolve_graphic(ref)
            if mob is not None and id(mob) not in seen:
                seen.add(id(mob))
                out.append(mob)
    return out


def _system_mobjects(score: DrawingScore, sys_idx: int) -> list:
    """Collect every rendered mobject belonging to ``sys_idx`` for clean system dimming."""
    seen: set[int] = set()
    out: list = []
    for ref in score.score_layers:
        if ref.system == sys_idx:
            mob = score._try_resolve_graphic(ref)
            if mob is not None and id(mob) not in seen:
                seen.add(id(mob))
                out.append(mob)
    for nid, ref in score.note_refs.items():
        if ref.system == sys_idx:
            mob = score.note(nid)
            if id(mob) not in seen:
                seen.add(id(mob))
                out.append(mob)
    return out


class ZarathustraParticellDemo(MovingCameraScene):
    """720p30 analytical MovingCameraScene pilot for Zarathustra mm. 1–21 (3-staff Particell)."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(
            SCORE, PROJECT / "_build" / "lilypond"
        )
        matched = matched_svg_notes(artifacts.svg, artifacts.events_json)
        events = tuple(ev for ev, _ in matched)
        rests = read_rest_events(artifacts.events_json)
        dynamics = read_dynamic_events(artifacts.events_json)

        # --- 1. Editorial title card ---
        title = Text(
            "R. Strauss — Also sprach Zarathustra, Op. 30",
            font_size=30,
            color=IVORY,
        ).move_to([0.0, 0.72, 0.0])
        subtitle = Text(
            "Amanecer (Einleitung · Sehr breit) · Particell analítico en 3 pentagramas · cc. 1–21",
            font_size=17,
            color=GOLD,
        ).move_to([0.0, 0.12, 0.0])
        rule = Line([-5.6, -0.22, 0.0], [5.6, -0.22, 0.0], color=RULE_COLOR, stroke_width=1.4)
        legend_1 = Text("■ Trompetas (Naturmotiv)", font_size=14, color=GOLD)
        legend_2 = Text("■ Masa armónica (Orq.)", font_size=14, color=AZURE)
        legend_3 = Text("■ Cimiento (Timp. / Órg.)", font_size=14, color=CARMINE)
        legend = VGroup(legend_1, legend_2, legend_3).arrange(buff=0.45).move_to([0.0, -0.68, 0.0])
        source_note = Text(
            "Edición histórica de referencia: Joseph Aibl (Múnich, 1896) · Manifiesto automático Musnim 0.1.0",
            font_size=12,
            color=MUTED,
        ).move_to([0.0, -1.25, 0.0])
        title_card = VGroup(title, subtitle, rule, legend, source_note)

        self.play(
            Write(title, run_time=0.95),
            FadeIn(subtitle, run_time=0.70),
            FadeIn(rule, run_time=0.55),
            FadeIn(legend, run_time=0.75),
            FadeIn(source_note, run_time=0.75),
        )
        self.wait(0.85)
        self.play(FadeOut(title_card, run_time=0.55))

        # --- 2. Engraved 5-system, 3-staff Particell ---
        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_width(12.0)
        score.move_to([0.0, 0.0, 0.0])
        score.set_color(IVORY)
        for mob in (*score.layers("staff"), *score.layers("hairpin"), *score.layers("tie")):
            mob.set_stroke(color=IVORY, width=0.78, opacity=1.0)

        sel = score.select(events)
        sys_frame_mobs = {s_idx: _system_frame_mobjects(score, s_idx) for s_idx in range(1, 6)}
        sys_mobs = {s_idx: _system_mobjects(score, s_idx) for s_idx in range(1, 6)}

        # --- 3. Per-system analytical overlays (only active system's overlays visible at a time) ---
        chapter_titles = {
            1: "Sistema 1 (cc. 1–4) · Pedal grave de Do (pp → cresc.)",
            2: "Sistema 2 (cc. 5–8) · Exposición 1: Naturmotiv (2:3:4) · Do M → Do m",
            3: "Sistema 3 (cc. 9–12) · Exposición 2: Naturmotiv (2:3:4) · Do m → Do M",
            4: "Sistema 4 (cc. 13–16) · Exposición 3 · Giro sorpresivo: La menor (c. 15)",
            5: "Sistema 5 (cc. 17–21) · Ascenso cadencial (molto cresc.) · Tutti Do M + Órgano",
        }
        staff_badge_specs = (
            ("trumpets", "Tromp.", GOLD),
            ("harmony", "Orq.", AZURE),
            ("foundation", "Timp./Órg.", CARMINE),
        )

        system_banners: dict[int, VGroup] = {}
        system_badges: dict[int, VGroup] = {}
        motif_brackets: dict[int, tuple[float, VGroup]] = {}

        for sys_idx, label_text in chapter_titles.items():
            x0, x1, _y0, y1 = _system_staff_bounds(score, sys_idx)

            # Left-margin colored staff badges
            badges = VGroup()
            for staff_name, badge_text, badge_color in staff_badge_specs:
                staves = score.layers("staff", staff=staff_name, system=sys_idx)
                if not staves:
                    continue
                cy = float(staves[0].get_center()[1])
                b_mob = Text(badge_text, font_size=12, color=badge_color)
                b_mob.move_to([x0 - 0.16 - 0.5 * b_mob.width, cy, 0.0])
                badges.add(b_mob)
            system_badges[sys_idx] = badges

            # MotifBracket on Systems 2, 3, 4
            banner_y = y1 + 0.58
            if sys_idx in (2, 3, 4):
                m_start, m_end = {2: (5, 6), 3: (9, 10), 4: (13, 14)}[sys_idx]
                motif_sel = sel.by_staff("trumpets").by_measures(m_start, m_end)
                raw_bracket = MotifBracket(
                    score,
                    motif_sel,
                    "Naturmotiv (1:2:3:4)",
                    side="above",
                    color=GOLD,
                    buff=0.14,
                    font_size=14,
                )
                pill_bracket = _with_backdrop(raw_bracket, buff=0.05, corner_radius=0.05)
                motif_brackets[sys_idx] = (float(motif_sel.onset_beats or 0.0), pill_bracket)
                banner_y = max(banner_y, float(pill_bracket.get_top()[1]) + 0.36)

            raw_banner = Text(label_text, font_size=15, color=GOLD)
            max_w = (x1 - x0) * 0.94
            if raw_banner.width > max_w and raw_banner.width > 0:
                raw_banner.scale_to_fit_width(max_w)
            raw_banner.move_to([(x0 + x1) * 0.5, banner_y, 0.0])
            system_banners[sys_idx] = _with_backdrop(raw_banner, buff=0.09, corner_radius=0.08)

        # HarmonicRow pills cleanly anchored below each system's bottom staff
        row_specs: dict[int, list[tuple[object, str]]] = {
            1: [
                (sel.by_staff("foundation").by_measures(1), "Pedal Do (1:1)"),
            ],
            2: [
                (sel.by_staff("harmony").by_measures(7), "Do M → Do m"),
                (sel.by_staff("foundation").by_voice("timpani").by_measures(8), "Timbales Do–Sol"),
            ],
            3: [
                (sel.by_staff("harmony").by_measures(11), "Do m → Do M"),
                (sel.by_staff("foundation").by_voice("timpani").by_measures(12), "Timbales Do–Sol"),
            ],
            4: [
                (sel.by_staff("harmony").by_measures(15), "Giro: La m (vi)"),
                (sel.by_staff("harmony").by_measures(16), "Ascenso: IV → I6"),
            ],
            5: [
                (sel.by_staff("harmony").by_measures(17), "ii7 → V"),
                (sel.by_staff("harmony").by_measures(18), "I6 → IV"),
                (sel.by_staff("harmony").by_measures(19), "I6/4 → V7"),
                (sel.by_staff("harmony").by_measures(20), "V7 (molto cresc.)"),
                (sel.by_staff("foundation").by_measures(21), "Tutti: Do M · Órg."),
            ],
        }

        harmonic_pills_by_sys: dict[int, list[VGroup]] = {i: [] for i in range(1, 6)}
        label_triggers: dict[float, list[tuple[int, VGroup]]] = {}
        for sys_idx, items in row_specs.items():
            _x0, _x1, y0, _y1 = _system_staff_bounds(score, sys_idx)
            # Clear below bass clef dynamics/pedals
            baseline = y0 - (0.72 if sys_idx == 5 else 0.58)
            hrow = HarmonicRow.from_chords(
                score,
                items,
                system=sys_idx,
                baseline_y=baseline,
                color=AZURE if sys_idx in (2, 3, 4) else GOLD,
                font_size=14,
                min_gap=0.22,
            )
            for (item_sel, _sym), lbl in zip(items, hrow.labels):
                pill = _with_backdrop(lbl, buff=0.06, corner_radius=0.06)
                harmonic_pills_by_sys[sys_idx].append(pill)
                beat = float(item_sel.onset_beats or 0.0)
                label_triggers.setdefault(beat, []).append((sys_idx, pill))

        for sys_idx, (beat, pill_bracket) in motif_brackets.items():
            label_triggers.setdefault(beat, []).append((sys_idx, pill_bracket))

        # Camera extras per system so active banner + badges + bracket + harmonic pills fit inside 16:9
        camera_extras: dict[int, list] = {}
        for sys_idx in range(1, 6):
            extras: list = [
                system_banners[sys_idx],
                system_badges[sys_idx],
                *harmonic_pills_by_sys[sys_idx],
            ]
            if sys_idx in motif_brackets:
                extras.append(motif_brackets[sys_idx][1])
            camera_extras[sys_idx] = extras

        # --- 4. Focus System 1, dim non-active systems, draw frame ---
        camera = ScoreCamera(
            self,
            min_width=4.0,
            max_width=48.0,
            default_padding=0.38,
            keep_in_bounds=False,
        )
        sys1_center, sys1_width = camera.compute_target(
            [*score.layers("staff", system=1), *camera_extras[1]],
            padding=0.42,
            extra_top=0.14,
            extra_bottom=0.14,
        )
        self.camera.frame.set(width=sys1_width).move_to(sys1_center)

        self.add(score)
        self.play(
            write_score_frame(score, run_time=1.35, draw_stroke_width=1.30),
            FadeIn(system_banners[1], run_time=0.65),
            FadeIn(system_badges[1], run_time=0.65),
        )
        # Subtly dim future systems' frames (2..5) so System 1 reads in razor-sharp isolation
        for s_idx in range(2, 6):
            for mob in sys_frame_mobs[s_idx]:
                mob.set_opacity(0.10)

        active_sys = [1]
        active_overlays: dict[int, list] = {1: [system_banners[1]]}
        revealed_beats: set[float] = set()
        sys_by_beat = {0.0: 1, 16.0: 2, 32.0: 3, 48.0: 4, 64.0: 5}

        def on_step(step, anims):
            b = float(step.beat)
            if b in sys_by_beat:
                new_sys = sys_by_beat[b]
                old_sys = active_sys[0]
                if new_sys != old_sys:
                    active_sys[0] = new_sys
                    # Fade out old system's close-up analytical overlays so they never overlap next system
                    for ov in active_overlays.get(old_sys, ()):
                        anims.append(FadeOut(ov))
                    # Dim completed old system & illuminate new system's empty frame (notes still draw live!)
                    for mob in sys_mobs[old_sys]:
                        anims.append(mob.animate.set_opacity(0.12))
                    for mob in sys_frame_mobs[new_sys]:
                        anims.append(mob.animate.set_opacity(1.0))
                    anims.append(FadeIn(system_banners[new_sys]))
                    anims.append(FadeIn(system_badges[new_sys]))
                    active_overlays.setdefault(new_sys, []).append(system_banners[new_sys])

            for trig_beat, items in label_triggers.items():
                if trig_beat not in revealed_beats and b >= trig_beat - 1e-4:
                    revealed_beats.add(trig_beat)
                    for s_idx, mob in items:
                        anims.append(FadeIn(mob))
                        active_overlays.setdefault(s_idx, []).append(mob)

        # --- 5. Full 21-bar playback with ScoreCamera following all 5 systems ---
        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            dynamics=dynamics,
            tempo_map=ZARATHUSTRA_TEMPO_MAP,
            timbre="piano_warm",
            sample_rate=44100,
            staff_colors={
                "trumpets": GOLD,
                "harmony": AZURE,
                "foundation": CARMINE,
            },
            default_color=GOLD,
            base_color=IVORY,
            playhead_color=GOLD,
            camera=camera,
        )
        player.play(
            mode="draw",
            show_playhead=True,
            play_audio=True,
            draw_stroke_width=1.30,
            beam_trigger="first",
            include_dynamics=True,
            follow_systems=True,
            camera_padding=0.42,
            camera_extra_top=0.14,
            camera_extra_bottom=0.14,
            camera_transition_seconds=0.55,
            camera_extra_by_system=camera_extras,
            on_step=on_step,
        )

        # --- 6. Wide establishing pullback restoring all 5 systems at 100% ivory clarity ---
        closing_header = Text(
            "R. Strauss — Also sprach Zarathustra, Op. 30 · Particell analítico (cc. 1–21)",
            font_size=26,
            color=IVORY,
        ).move_to([0.0, float(score.get_top()[1]) + 0.85, 0.0])
        closing_footer = Text(
            "Naturmotiv (2:3:4) · Intercambio modal Do M ↔ Do m · Giro a La m (c. 15) · Tutti Do M + Órgano (c. 21)",
            font_size=18,
            color=GOLD,
        ).move_to([0.0, float(score.get_bottom()[1]) - 0.78, 0.0])

        restore_anims = [
            FadeOut(ov) for ov in active_overlays.get(active_sys[0], ())
        ]
        for s_idx in range(1, 6):
            for mob in sys_mobs[s_idx]:
                restore_anims.append(mob.animate.set_opacity(1.0))

        all_closing = [score, *system_badges.values(), closing_header, closing_footer]
        self.play(
            camera.focus_mobjects_animation(all_closing, padding=0.65, run_time=1.35),
            *restore_anims,
            FadeIn(closing_header, run_time=0.90),
            FadeIn(closing_footer, run_time=0.90),
        )
        self.wait(1.00)
