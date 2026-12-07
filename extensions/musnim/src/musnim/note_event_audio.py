"""Monophonic schematic note playback driven by the score-event manifest.

This first laboratory treats one score beat as an explicit number of seconds.
Intervals are represented as exact ratios; synthesis is audio teaching material
rather than a recorded or reconstructed Strauss performance.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
from pathlib import Path
import wave

import numpy as np

from .audio import BASE_C4_HZ
from .engraving import LilyPondError
from .ratios import pitch_to_ratio
from .semantic_notes import DynamicEvent, NoteEvent
from .tempo_map import TempoMap

AVAILABLE_TIMBRES: tuple[str, ...] = ("pure", "default", "piano_warm", "harpsichord")

# Opt-in dynamic gain multipliers for expressive playback when dynamics are supplied.
DYNAMIC_GAIN_MULTIPLIERS: dict[str, float] = {
    "ppp": 0.35,
    "pp": 0.45,
    "p": 0.58,
    "mp": 0.78,
    "mf": 1.00,
    "f": 1.25,
    "ff": 1.50,
    "fff": 1.70,
    "sfz": 1.60,
    "fp": 1.20,
}

# The first scene only covers the three pitches in the Naturmotiv.
_PITCH_RATIOS = {
    "C4": Fraction(1),
    "G4": Fraction(3, 2),
    "C5": Fraction(2),
}


@dataclass(frozen=True)
class ScheduledNote:
    event: NoteEvent
    start_seconds: float
    duration_seconds: float
    frequency_hz: float

    @property
    def end_seconds(self) -> float:
        return self.start_seconds + self.duration_seconds


@dataclass(frozen=True)
class AudioSpan:
    """Continuous acoustic tone produced after merging tied continuations."""

    origin_id: str
    note_ids: tuple[str, ...]
    start_seconds: float
    duration_seconds: float
    frequency_hz: float

    @property
    def end_seconds(self) -> float:
        return self.start_seconds + self.duration_seconds


def resolve_tied_audio_spans(
    schedule: tuple[ScheduledNote, ...],
) -> tuple[AudioSpan, ...]:
    """Merge tied continuation notes into their origin note's continuous sustain."""
    by_id = {item.event.id: item for item in schedule}
    root_by_id: dict[str, str] = {}
    members_by_root: dict[str, list[ScheduledNote]] = {}

    for item in schedule:
        nid = item.event.id
        if item.event.is_tied_continuation:
            parent_id = item.event.tie_from
            if parent_id is None or parent_id not in by_id:
                raise LilyPondError(
                    f"Nota ligada sin origen en el calendario: {nid} (tie_from={parent_id!r})"
                )
            root_id = root_by_id.get(parent_id, parent_id)
            origin = by_id[root_id]
            if abs(origin.frequency_hz - item.frequency_hz) > 0.2:
                raise LilyPondError(
                    f"Ligadura entre alturas distintas: {root_id} ({origin.event.pitch}) "
                    f"-> {nid} ({item.event.pitch})"
                )
            root_by_id[nid] = root_id
            members_by_root[root_id].append(item)
        else:
            root_by_id[nid] = nid
            members_by_root[nid] = [item]

    spans: list[AudioSpan] = []
    for item in schedule:
        nid = item.event.id
        if nid not in members_by_root:
            continue
        chain = members_by_root[nid]
        start = chain[0].start_seconds
        end = max(member.end_seconds for member in chain)
        spans.append(
            AudioSpan(
                origin_id=nid,
                note_ids=tuple(member.event.id for member in chain),
                start_seconds=start,
                duration_seconds=end - start,
                frequency_hz=chain[0].frequency_hz,
            )
        )
    return tuple(spans)


def make_note_schedule(
    events: tuple[NoteEvent, ...],
    *,
    lead_in_seconds: float = 8.0,
    seconds_per_beat: float = 3.0,
    polyphonic: bool = False,
    tuning: str = "pilot",
    tempo_map: TempoMap | None = None,
) -> tuple[ScheduledNote, ...]:
    """Produce a time-and-frequency contract for monophonic or polyphonic scenes."""
    if not isfinite(lead_in_seconds) or lead_in_seconds < 0:
        raise LilyPondError("Parámetros temporales del calendario inválidos")
    if tempo_map is None and (not isfinite(seconds_per_beat) or seconds_per_beat <= 0):
        raise LilyPondError("Parámetros temporales del calendario inválidos")
    if not events:
        raise LilyPondError("Se requiere al menos una nota para la demostración")

    result: list[ScheduledNote] = []
    for event in events:
        if tuning == "pilot":
            ratio = _PITCH_RATIOS.get(event.pitch)
            if ratio is None:
                raise LilyPondError(f"Altura fuera del piloto: {event.pitch}")
        else:
            try:
                ratio = pitch_to_ratio(event.pitch, tuning=tuning)
            except ValueError as error:
                raise LilyPondError(str(error)) from error
        onset_beats = float(event.onset * 4) if event.onset is not None else event.onset_beats
        duration_beats = (
            float(event.duration * 4) if event.duration is not None else event.duration_beats
        )
        if tempo_map is not None:
            s_rel, e_rel = tempo_map.span_seconds(onset_beats, onset_beats + duration_beats)
            start = lead_in_seconds + s_rel
            duration = e_rel - s_rel
        else:
            start = lead_in_seconds + onset_beats * seconds_per_beat
            duration = duration_beats * seconds_per_beat
        if duration <= 0 or not isfinite(start) or not isfinite(duration):
            raise LilyPondError(f"Duración inválida de {event.id}")
        if not polyphonic and result and start < result[-1].end_seconds - 1e-7:
            raise LilyPondError(
                f"El piloto es monofónico: eventos superpuestos en {event.id}"
            )
        result.append(
            ScheduledNote(
                event=event,
                start_seconds=start,
                duration_seconds=duration,
                frequency_hz=BASE_C4_HZ * float(ratio),
            )
        )
    return tuple(result)


