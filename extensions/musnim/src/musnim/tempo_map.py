"""Pure-Python expressive musical tempo map supporting curves, rubato, fermatas, and anchors.

Zero Manim dependency so all time conversions, analytical ritardando/accelerando
integrals, fermata holds, caesura breaths, and external-anchor mappings are
unit-tested deterministically across Linux, macOS, and Windows in CI.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import exp, isfinite, log

from .engraving import LilyPondError

BeatLike = int | float | Fraction


def _as_beat(value: BeatLike) -> float:
    b = float(value)
    if not isfinite(b):
        raise LilyPondError(f"Pulso inválido en TempoMap: {value!r}")
    return b


def _validate_bpm(bpm: float) -> float:
    val = float(bpm)
    if not isfinite(val) or val <= 0.0:
        raise LilyPondError(f"Tempo BPM inválido: {bpm!r}")
    return val


@dataclass(frozen=True)
class TempoRamp:
    """Smooth linear BPM ramp (ritardando or accelerando) across ``[start_beat, end_beat]``."""

    start_beat: float
    end_beat: float
    target_bpm: float
    start_bpm: float | None = None

    def __post_init__(self) -> None:
        sb = _as_beat(self.start_beat)
        eb = _as_beat(self.end_beat)
        if eb <= sb:
            raise LilyPondError(
                f"Rampa de tempo inválida: end_beat ({eb}) debe ser > start_beat ({sb})"
            )
        _validate_bpm(self.target_bpm)
        if self.start_bpm is not None:
            _validate_bpm(self.start_bpm)
        object.__setattr__(self, "start_beat", sb)
        object.__setattr__(self, "end_beat", eb)
        object.__setattr__(self, "target_bpm", float(self.target_bpm))
        if self.start_bpm is not None:
            object.__setattr__(self, "start_bpm", float(self.start_bpm))


@dataclass(frozen=True)
class TempoChange:
    """Instantaneous tempo marking (e.g. a tempo, Piu mosso) starting at ``beat``."""

    beat: float
    bpm: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "beat", _as_beat(self.beat))
        object.__setattr__(self, "bpm", _validate_bpm(self.bpm))


@dataclass(frozen=True)
class TempoPause:
    """Expressive pause: ``kind='fermata'`` extends the note at ``beat``; ``kind='caesura'`` inserts a breath before ``beat``."""

    beat: float
    seconds: float
    kind: str = "fermata"  # "fermata" | "caesura"

    def __post_init__(self) -> None:
        b = _as_beat(self.beat)
        sec = float(self.seconds)
        if not isfinite(sec) or sec < 0.0:
            raise LilyPondError(f"Duración de pausa/calderón inválida: {self.seconds!r}")
        if self.kind not in {"fermata", "caesura"}:
            raise LilyPondError(f"Tipo de pausa inválido: {self.kind!r}")
        object.__setattr__(self, "beat", b)
        object.__setattr__(self, "seconds", sec)


@dataclass(frozen=True)
class _TempoSegment:
    """Piecewise continuous BPM segment on ``[start_beat, end_beat]``."""

    start_beat: float
    end_beat: float  # may be math.inf for the final open-ended segment
    start_bpm: float
    end_bpm: float
    start_time: float  # cumulative continuous time (before pauses) at start_beat

    def duration_to(self, beat: float) -> float:
        db = beat - self.start_beat
        if db <= 0.0:
            return 0.0
        if abs(self.end_bpm - self.start_bpm) < 1e-9 or not isfinite(self.end_beat):
            return db * (60.0 / self.start_bpm)
        span = self.end_beat - self.start_beat
        bpm_b = self.start_bpm + (self.end_bpm - self.start_bpm) * (db / span)
        return (60.0 * span / (self.end_bpm - self.start_bpm)) * log(bpm_b / self.start_bpm)

    def end_time(self) -> float:
        if not isfinite(self.end_beat):
            return float("inf")
        return self.start_time + self.duration_to(self.end_beat)

    def beat_at_offset(self, dt: float) -> float:
        if dt <= 0.0:
            return self.start_beat
        if abs(self.end_bpm - self.start_bpm) < 1e-9 or not isfinite(self.end_beat):
            return self.start_beat + dt * (self.start_bpm / 60.0)
        span = self.end_beat - self.start_beat
        diff = self.end_bpm - self.start_bpm
        bpm_b = self.start_bpm * exp((diff / (60.0 * span)) * dt)
        return self.start_beat + span * ((bpm_b - self.start_bpm) / diff)

    def bpm_at(self, beat: float) -> float:
        if abs(self.end_bpm - self.start_bpm) < 1e-9 or not isfinite(self.end_beat):
            return self.start_bpm
        span = self.end_beat - self.start_beat
        frac = min(max((beat - self.start_beat) / span, 0.0), 1.0)
        return self.start_bpm + (self.end_bpm - self.start_bpm) * frac


class TempoMap:
    """Monotonic, reversible beat <-> seconds mapping for constant, curved, or anchored tempos.

    Supports three construction modes:
    1. ``TempoMap.constant(bpm)`` — constant tempo (backward-compatible default).
    2. ``TempoMap.from_curve(...)`` or fluent ``.with_ramp(...)`` / ``.with_tempo_change(...)``
       / ``.with_fermata(...)`` / ``.with_caesura(...)`` — analytically integrated smooth curves.
    3. ``TempoMap.from_anchors([(beat, seconds), ...])`` — piecewise-linear external timing grid.
    """

    def __init__(
        self,
        *,
        initial_bpm: float = 60.0,
        changes: tuple[TempoChange, ...] = (),
        ramps: tuple[TempoRamp, ...] = (),
        pauses: tuple[TempoPause, ...] = (),
        anchors: tuple[tuple[float, float], ...] | None = None,
    ) -> None:
        self._initial_bpm = _validate_bpm(initial_bpm)
        self._changes = tuple(sorted(changes, key=lambda c: c.beat))
        self._ramps = tuple(sorted(ramps, key=lambda r: (r.start_beat, r.end_beat)))
        self._pauses = tuple(sorted(pauses, key=lambda p: (p.beat, 0 if p.kind == "caesura" else 1)))
        self._anchors = anchors

        if anchors is not None:
            self._segments: tuple[_TempoSegment, ...] = ()
        else:
            self._segments = self._compile_segments()

    @classmethod
    def constant(cls, bpm: float = 60.0) -> TempoMap:
        """Build a constant-tempo map at ``bpm`` quarter-note beats per minute."""
        return cls(initial_bpm=_validate_bpm(bpm))

    @classmethod
    def from_curve(
        cls,
        initial_bpm: float = 60.0,
        *,
        changes: Iterable[TempoChange | tuple[BeatLike, float]] = (),
        ramps: Iterable[TempoRamp | tuple[BeatLike, BeatLike, float]] = (),
        fermatas: Iterable[tuple[BeatLike, float]] = (),
        caesuras: Iterable[tuple[BeatLike, float]] = (),
    ) -> TempoMap:
        """Build an expressive tempo map from tempo changes, smooth ramps, fermatas, and breaths."""
        norm_changes = tuple(
            c if isinstance(c, TempoChange) else TempoChange(_as_beat(c[0]), float(c[1]))
            for c in changes
        )
        norm_ramps = tuple(
            r if isinstance(r, TempoRamp) else TempoRamp(_as_beat(r[0]), _as_beat(r[1]), float(r[2]))
            for r in ramps
        )
        norm_pauses = tuple(
            [TempoPause(_as_beat(b), float(s), kind="fermata") for b, s in fermatas]
            + [TempoPause(_as_beat(b), float(s), kind="caesura") for b, s in caesuras]
        )
        return cls(
            initial_bpm=initial_bpm,
            changes=norm_changes,
            ramps=norm_ramps,
            pauses=norm_pauses,
        )

    @classmethod
    def from_anchors(cls, anchors: Iterable[tuple[BeatLike, float]]) -> TempoMap:
        """Build a piecewise-linear TempoMap from strictly monotonic ``(beat, seconds)`` pairs."""
        parsed = tuple((_as_beat(b), float(t)) for b, t in anchors)
        if len(parsed) < 2:
            raise LilyPondError("TempoMap.from_anchors requiere al menos 2 anclas (beat, seconds)")
        for idx, (b, t) in enumerate(parsed):
            if not isfinite(t):
                raise LilyPondError(f"Tiempo inválido en ancla {idx}: {t!r}")
            if idx > 0:
                prev_b, prev_t = parsed[idx - 1]
                if b <= prev_b:
                    raise LilyPondError(
                        f"Los pulsos de las anclas deben ser estrictamente crecientes: {prev_b} -> {b}"
                    )
                if t <= prev_t:
                    raise LilyPondError(
                        f"Los tiempos de las anclas deben ser estrictamente crecientes: {prev_t} -> {t}"
                    )
        first_bpm = 60.0 * (parsed[1][0] - parsed[0][0]) / (parsed[1][1] - parsed[0][1])
        return cls(initial_bpm=first_bpm, anchors=parsed)

    # --- Fluent immutable builders ---

    def _ensure_curve_mode(self) -> None:
        if self._anchors is not None:
            raise LilyPondError(
                "No se pueden encadenar rampas o cambios sobre un TempoMap basado en anclas"
            )

    def with_tempo_change(self, beat: BeatLike, bpm: float) -> TempoMap:
        """Return a new TempoMap with an instantaneous tempo change at ``beat``."""
        self._ensure_curve_mode()
        return TempoMap(
            initial_bpm=self._initial_bpm,
            changes=self._changes + (TempoChange(_as_beat(beat), bpm),),
            ramps=self._ramps,
            pauses=self._pauses,
        )

    def with_ramp(
        self,
        start_beat: BeatLike,
        end_beat: BeatLike,
        target_bpm: float,
        *,
        start_bpm: float | None = None,
    ) -> TempoMap:
        """Return a new TempoMap with a smooth ritardando/accelerando across ``[start_beat, end_beat]``."""
        self._ensure_curve_mode()
        return TempoMap(
            initial_bpm=self._initial_bpm,
            changes=self._changes,
            ramps=self._ramps + (TempoRamp(_as_beat(start_beat), _as_beat(end_beat), target_bpm, start_bpm=start_bpm),),
            pauses=self._pauses,
        )

    def with_fermata(self, beat: BeatLike, extra_seconds: float) -> TempoMap:
        """Return a new TempoMap adding an expressive hold (fermata) on the note attacking at ``beat``."""
        self._ensure_curve_mode()
        return TempoMap(
            initial_bpm=self._initial_bpm,
            changes=self._changes,
            ramps=self._ramps,
            pauses=self._pauses + (TempoPause(_as_beat(beat), extra_seconds, kind="fermata"),),
        )

    def with_caesura(self, beat: BeatLike, pause_seconds: float) -> TempoMap:
        """Return a new TempoMap inserting a brief breath/caesura immediately before ``beat``."""
        self._ensure_curve_mode()
        return TempoMap(
            initial_bpm=self._initial_bpm,
            changes=self._changes,
            ramps=self._ramps,
            pauses=self._pauses + (TempoPause(_as_beat(beat), pause_seconds, kind="caesura"),),
        )

    # --- Curve compilation ---

    def _compile_segments(self) -> tuple[_TempoSegment, ...]:
        # Validate non-overlapping ramps
        for idx in range(1, len(self._ramps)):
            if self._ramps[idx].start_beat < self._ramps[idx - 1].end_beat - 1e-9:
                raise LilyPondError(
                    f"Rampas de tempo superpuestas: {self._ramps[idx - 1]} y {self._ramps[idx]}"
                )

        # Build sorted knot points starting at 0.0 (or earliest event if < 0)
        change_at: dict[float, float] = {}
        for ch in self._changes:
            change_at[ch.beat] = ch.bpm
        ramp_starting_at: dict[float, TempoRamp] = {r.start_beat: r for r in self._ramps}

        knots = {0.0}
        knots.update(change_at.keys())
        for r in self._ramps:
            knots.add(r.start_beat)
            knots.add(r.end_beat)
        sorted_knots = sorted(knots)

        segments: list[_TempoSegment] = []
        current_bpm = self._initial_bpm
        current_time = 0.0

        for idx, b0 in enumerate(sorted_knots):
            if b0 in change_at:
                current_bpm = change_at[b0]

            if idx + 1 < len(sorted_knots):
                b1 = sorted_knots[idx + 1]
                ramp = ramp_starting_at.get(b0)
                if ramp is not None and abs(ramp.end_beat - b1) < 1e-9:
                    s_bpm = ramp.start_bpm if ramp.start_bpm is not None else current_bpm
                    e_bpm = ramp.target_bpm
                    seg = _TempoSegment(b0, b1, s_bpm, e_bpm, current_time)
                    segments.append(seg)
                    current_time = seg.end_time()
                    current_bpm = e_bpm
                else:
                    # Check if [b0, b1] lies inside an active ramp split by a knot
                    enclosing = next(
                        (r for r in self._ramps if r.start_beat <= b0 + 1e-9 and b1 <= r.end_beat + 1e-9),
                        None,
                    )
                    if enclosing is not None:
                        s_bpm = current_bpm
                        rem = enclosing.end_beat - b0
                        frac = (b1 - b0) / rem if rem > 0 else 1.0
                        e_bpm = s_bpm + (enclosing.target_bpm - s_bpm) * frac
                        seg = _TempoSegment(b0, b1, s_bpm, e_bpm, current_time)
                        segments.append(seg)
                        current_time = seg.end_time()
                        current_bpm = e_bpm
                    else:
                        seg = _TempoSegment(b0, b1, current_bpm, current_bpm, current_time)
                        segments.append(seg)
                        current_time = seg.end_time()
            else:
                # Final open-ended segment at current_bpm
                segments.append(_TempoSegment(b0, float("inf"), current_bpm, current_bpm, current_time))

        return tuple(segments)

    # --- Forward & inverse evaluation ---

    def _continuous_beat_to_seconds(self, beat: float) -> float:
        if self._anchors is not None:
            anchors = self._anchors
            if beat <= anchors[0][0]:
                b0, t0 = anchors[0]
                b1, t1 = anchors[1]
                return t0 + (beat - b0) * ((t1 - t0) / (b1 - b0))
            for idx in range(len(anchors) - 1):
                b0, t0 = anchors[idx]
                b1, t1 = anchors[idx + 1]
                if beat <= b1:
                    return t0 + (beat - b0) * ((t1 - t0) / (b1 - b0))
            b0, t0 = anchors[-2]
            b1, t1 = anchors[-1]
            return t1 + (beat - b1) * ((t1 - t0) / (b1 - b0))

        # Curve segments
        if beat < self._segments[0].start_beat:
            seg0 = self._segments[0]
            return seg0.start_time + (beat - seg0.start_beat) * (60.0 / seg0.start_bpm)
        for seg in self._segments:
            if beat <= seg.end_beat:
                return seg.start_time + seg.duration_to(beat)
        last = self._segments[-1]
        return last.start_time + last.duration_to(beat)

    def _pause_offset_at(self, beat: float, *, side: str) -> float:
        """Cumulative pause seconds active at ``beat``.

        - ``side='right'`` (default, attack timestamps): includes fermatas strictly
          before ``beat`` (``p.beat < beat``) and caesuras at or before ``beat``
          (``p.beat <= beat``).
        - ``side='left'`` (release timestamps): includes fermatas strictly before
          ``beat`` (``p.beat < beat``) and caesuras strictly before ``beat``
          (``p.beat < beat``), so a note ending right before a caesura releases
          before the breath silence begins.
        """
        total = 0.0
        eps = 1e-9
        for p in self._pauses:
            if p.kind == "fermata":
                if p.beat < beat - eps:
                    total += p.seconds
            else:  # caesura
                if side == "right":
                    if p.beat <= beat + eps:
                        total += p.seconds
                else:
                    if p.beat < beat - eps:
                        total += p.seconds
        return total

    def beat_to_seconds(self, beat: BeatLike, *, side: str = "right") -> float:
        """Convert musical ``beat`` (quarter-note units) to elapsed seconds.

        Use ``side='right'`` (default) for attack timestamps and ``side='left'``
        for release timestamps (ensuring caesuras produce clean silence between phrases).
        """
        if side not in {"left", "right"}:
            raise ValueError(f"side inválido: {side!r} (usa 'left' o 'right')")
        b = _as_beat(beat)
        return self._continuous_beat_to_seconds(b) + self._pause_offset_at(b, side=side)

    def seconds_to_beat(self, seconds: float) -> float:
        """Invert ``beat_to_seconds`` monotonically to recover the musical beat at ``seconds``."""
        t = float(seconds)
        if not isfinite(t):
            raise LilyPondError(f"Tiempo inválido en seconds_to_beat: {seconds!r}")

        if self._anchors is not None:
            anchors = self._anchors
            if t <= anchors[0][1]:
                b0, t0 = anchors[0]
                b1, t1 = anchors[1]
                return b0 + (t - t0) * ((b1 - b0) / (t1 - t0))
            for idx in range(len(anchors) - 1):
                b0, t0 = anchors[idx]
                b1, t1 = anchors[idx + 1]
                if t <= t1:
                    return b0 + (t - t0) * ((b1 - b0) / (t1 - t0))
            b0, t0 = anchors[-2]
            b1, t1 = anchors[-1]
            return b1 + (t - t1) * ((b1 - b0) / (t1 - t0))

        # Account for discrete fermata/caesura plateaus cleanly in order.
        cumulative_pause = 0.0
        for p in self._pauses:
            t_base = self._continuous_beat_to_seconds(p.beat) + cumulative_pause
            if t < t_base:
                break
            if t <= t_base + p.seconds:
                return p.beat
            cumulative_pause += p.seconds

        t_cont = t - cumulative_pause
        if t_cont < self._segments[0].start_time:
            seg0 = self._segments[0]
            return seg0.start_beat + (t_cont - seg0.start_time) * (seg0.start_bpm / 60.0)
        for seg in self._segments:
            if t_cont <= seg.end_time():
                return seg.beat_at_offset(t_cont - seg.start_time)
        last = self._segments[-1]
        return last.beat_at_offset(t_cont - last.start_time)

    def bpm_at(self, beat: BeatLike) -> float:
        """Return the instantaneous BPM at ``beat``."""
        b = _as_beat(beat)
        if self._anchors is not None:
            anchors = self._anchors
            for idx in range(len(anchors) - 1):
                b0, t0 = anchors[idx]
                b1, t1 = anchors[idx + 1]
                if b <= b1 or idx == len(anchors) - 2:
                    return 60.0 * (b1 - b0) / (t1 - t0)
        for seg in self._segments:
            if b < seg.end_beat or not isfinite(seg.end_beat):
                return seg.bpm_at(b)
        return self._segments[-1].end_bpm

    def span_seconds(self, start_beat: BeatLike, end_beat: BeatLike) -> tuple[float, float]:
        """Return ``(start_seconds, end_seconds)`` for a note spanning ``[start_beat, end_beat]``."""
        s = self.beat_to_seconds(start_beat, side="right")
        e = self.beat_to_seconds(end_beat, side="left")
        if e < s:
            e = s
        return s, e

    def shifted(self, beat_offset: BeatLike) -> _ShiftedTempoMap:
        """Return a view of this TempoMap whose beat 0 corresponds to ``beat_offset``."""
        return _ShiftedTempoMap(self, _as_beat(beat_offset))


class _ShiftedTempoMap:
    """Zero-anchored slice view of a parent ``TempoMap`` starting at ``beat_offset``."""

    def __init__(self, parent: TempoMap, beat_offset: float) -> None:
        self._parent = parent
        self._offset = beat_offset
        self._t0 = parent.beat_to_seconds(beat_offset, side="right")

    def beat_to_seconds(self, beat: BeatLike, *, side: str = "right") -> float:
        return self._parent.beat_to_seconds(_as_beat(beat) + self._offset, side=side) - self._t0

    def seconds_to_beat(self, seconds: float) -> float:
        return self._parent.seconds_to_beat(float(seconds) + self._t0) - self._offset

    def bpm_at(self, beat: BeatLike) -> float:
        return self._parent.bpm_at(_as_beat(beat) + self._offset)

    def span_seconds(self, start_beat: BeatLike, end_beat: BeatLike) -> tuple[float, float]:
        s = self.beat_to_seconds(start_beat, side="right")
        e = self.beat_to_seconds(end_beat, side="left")
        if e < s:
            e = s
        return s, e
