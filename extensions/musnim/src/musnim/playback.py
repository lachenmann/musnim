"""Reusable Manim score playback engine synchronized with exact musical timelines.

ScorePlayer removes repetitive boilerplate from musical animation scenes by
unifying:
- drift-free frame-locked playback against ``scene.renderer.time`` (<= 1 frame),
- full-score or measure-range playback (``play`` / ``play_measures``),
- configurable note highlighting by voice, staff, or ScoreSelection,
- an optional system-scoped vertical playhead cursor that never leaves its staff,
- automatic polyphonic audio synthesis with tie sustain and dynamic contrast.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
import tempfile

from manim import (
    Create,
    DrawBorderThenFill,
    FadeIn,
    FadeOut,
    GOLD_C,
    LaggedStart,
    Line,
    Scene,
    WHITE,
)

from .engraving import LilyPondError
from .note_event_audio import (
    DYNAMIC_GAIN_MULTIPLIERS,
    _gain_multiplier_for_span,
    synthesize_scheduled_notes,
)
from .pitch_space import ActivePitchState, active_pitch_state_from_step
from .score_drawing_mobject import DrawingScore
from .selection import ScoreSelection
from .semantic_notes import DynamicEvent, NoteEvent, RestEvent
from .tempo_map import TempoMap
from .timeline import ScoreTimeline, TimelineStep, frame_locked_step_budget
from .writing import (
    build_plan_for_score,
    calligraphic_draw,
    ensure_score_styles,
    hide_mobjects,
    restore_mobject_style,
)


def bind_views(
    *views,
    timeline: ScoreTimeline | None = None,
) -> Callable[[TimelineStep, list], None]:
    """Build an ``on_step`` callback synchronizing any number of parallel views.

    Each view must implement ``update_from_state(state: ActivePitchState)``.
    When ``timeline`` is omitted, active notes are tracked incrementally across
    steps (respecting ``Tie`` continuations).
    """
    view_tuple = tuple(views)
    active_by_id: dict[str, object] = {}

    def _on_step(step: TimelineStep, anims: list) -> None:
        del anims
        if timeline is not None:
            state = active_pitch_state_from_step(step, timeline=timeline)
        else:
            state = active_pitch_state_from_step(step, previously_active=active_by_id)
            active_ids = {n.note_id for n in state.notes}
            for nid in list(active_by_id):
                if nid not in active_ids:
                    active_by_id.pop(nid, None)
            for atk in step.attacks:
                active_by_id[atk.event.id] = atk
        for view in view_tuple:
            view.update_from_state(state)

    return _on_step


class ScorePlayer:
    """Synchronized audiovisual player bound to a Scene, DrawingScore, and events."""

    def __init__(
        self,
        scene: Scene,
        score: DrawingScore,
        events: Iterable[NoteEvent],
        *,
        rests: Iterable[RestEvent] = (),
        dynamics: Iterable[DynamicEvent] = (),
        bpm: float = 60.0,
        tempo_map: TempoMap | None = None,
        tuning: str = "just",
        polyphonic: bool = True,
        timbre: str = "pure",
        sample_rate: int = 22050,
        voice_colors: Mapping[str, object] | None = None,
        staff_colors: Mapping[str, object] | None = None,
        selection_colors: Iterable[tuple[ScoreSelection, object]] = (),
        default_color=GOLD_C,
        base_color=WHITE,
        playhead_color=GOLD_C,
        views: Iterable[object] = (),
        camera: object | None = None,
    ):
        self.scene = scene
        self.score = score
        self.events = tuple(events)
        self.rests = tuple(rests)
        self.dynamics = tuple(dynamics)
        self.bpm = float(bpm)
        self.tempo_map = tempo_map
        self.tuning = tuning
        self.polyphonic = polyphonic
        self.timbre = timbre
        self.sample_rate = int(sample_rate)
        self.voice_colors = dict(voice_colors or {})
        self.staff_colors = dict(staff_colors or {})
        self.default_color = default_color
        self.base_color = base_color
        self.playhead_color = playhead_color
        self.views = tuple(views)
        self.camera = camera

        self._selection_color_by_id: dict[str, object] = {}
        for sel, color in selection_colors:
            for nid in sel.ids:
                self._selection_color_by_id[nid] = color

        self._drawn_ids: set[int] = set()

    def highlight_color_for(self, event: NoteEvent):
        """Resolve highlight color priority: selection > voice > staff > default."""
        if event.id in self._selection_color_by_id:
            return self._selection_color_by_id[event.id]
        if event.voice and event.voice in self.voice_colors:
            return self.voice_colors[event.voice]
        if event.staff and event.staff in self.staff_colors:
            return self.staff_colors[event.staff]
        return self.default_color

    def _system_vertical_bounds(self) -> dict[int, tuple[float, float]]:
        bounds: dict[int, tuple[float, float]] = {}
        for sys_idx in self.score.systems():
            staves = self.score.layers("staff", system=sys_idx)
            if not staves:
                continue
            y_min = min(float(m.get_bottom()[1]) for m in staves)
            y_max = max(float(m.get_top()[1]) for m in staves)
            pad = 0.22
            bounds[sys_idx] = (y_min - pad, y_max + pad)
        if not bounds:
            staves = self.score.layers("staff")
            if staves:
                y_min = min(float(m.get_bottom()[1]) for m in staves)
                y_max = max(float(m.get_top()[1]) for m in staves)
                bounds[1] = (y_min - 0.22, y_max + 0.22)
        return bounds

    def _system_horizontal_bounds(self) -> dict[int, tuple[float, float]]:
        bounds: dict[int, tuple[float, float]] = {}
        for sys_idx in self.score.systems():
            staves = self.score.layers("staff", system=sys_idx)
            if not staves:
                continue
            x_min = min(float(m.get_left()[0]) for m in staves)
            x_max = max(float(m.get_right()[0]) for m in staves)
            bounds[sys_idx] = (x_min, x_max)
        return bounds

    def _make_playhead(self, x: float, y_min: float, y_max: float) -> Line:
        return Line(
            [x, y_min, 0.0],
            [x, y_max, 0.0],
            color=self.playhead_color,
            stroke_width=2.6,
            stroke_opacity=0.75,
        )

    def build_timeline(
        self,
        *,
        start_measure: int | None = None,
        end_measure: int | None = None,
        bpm: float | None = None,
        tempo_map: TempoMap | None = None,
        lead_in_seconds: float | None = None,
    ) -> ScoreTimeline:
        measure_range = (
            (start_measure, end_measure if end_measure is not None else start_measure)
            if start_measure is not None
            else None
        )
        lead = (
            float(self.scene.renderer.time)
            if lead_in_seconds is None
            else float(lead_in_seconds)
        )
        eff_map = tempo_map if tempo_map is not None else self.tempo_map
        return ScoreTimeline.from_events(
            self.events,
            rests=self.rests,
            bpm=self.bpm if bpm is None else float(bpm),
            lead_in_seconds=lead,
            polyphonic=self.polyphonic,
            tuning=self.tuning,
            measure_range=measure_range,
            tempo_map=eff_map,
        )

    def _prepare_audio(
        self,
        timeline: ScoreTimeline,
        *,
        start_measure: int | None,
        end_measure: int | None,
        audio_path: str | Path | None,
        include_dynamics: bool,
        tempo_map: TempoMap | None = None,
        timbre: str | None = None,
        sample_rate: int | None = None,
    ) -> Path:
        eff_timbre = self.timbre if timbre is None else timbre
        eff_sr = self.sample_rate if sample_rate is None else int(sample_rate)
        if audio_path is None:
            tmp_dir = Path(tempfile.gettempdir()) / "musnim_player_audio"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            target = tmp_dir / f"playback_{abs(hash((len(timeline.schedule), timeline.bpm, timeline.beat_offset, start_measure, end_measure, eff_timbre, eff_sr)))}.wav"
        else:
            target = Path(audio_path)

        measure_range = (
            (start_measure, end_measure if end_measure is not None else start_measure)
            if start_measure is not None
            else None
        )
        eff_map = tempo_map if tempo_map is not None else self.tempo_map
        audio_timeline = ScoreTimeline.from_events(
            self.events,
            bpm=timeline.bpm,
            lead_in_seconds=0.0,
            polyphonic=self.polyphonic,
            tuning=self.tuning,
            measure_range=measure_range,
            tempo_map=eff_map,
        )
        shifted_dyns: tuple[DynamicEvent, ...] | None = None
        gain_scale = 1.0
        if include_dynamics and self.dynamics:
            global_max = max(
                DYNAMIC_GAIN_MULTIPLIERS.get(d.text.lower(), 1.0)
                for d in self.dynamics
            )
            slice_events_by_id = {e.id: e for e in self.events}
            slice_max = max(
                _gain_multiplier_for_span(
                    slice_events_by_id.get(item.event.id, item.event),
                    self.dynamics,
                )
                for item in audio_timeline.schedule
            )
            if global_max > 0:
                gain_scale = min(1.0, slice_max / global_max)
            max_rel_beat = max(
                float(item.event.onset_exact_beats + item.event.duration_exact_beats)
                for item in audio_timeline.schedule
            )
            shifted_dyns = tuple(
                DynamicEvent(
                    text=d.text,
                    onset_beats=max(0.0, (float(d.onset * 4) if d.onset is not None else d.onset_beats) - float(timeline.beat_offset)),
                    onset=None,
                    measure=d.measure,
                    staff=d.staff,
                    voice=d.voice,
                    owners=d.owners,
                )
                for d in self.dynamics
                if (float(d.onset * 4) if d.onset is not None else d.onset_beats) <= float(timeline.beat_offset) + max_rel_beat + 1e-6
            )
        return synthesize_scheduled_notes(
            target,
            audio_timeline.schedule,
            sample_rate=eff_sr,
            include_low_c_intro=False,
            dynamics=shifted_dyns,
            gain_scale=gain_scale,
            timbre=eff_timbre,
        )

    def play(
        self,
        *,
        start_measure: int | None = None,
        end_measure: int | None = None,
        bpm: float | None = None,
        tempo_map: TempoMap | None = None,
        timbre: str | None = None,
        sample_rate: int | None = None,
        show_playhead: bool = True,
        play_audio: bool = True,
        audio_path: str | Path | None = None,
        external_audio_path: str | Path | None = None,
        external_audio_offset: float = 0.0,
        draw_progressively: bool = False,
        mode: str = "highlight",
        draw_stroke_width: float = 1.55,
        beam_trigger: str = "first",
        include_dynamics: bool = True,
        max_anim_seconds: float = 0.24,
        on_step: Callable[[TimelineStep, list], None] | None = None,
        views: Iterable[object] | None = None,
        clear_views_on_end: bool = True,
        camera: object | None = None,
        follow_systems: bool = False,
        camera_padding: float | None = None,
        camera_extra_top: float = 0.0,
        camera_extra_bottom: float = 0.0,
        camera_extra_by_system: Mapping[int, Iterable[object]] | None = None,
        camera_transition_seconds: float = 0.65,
    ) -> ScoreTimeline:
        """Play the score (or a measure slice) with frame-locked sync, highlights, and cursor.

        Parameters
        ----------
        mode:
            ``'highlight'`` (default, full backward compatibility) highlights an already-visible
            score; ``'draw'`` performs live calligraphic Manim drawing (outline -> fill and
            directional strokes) synchronized frame-locked with audio and parallel views.
        tempo_map:
            Optional ``TempoMap`` (ritardando, accelerando, fermata, caesura, or external anchors).
        timbre:
            Optional synthesis timbre profile (``'pure'``, ``'piano_warm'``, ``'harpsichord'``).
        external_audio_path:
            Optional path to an external audio file synchronized via ``external_audio_offset``
            instead of synthesizing audio.
        follow_systems:
            When ``True`` (with ``camera`` supplied here or on ``ScorePlayer``), smoothly pans
            ``ScoreCamera`` whenever playback crosses to a new engraved system.
        """
        mode_norm = mode.lower().strip()
        if mode_norm not in {"highlight", "draw"}:
            raise LilyPondError(
                f"Modo de ScorePlayer inválido: {mode!r} (usa 'highlight' o 'draw')"
            )
        is_calligraphic = mode_norm == "draw"

        fps = float(self.scene.camera.frame_rate)
        start_clock = float(self.scene.renderer.time)
        bound_views = tuple(self.views if views is None else views)
        eff_camera = self.camera if camera is None else camera
        measure_range = (
            (start_measure, end_measure if end_measure is not None else start_measure)
            if start_measure is not None
            else None
        )
        timeline = self.build_timeline(
            start_measure=start_measure,
            end_measure=end_measure,
            bpm=bpm,
            tempo_map=tempo_map,
            lead_in_seconds=start_clock,
        )

        # Prepare calligraphic writing plan and hide upcoming musical layers (leaving frame visible).
        writing_plan = None
        mob_by_key: dict[str, object] = {}
        writing_step_by_beat: dict = {}
        style_cache = None
        drawn_plan_keys: set[str] = set()
        if is_calligraphic:
            style_cache = ensure_score_styles(self.score)
            writing_plan, mob_by_key = build_plan_for_score(
                self.score,
                self.events,
                rests=self.rests,
                order="chronological",
                beam_trigger=beam_trigger,
                measure_range=measure_range,
            )
            hide_mobjects(
                (
                    mob_by_key[layer.key]
                    for layer in writing_plan.musical_layers
                    if layer.key in mob_by_key
                ),
                style_cache,
            )
            writing_step_by_beat = {
                wstep.beat: wstep
                for wstep in writing_plan.steps
                if wstep.beat is not None
            }

        if external_audio_path is not None:
            ext_path = Path(external_audio_path)
            if not ext_path.is_file():
                raise LilyPondError(f"Audio externo no encontrado: {ext_path}")
            self.scene.add_sound(str(ext_path), time_offset=float(external_audio_offset))
        elif play_audio:
            wav = self._prepare_audio(
                timeline,
                start_measure=start_measure,
                end_measure=end_measure,
                audio_path=audio_path,
                include_dynamics=include_dynamics,
                tempo_map=tempo_map,
                timbre=timbre,
                sample_rate=sample_rate,
            )
            self.scene.add_sound(str(wav))

        y_bounds = self._system_vertical_bounds()
        x_bounds = self._system_horizontal_bounds()
        x_by_id = {
            item.event.id: float(self.score.note(item.event.id).get_center()[0])
            for item in timeline.schedule
        }
        sys_by_id = {
            item.event.id: self.score.note_refs[item.event.id].system
            for item in timeline.schedule
            if item.event.id in self.score.note_refs
        }
        cursor_track = timeline.build_cursor_track(
            x_by_id, sys_by_id, system_x_bounds=x_bounds
        )

        playhead: Line | None = None
        active_sys: int | None = None
        if show_playhead and cursor_track.keyframes:
            kf0 = cursor_track.keyframes[0]
            active_sys = kf0.system if kf0.system in y_bounds else next(iter(y_bounds), 1)
            y0, y1 = y_bounds[active_sys]
            playhead = self._make_playhead(kf0.x, y0, y1)
            self.scene.add(playhead)

        assoc, ledger_mobs = (
            self.score.ledger_association() if draw_progressively else (None, {})
        )

        # Track note chains that stay lit across tied continuations until the chain ends.
        tied_members_by_root: dict[str, list[str]] = {}
        root_by_id: dict[str, str] = {}
        active_ties_out: set[str] = set()
        for item in timeline.schedule:
            nid = item.event.id
            if item.event.is_tied_continuation and item.event.tie_from:
                root = root_by_id.get(item.event.tie_from, item.event.tie_from)
                root_by_id[nid] = root
                tied_members_by_root.setdefault(root, [root]).append(nid)
                active_ties_out.add(item.event.tie_from)
            else:
                root_by_id[nid] = nid
                tied_members_by_root.setdefault(nid, [nid])

        camera_active_sys: int | None = active_sys if follow_systems else None
        prev_view_midis: frozenset[int] = frozenset()
        prev_retrigger_counts: dict[int, int] = {}
        for idx, step in enumerate(timeline.steps):
            next_time = (
                timeline.steps[idx + 1].time_seconds
                if idx + 1 < len(timeline.steps)
                else timeline.end_seconds
            )
            step_sys: int | None = None
            if step.attacks:
                step_sys = next(
                    (
                        sys_by_id.get(n.event.id)
                        for n in step.attacks
                        if sys_by_id.get(n.event.id) is not None
                    ),
                    None,
                )
            camera_switches = (
                follow_systems
                and eff_camera is not None
                and step_sys is not None
                and step_sys != camera_active_sys
            )
            step_max_anim = (
                max(max_anim_seconds, float(camera_transition_seconds))
                if camera_switches
                else max_anim_seconds
            )
            wait_before, anim_dur = frame_locked_step_budget(
                step.time_seconds,
                next_time,
                float(self.scene.renderer.time),
                fps,
                max_anim_seconds=step_max_anim,
            )
            if wait_before > 0.0:
                self.scene.wait(wait_before)

            anims: list = []

            if camera_switches and step_sys is not None:
                camera_active_sys = step_sys
                extras = (
                    tuple(camera_extra_by_system.get(step_sys, ()))
                    if camera_extra_by_system
                    else ()
                )
                anims.append(
                    eff_camera.focus_system_animation(
                        self.score,
                        step_sys,
                        include_mobjects=extras,
                        padding=camera_padding,
                        extra_top=camera_extra_top,
                        extra_bottom=camera_extra_bottom,
                        run_time=anim_dur,
                    )
                )

            for rel in step.releases:
                if rel.event.id in active_ties_out:
                    continue
                root = root_by_id.get(rel.event.id, rel.event.id)
                for member_id in tied_members_by_root.get(root, [rel.event.id]):
                    anims.append(
                        self.score.note(member_id).animate.set_color(self.base_color)
                    )

            if is_calligraphic:
                attack_by_id = {item.event.id: item.event for item in step.attacks}
                wstep = writing_step_by_beat.get(step.beat)
                step_draw_anims: list = []
                drawn_note_ids_this_step: set[str] = set()
                if wstep is not None:
                    for pl in wstep.layers:
                        if pl.key in drawn_plan_keys:
                            continue
                        mob = mob_by_key.get(pl.key)
                        if mob is None:
                            continue
                        drawn_plan_keys.add(pl.key)
                        if pl.kind == "notehead" and pl.musical_id in attack_by_id:
                            color = self.highlight_color_for(attack_by_id[pl.musical_id])
                            drawn_note_ids_this_step.add(pl.musical_id)
                            step_draw_anims.append(
                                calligraphic_draw(
                                    mob,
                                    role="notehead",
                                    target_color=color,
                                    draw_stroke_width=draw_stroke_width,
                                    style_cache=style_cache,
                                    run_time=anim_dur,
                                )
                            )
                        else:
                            step_draw_anims.append(
                                calligraphic_draw(
                                    mob,
                                    role=pl.role,
                                    draw_stroke_width=draw_stroke_width,
                                    style_cache=style_cache,
                                    run_time=anim_dur,
                                )
                            )
                if step_draw_anims:
                    if len(step_draw_anims) > 1 and anim_dur >= 0.14:
                        anims.append(
                            LaggedStart(
                                *step_draw_anims, lag_ratio=0.05, run_time=anim_dur
                            )
                        )
                    else:
                        anims.extend(step_draw_anims)
                # Fallback highlight for any attack notehead already visible prior to this step
                for item in step.attacks:
                    if item.event.id not in drawn_note_ids_this_step:
                        head = self.score.note(item.event.id)
                        color = self.highlight_color_for(item.event)
                        anims.append(head.animate.set_color(color))

            elif draw_progressively:
                for rest in step.rests:
                    mob = self.score.rest_by_id(rest.id)
                    if id(mob) not in self._drawn_ids:
                        self._drawn_ids.add(id(mob))
                        anims.append(DrawBorderThenFill(mob))

            if not is_calligraphic and step.attacks:
                note_ids = [item.event.id for item in step.attacks]
                if draw_progressively and assoc is not None:
                    for seg in assoc.ledgers_for_notes(note_ids):
                        mob = ledger_mobs[(seg.spanner_id, seg.index)]
                        if id(mob) not in self._drawn_ids:
                            self._drawn_ids.add(id(mob))
                            anims.append(Create(mob))
                    for acc in self.score.accidentals_for_notes(note_ids):
                        if id(acc) not in self._drawn_ids:
                            self._drawn_ids.add(id(acc))
                            anims.append(DrawBorderThenFill(acc))
                    for stem in self.score.stems_for_notes(note_ids):
                        if id(stem) not in self._drawn_ids:
                            self._drawn_ids.add(id(stem))
                            anims.append(Create(stem))
                    for beam in self.score.beams_for_notes(note_ids):
                        if id(beam) not in self._drawn_ids:
                            self._drawn_ids.add(id(beam))
                            anims.append(Create(beam))
                    for flag in self.score.flags_for_notes(note_ids):
                        if id(flag) not in self._drawn_ids:
                            self._drawn_ids.add(id(flag))
                            anims.append(DrawBorderThenFill(flag))
                    for dot in self.score.dots_for_notes(note_ids):
                        if id(dot) not in self._drawn_ids:
                            self._drawn_ids.add(id(dot))
                            anims.append(DrawBorderThenFill(dot))
                    for tie in self.score.ties_for_notes(note_ids):
                        if id(tie) not in self._drawn_ids:
                            self._drawn_ids.add(id(tie))
                            anims.append(Create(tie))
                    for dyn in self.score.dynamics_for_notes(note_ids):
                        if id(dyn) not in self._drawn_ids:
                            self._drawn_ids.add(id(dyn))
                            anims.append(DrawBorderThenFill(dyn))
                    for hp in self.score.hairpins_for_notes(note_ids):
                        if id(hp) not in self._drawn_ids:
                            self._drawn_ids.add(id(hp))
                            anims.append(Create(hp))
                    for ts in self.score.text_scripts_for_notes(note_ids):
                        if id(ts) not in self._drawn_ids:
                            self._drawn_ids.add(id(ts))
                            anims.append(DrawBorderThenFill(ts))

                for item in step.attacks:
                    head = self.score.note(item.event.id)
                    color = self.highlight_color_for(item.event)
                    if draw_progressively:
                        head.set_color(color)
                        anims.append(DrawBorderThenFill(head))
                    else:
                        anims.append(head.animate.set_color(color))

            if playhead is not None and cursor_track.keyframes:
                target_sys, target_x = cursor_track.position_at(step.time_seconds)
                eff_sys = (
                    target_sys
                    if target_sys in y_bounds
                    else (active_sys if active_sys in y_bounds else next(iter(y_bounds), 1))
                )
                y0, y1 = y_bounds[eff_sys]
                if eff_sys != active_sys:
                    # System break: reposition cleanly on the new system without diagonal sweep.
                    playhead.put_start_and_end_on([target_x, y0, 0.0], [target_x, y1, 0.0])
                    active_sys = eff_sys
                else:
                    target_line = self._make_playhead(target_x, y0, y1)
                    anims.append(playhead.animate.become(target_line))

            if bound_views:
                pitch_state = active_pitch_state_from_step(
                    step,
                    timeline=timeline,
                    previous_midis=prev_view_midis,
                    previous_retrigger_counts=prev_retrigger_counts,
                )
                prev_view_midis = pitch_state.active_midis
                prev_retrigger_counts = dict(pitch_state.retrigger_counts)
                for view in bound_views:
                    view.update_from_state(pitch_state)

            if on_step is not None:
                on_step(step, anims)

            if anims:
                self.scene.play(*anims, run_time=anim_dur)

        # Wait to exact end_seconds and clean up playhead, views, and final drawn styles.
        tail_gap = timeline.end_seconds - float(self.scene.renderer.time)
        if tail_gap > (0.5 / fps):
            self.scene.wait(tail_gap)
        if is_calligraphic and writing_plan is not None and style_cache is not None:
            for pl in writing_plan.musical_layers:
                mob = mob_by_key.get(pl.key)
                if mob is not None:
                    restore_mobject_style(
                        mob,
                        style_cache,
                        color_override=self.base_color if pl.kind == "notehead" else None,
                    )
        if bound_views and clear_views_on_end:
            empty_state = ActivePitchState.empty(time_seconds=timeline.end_seconds)
            for view in bound_views:
                if hasattr(view, "clear"):
                    view.clear()
                else:
                    view.update_from_state(empty_state)
        if playhead is not None:
            self.scene.play(FadeOut(playhead), run_time=max(1.0 / fps, 0.20))

        return timeline

    def play_measures(
        self,
        start_measure: int,
        end_measure: int | None = None,
        **kwargs,
    ) -> ScoreTimeline:
        """Convenience wrapper to play an inclusive measure range."""
        return self.play(
            start_measure=start_measure,
            end_measure=start_measure if end_measure is None else end_measure,
            **kwargs,
        )