def _gain_multiplier_for_span(
    origin: NoteEvent,
    dynamics: tuple[DynamicEvent, ...] | None,
) -> float:
    if not dynamics:
        return 1.0
    origin_onset = float(origin.onset * 4) if origin.onset is not None else origin.onset_beats
    active: DynamicEvent | None = None
    for dyn in dynamics:
        dyn_onset = float(dyn.onset * 4) if dyn.onset is not None else dyn.onset_beats
        if dyn_onset <= origin_onset + 1e-6:
            active = dyn
    if active is None:
        return 1.0
    return DYNAMIC_GAIN_MULTIPLIERS.get(active.text.lower(), 1.0)


def _render_tone_waveform(
    t: np.ndarray,
    length: float,
    frequency: float,
    *,
    sample_rate: int,
    timbre: str,
    dynamic_multiplier: float,
) -> np.ndarray:
    """Synthesize one continuous tone span in pure NumPy according to ``timbre``."""
    nyquist_limit = 0.46 * sample_rate

    if timbre in ("pure", "default"):
        # Preserved bit-for-bit for backward compatibility with all prior FFT tests.
        envelope = np.minimum.reduce((
            np.ones_like(t),
            t / 0.07,
            np.maximum(0.0, (length - t) / 0.14),
        ))
        partials = np.zeros_like(t)
        for k, weight in ((1, 1.0), (2, 0.22), (3, 0.09), (4, 0.04)):
            partials += weight * np.sin(2 * np.pi * frequency * k * t)
        return envelope * partials

    # Brightness scalar in [0.25, 1.15] driven smoothly by active dynamic (ff brighter than p).
    brightness = float(np.clip((dynamic_multiplier - 0.35) / 1.15, 0.20, 1.15))

    if timbre == "piano_warm":
        # Smooth hammer onset (~10ms) + natural damper release tail without clicks.
        attack = 1.0 - np.exp(-t / 0.0045)
        release_dur = min(0.11, max(0.025, 0.22 * length))
        release = np.clip((length - t) / release_dur, 0.0, 1.0)
        # Subtle warm hammer-felt transient burst during first ~22ms.
        hammer = 0.08 * brightness * np.exp(-t / 0.012) * np.sin(2 * np.pi * min(frequency * 2.01, nyquist_limit) * t)

        # Register-aware base decay: bass sustains longer & warmer; treble decays crisper.
        pitch_factor = float(np.clip(np.log2(max(frequency, 32.0) / 130.81), -1.5, 3.0))
        base_decay = max(0.28, 0.55 + 0.18 * pitch_factor)
        # Gentle acoustic piano stiffness coefficient.
        inharmonicity = 0.00016

        # Bass strings emphasize 2nd/3rd partials for warm clarity; treble favors crystalline fundamental.
        bass_boost = float(np.clip((180.0 - frequency) / 140.0, 0.0, 1.0))
        base_weights = (
            1.00,
            0.38 + 0.22 * bass_boost,
            0.18 + 0.10 * bass_boost,
            0.10,
            0.065,
            0.042,
            0.026,
            0.016,
        )
        partials = np.zeros_like(t)
        for k, base_w in enumerate(base_weights, start=1):
            fk = frequency * k * np.sqrt(1.0 + inharmonicity * (k * k))
            if fk >= nyquist_limit:
                break
            # Higher partials scale strongly with dynamic brightness and decay faster.
            dyn_tilt = 1.0 if k == 1 else (0.35 + 0.85 * (brightness ** (0.45 * (k - 1))))
            k_decay = base_decay * (1.0 + 0.52 * ((k - 1) ** 1.35))
            partials += (base_w * dyn_tilt) * np.exp(-k_decay * t) * np.sin(2 * np.pi * fk * t)

        return attack * release * (partials + hammer)

    if timbre == "harpsichord":
        # Brisk quill pluck (~3.5ms), raised-cosine anti-click release, lively decay for Presto bursts.
        attack = 1.0 - np.exp(-t / 0.0016)
        # Brief 3ms micro-separation on rapid repeated notes (<0.14s) so every re-attack reads cleanly.
        eff_len = max(0.012, length - (0.004 if length <= 0.14 else 0.0))
        release_dur = min(0.038, max(0.012, 0.24 * eff_len))
        rel_frac = np.clip((eff_len - t) / release_dur, 0.0, 1.0)
        release = 0.5 * (1.0 - np.cos(np.pi * rel_frac))
        pitch_factor = float(np.clip(np.log2(max(frequency, 65.0) / 261.63), -1.0, 2.5))
        base_decay = max(1.15, 1.75 + 0.38 * pitch_factor)

        weights = (1.00, 0.62, 0.44, 0.30, 0.22, 0.15, 0.11, 0.08, 0.055, 0.038)
        partials = np.zeros_like(t)
        for k, base_w in enumerate(weights, start=1):
            fk = frequency * k
            if fk >= nyquist_limit:
                break
            dyn_tilt = 1.0 if k == 1 else (0.65 + 0.45 * brightness)
            k_decay = base_decay * (1.0 + 0.28 * (k - 1))
            partials += (base_w * dyn_tilt) * np.exp(-k_decay * t) * np.sin(2 * np.pi * fk * t)

        return attack * release * partials

    raise ValueError(
        f"Timbre desconocido: {timbre!r}. Opciones válidas: {', '.join(AVAILABLE_TIMBRES)}"
    )


