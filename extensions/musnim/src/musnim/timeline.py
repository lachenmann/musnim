"""Pure-Python musical timeline, tied-span resolution, cursor track, and drift-free frame clock.

Zero Manim dependency so every timing calculation, cursor interpolation,
and frame-quantization budget is unit-tested across platforms in CI.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

from .engraving import LilyPondError
from .note_event_audio import (
    AudioSpan,
    ScheduledNote,
    make_note_schedule,
    resolve_tied_audio_spans,
)
from .semantic_notes import NoteEvent, RestEvent
from .tempo_map import TempoMap


@dataclass(frozen=True)
class TimelineStep:
    """One chronological point in a score timeline grouping simultaneous changes."""

    beat: Fraction
    time_seconds: float
    attacks: tuple[ScheduledNote, ...] = ()
    releases: tuple[ScheduledNote, ...] = ()
    rests: tuple[RestEvent, ...] = ()


@dataclass(frozen=True)
class CursorKeyframe:
    """Horizontal playhead position within one engraved system at a timestamp."""

    time_seconds: float
    system: int | None
    x: float


@dataclass(frozen=True)
class CursorTrack:
    """Piecewise-linear playhead path partitioned cleanly by system."""

    keyframes: tuple[CursorKeyframe, ...]
    system_x_bounds: Mapping[int, tuple[float, float]] = ()  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if not isinstance(self.system_x_bounds, dict):
            object.__setattr__(self, "system_x_bounds", dict(self.system_x_bounds))

    def position_at(self, time_seconds: float) -> tuple[int | None, float]:
        """Return ``(system, x)`` at ``time_seconds`` without gliding across system breaks."""
        if not self.keyframes:
            raise LilyPondError("CursorTrack vacío: no hay fotogramas clave")
        if time_seconds <= self.keyframes[0].time_seconds:
            kf = self.keyframes[0]
            return kf.system, kf.x
        for i in range(len(self.keyframes) - 1):
            a = self.keyframes[i]
            b = self.keyframes[i + 1]
            if a.time_seconds <= time_seconds < b.time_seconds:
                if a.system != b.system or b.time_seconds <= a.time_seconds:
                    return a.system, a.x
                alpha = (time_seconds - a.time_seconds) / (b.time_seconds - a.time_seconds)
                x = a.x + alpha * (b.x - a.x)
                if a.system is not None and a.system in self.system_x_bounds:
                    lo, hi = self.system_x_bounds[a.system]
                    x = min(max(x, lo), hi)
                return a.system, x
        last = self.keyframes[-1]
        return last.system, last.x


def frame_locked_step_budget(
    target_time: float,
    next_time: float,
    current_renderer_time: float,
    fps: float,
    *,
    max_anim_seconds: float = 0.28,
) -> tuple[float, float]:
    """Compute ``(wait_before, anim_duration)`` keeping cumulative drift <= 1 frame.

    ``wait_before`` is emitted only when the gap to ``target_time`` exceeds half
    a frame; ``anim_duration`` is clamped strictly within the remaining budget
    to ``next_time`` so successive steps never accumulate frame-rounding lag.
    """
    if fps <= 0 or not isfinite(fps):
        raise ValueError(f"FPS inválido: {fps!r}")
    frame_dt = 1.0 / float(fps)
    gap = target_time - current_renderer_time
    wait_frames = max(1, round(gap * fps)) if gap > frame_dt * 0.5 else 0
    wait_before = wait_frames / float(fps) if wait_frames > 0 else 0.0
    projected_start = current_renderer_time + wait_before
    remaining = max(frame_dt, next_time - projected_start)
    # Quantize to an integer number of frames that does not overshoot next_time.
    raw_anim = min(max_anim_seconds, remaining)
    frames = max(1, int(raw_anim * fps + 1e-6))
    anim_duration = frames / float(fps)
    return wait_before, anim_duration


def simulate_frame_locked_clock(
    step_times: Iterable[float],
    end_time: float,
    fps: float,
    *,
    max_anim_seconds: float = 0.28,
) -> tuple[float, float]:
    """Simulate a renderer clock over ``step_times`` and return ``(max_drift, final_time)``."""
    times = tuple(step_times)
    rendered = 0.0
    max_drift = 0.0
    for idx, t in enumerate(times):
        nxt = times[idx + 1] if idx + 1 < len(times) else end_time
        wait_before, anim_dur = frame_locked_step_budget(
            t, nxt, rendered, fps, max_anim_seconds=max_anim_seconds
        )
        if wait_before > 0.0:
            rendered += max(1, round(wait_before * fps)) / float(fps)
        max_drift = max(max_drift, abs(rendered - t))
        if nxt > t + 1e-6:
            rendered += max(1, round(anim_dur * fps)) / float(fps)
    if end_time > rendered + (0.5 / float(fps)):
        rendered += max(1, round((end_time - rendered) * fps)) / float(fps)
    max_drift = max(max_drift, abs(rendered - end_time))
    return max_drift, rendered


@dataclass(frozen=True)
class ScoreTimeline:
    """Exact beat-to-second timeline for a full score or measure slice."""

    bpm: float
    lead_in_seconds: float
    beat_offset: Fraction
    schedule: tuple[ScheduledNote, ...]
    audio_spans: tuple[AudioSpan, ...]
    steps: tuple[TimelineStep, ...]
    rests: tuple[RestEvent, ...] = ()
    tempo_map: TempoMap | None = None

    @property
    def seconds_per_beat(self) -> float:
        return 60.0 / self.bpm

    @property
    def start_seconds(self) -> float:
        if not self.schedule:
            return self.lead_in_seconds
        return min(n.start_seconds for n in self.schedule)

    @property
    def end_seconds(self) -> float:
        if not self.schedule:
            return self.lead_in_seconds
        return max(n.end_seconds for n in self.schedule)

    @property
    def duration_seconds(self) -> float:
        return self.end_seconds - self.lead_in_seconds

    @classmethod
    def from_events(
        cls,
        events: Iterable[NoteEvent],
        *,
        rests: Iterable[RestEvent] = (),
        bpm: float = 60.0,
        lead_in_seconds: float = 0.0,
        polyphonic: bool = True,
        tuning: str = "just",
        measure_range: tuple[int, int] | None = None,
        tempo_map: TempoMap | None = None,
    ) -> ScoreTimeline:
        if tempo_map is None:
            if not isfinite(bpm) or bpm <= 0:
                raise LilyPondError(f"Tempo BPM inválido: {bpm!r}")
        if not isfinite(lead_in_seconds) or lead_in_seconds < 0:
            raise LilyPondError(f"lead_in_seconds inválido: {lead_in_seconds!r}")

        event_list = tuple(events)
        rest_list = tuple(rests)
        if measure_range is not None:
            m_start, m_end = measure_range
            if m_start < 1 or m_end < m_start:
                raise LilyPondError(f"Rango de compases inválido: {measure_range}")
            event_list = tuple(
                e for e in event_list
                if e.measure is not None and m_start <= e.measure <= m_end
            )
            rest_list = tuple(
                r for r in rest_list
                if r.measure is not None and m_start <= r.measure <= m_end
            )
        if not event_list:
            raise LilyPondError("No hay notas en el rango seleccionado para la línea temporal")

        all_onsets = [e.onset_exact_beats for e in event_list]
        for r in rest_list:
            r_onset = r.onset * 4 if r.onset is not None else Fraction(r.onset_beats).limit_denominator(1024)
            all_onsets.append(r_onset)
        beat_offset = min(all_onsets) if measure_range is not None else Fraction(0)

        # Normalize onsets relative to beat_offset (for sub-range playback).
        shifted_events: list[NoteEvent] = []
        included_ids = {e.id for e in event_list}
        for e in event_list:
            rel_onset_beats = e.onset_exact_beats - beat_offset
            rel_onset_whole = rel_onset_beats / 4
            # Drop tie_from if the tied origin fell outside the selected measure slice.
            keep_tie = e.is_tied_continuation and e.tie_from in included_ids
            shifted_events.append(
                NoteEvent(
                    id=e.id,
                    pitch=e.pitch,
                    onset_beats=float(rel_onset_beats),
                    duration_beats=float(e.duration_exact_beats),
                    staff=e.staff,
                    voice=e.voice,
                    chord_id=e.chord_id,
                    measure=e.measure,
                    onset=rel_onset_whole,
                    duration=e.duration_exact_beats / 4,
                    tie_from=e.tie_from if keep_tie else None,
                    is_tied_continuation=keep_tie,
                )
            )

        effective_map = tempo_map if tempo_map is not None else TempoMap.constant(bpm)
        local_map = (
            effective_map.shifted(beat_offset)
            if beat_offset != 0
            else effective_map
        )
        eff_bpm = float(effective_map.bpm_at(beat_offset)) if tempo_map is not None else float(bpm)
        spb = 60.0 / eff_bpm

        schedule = make_note_schedule(
            tuple(shifted_events),
            lead_in_seconds=lead_in_seconds,
            seconds_per_beat=spb,
            polyphonic=polyphonic,
            tuning=tuning,
            tempo_map=local_map if tempo_map is not None else None,
        )
        audio_spans = resolve_tied_audio_spans(schedule)

        # Group simultaneous events by (rounded_time_us, beat) so caesura releases and attacks stay distinct.
        bucket_attacks: dict[tuple[int, Fraction], list[ScheduledNote]] = defaultdict(list)
        bucket_releases: dict[tuple[int, Fraction], list[ScheduledNote]] = defaultdict(list)
        bucket_rests: dict[tuple[int, Fraction], list[RestEvent]] = defaultdict(list)
        bucket_time: dict[tuple[int, Fraction], float] = {}

        def _t_key(t_sec: float, orig_beat: Fraction) -> tuple[int, Fraction]:
            key = (int(round(t_sec * 1_000_000)), orig_beat)
            bucket_time.setdefault(key, t_sec)
            return key

        for item in schedule:
            start_b = item.event.onset_exact_beats + beat_offset
            end_b = start_b + item.event.duration_exact_beats
            bucket_attacks[_t_key(item.start_seconds, start_b)].append(item)
            bucket_releases[_t_key(item.end_seconds, end_b)].append(item)

        for rest in rest_list:
            raw_b = rest.onset * 4 if rest.onset is not None else Fraction(rest.onset_beats).limit_denominator(1024)
            rel_b = raw_b - beat_offset
            if rel_b >= 0:
                t_rest = (
                    lead_in_seconds + local_map.beat_to_seconds(rel_b, side="right")
                    if tempo_map is not None
                    else lead_in_seconds + float(rel_b) * spb
                )
                bucket_rests[_t_key(t_rest, raw_b)].append(rest)

        all_keys = sorted(
            set(bucket_attacks) | set(bucket_releases) | set(bucket_rests),
            key=lambda k: (k[0], k[1]),
        )
        steps = tuple(
            TimelineStep(
                beat=orig_beat,
                time_seconds=bucket_time[key],
                attacks=tuple(bucket_attacks.get(key, ())),
                releases=tuple(bucket_releases.get(key, ())),
                rests=tuple(bucket_rests.get(key, ())),
            )
            for key in all_keys
            for (_, orig_beat) in (key,)
        )
        return cls(
            bpm=eff_bpm,
            lead_in_seconds=float(lead_in_seconds),
            beat_offset=beat_offset,
            schedule=schedule,
            audio_spans=audio_spans,
            steps=steps,
            rests=rest_list,
            tempo_map=effective_map,
        )

    def active_notes_at(self, time_seconds: float) -> tuple[ScheduledNote, ...]:
        """Return all notes whose [start_seconds, end_seconds) interval contains time_seconds."""
        return tuple(
            item
            for item in self.schedule
            if item.start_seconds - 1e-7 <= time_seconds < item.end_seconds - 1e-7
        )

    def active_spans_at(self, time_seconds: float) -> tuple[AudioSpan, ...]:
        """Return all continuous (tie-merged) acoustic spans sounding at time_seconds."""
        return tuple(
            span
            for span in self.audio_spans
            if span.start_seconds - 1e-7 <= time_seconds < span.end_seconds - 1e-7
        )

    def build_cursor_track(
        self,
        x_by_note_id: Mapping[str, float],
        system_by_note_id: Mapping[str, int | None],
        *,
        system_x_bounds: Mapping[int, tuple[float, float]] | None = None,
    ) -> CursorTrack:
        """Build a CursorTrack mapping each attack timestamp to its system and average X."""
        keyframes: list[CursorKeyframe] = []
        for step in self.steps:
            if not step.attacks:
                continue
            xs = [x_by_note_id[n.event.id] for n in step.attacks if n.event.id in x_by_note_id]
            if not xs:
                continue
            systems = [
                system_by_note_id.get(n.event.id)
                for n in step.attacks
                if n.event.id in system_by_note_id
            ]
            sys_idx = next((s for s in systems if s is not None), None)
            mean_x = sum(xs) / len(xs)
            keyframes.append(CursorKeyframe(step.time_seconds, sys_idx, mean_x))

        # Add terminal keyframe at end_seconds on the last system's right edge (or last X).
        if keyframes:
            last = keyframes[-1]
            end_x = last.x
            if (
                system_x_bounds
                and last.system is not None
                and last.system in system_x_bounds
            ):
                _, right_edge = system_x_bounds[last.system]
                end_x = max(last.x, min(right_edge, last.x + 0.55))
            if self.end_seconds > last.time_seconds + 1e-6:
                keyframes.append(CursorKeyframe(self.end_seconds, last.system, end_x))

        return CursorTrack(
            keyframes=tuple(keyframes),
            system_x_bounds=system_x_bounds or {},
        )