def synthesize_scheduled_notes(
    destination: str | Path,
    schedule: tuple[ScheduledNote, ...],
    *,
    sample_rate: int = 22050,
    include_low_c_intro: bool = True,
    dynamics: tuple[DynamicEvent, ...] | None = None,
    gain_scale: float = 1.0,
    timbre: str = "pure",
) -> Path:
    """Render a deterministic 16-bit WAV using the exact event schedule.

    Parameters
    ----------
    timbre:
        ``'pure'`` / ``'default'`` preserves the original didactic additive
        synthesizer; ``'piano_warm'`` adds warm dynamic-sensitive piano
        harmonics; ``'harpsichord'`` provides crisp plucked baroque clarity.
    """
    if sample_rate < 8000:
        raise ValueError("Sample rate must be at least 8000 Hz")
    if not schedule:
        raise ValueError("The event schedule must contain notes")
    timbre_norm = timbre.lower().strip()
    if timbre_norm not in AVAILABLE_TIMBRES:
        raise ValueError(
            f"Timbre desconocido: {timbre!r}. Opciones válidas: {', '.join(AVAILABLE_TIMBRES)}"
        )

    duration_seconds = max(note.end_seconds for note in schedule)
    total_samples = int(round(duration_seconds * sample_rate))
    samples = np.zeros(total_samples, dtype=np.float64)

    def add_tone(
        start: float,
        length: float,
        frequency: float,
        gain: float,
        dynamic_multiplier: float = 1.0,
    ):
        low = int(round(start * sample_rate))
        high = min(total_samples, int(round((start + length) * sample_rate)))
        if high <= low:
            return
        t = np.arange(high - low, dtype=np.float64) / sample_rate
        wave_chunk = _render_tone_waveform(
            t,
            length,
            frequency,
            sample_rate=sample_rate,
            timbre=timbre_norm,
            dynamic_multiplier=dynamic_multiplier,
        )
        samples[low:high] += gain * wave_chunk

    if include_low_c_intro and duration_seconds >= 8.0:
        add_tone(1.0, 6.0, BASE_C4_HZ / 2.0, 0.22, dynamic_multiplier=0.8)

    events_by_id = {item.event.id: item.event for item in schedule}
    for span in resolve_tied_audio_spans(schedule):
        multiplier = _gain_multiplier_for_span(events_by_id[span.origin_id], dynamics)
        add_tone(
            span.start_seconds,
            span.duration_seconds,
            span.frequency_hz,
            0.28 * multiplier,
            dynamic_multiplier=multiplier,
        )

    # Anti-clipping normalization preserving dynamic contrast and gain_scale.
    if timbre_norm in ("pure", "default"):
        peak = max(float(np.max(np.abs(samples))), 1.0)
        headroom = 1.0
    else:
        # Remove any tiny DC bias before normalizing rapid repeated-note bursts.
        if len(samples) > 0:
            samples = samples - float(np.mean(samples))
        peak = max(float(np.max(np.abs(samples))), 1e-6)
        headroom = 0.94

    clamped_scale = max(0.0, min(1.0, float(gain_scale)))
    normalized = np.clip((samples / peak) * headroom * clamped_scale, -1.0, 1.0)
    pcm = np.asarray(normalized * 32766, dtype="<i2")
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(pcm.tobytes())
    return path
