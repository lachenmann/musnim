"""Composable, immutable musical selectors over NoteEvent streams and SVG layer indexes.

Pure Python (no Manim dependency) so all query logic, pitch-class matching,
chord grouping, and set algebra run across Linux, macOS, and Windows in CI.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import re

from .engraving import LilyPondError
from .ratios import pitch_to_ratio
from .score_layers import ScoreGraphic, read_score_layers, select_score_layers
from .semantic_notes import (
    NoteEvent,
    SVGNoteRef,
    read_note_events,
    read_svg_note_refs,
)

_PITCH_CLASS_RE = re.compile(r"^([A-G])(##|bb|[#b]?)(-?\d+)$")

_SEMITONE_BY_LETTER = {
    "C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11,
}
_ACCIDENTAL_SEMITONES = {
    "": 0, "#": 1, "##": 2, "b": -1, "bb": -2,
}


def parse_pitch_class(pitch: str) -> str:
    """Return the spelled pitch class without octave (e.g. 'F#4' -> 'F#', 'Eb5' -> 'Eb')."""
    if not isinstance(pitch, str):
        raise ValueError(f"Altura inválida: {pitch!r}")
    text = pitch.strip()
    match = _PITCH_CLASS_RE.match(text)
    if match:
        return match.group(1) + match.group(2)
    # Allow already-octave-less pitch classes such as "F#" or "Eb"
    if re.match(r"^[A-G](##|bb|[#b]?)$", text):
        return text
    raise ValueError(f"Clase de altura inválida: {pitch!r}")


def pitch_class_semitone(pitch_or_pc: str) -> int:
    """Return pitch class modulo 12 (C=0, C#/Db=1, ..., B=11) for enharmonic matching."""
    pc = parse_pitch_class(pitch_or_pc)
    letter = pc[0]
    accidental = pc[1:]
    return (_SEMITONE_BY_LETTER[letter] + _ACCIDENTAL_SEMITONES[accidental]) % 12


def _event_sort_key(event: NoteEvent) -> tuple[Fraction, str, str, str]:
    return (
        event.onset_exact_beats,
        event.staff or "",
        event.voice or "",
        event.id,
    )


def _to_fraction(value: int | float | Fraction | str) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, (int, str)):
        return Fraction(value)
    return Fraction(value).limit_denominator(1024)


@dataclass(frozen=True)
class ScoreLayerIndex:
    """Pure-Python index connecting musical note IDs with LilyPond SVG layer metadata."""

    layers: tuple[ScoreGraphic, ...] = ()
    note_refs: Mapping[str, SVGNoteRef] = ()  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if not isinstance(self.note_refs, dict):
            object.__setattr__(self, "note_refs", dict(self.note_refs))

    @classmethod
    def from_svg(cls, svg_path: str | Path) -> ScoreLayerIndex:
        return cls(
            layers=read_score_layers(svg_path),
            note_refs=read_svg_note_refs(svg_path),
        )

    def system_of(self, note_id: str) -> int | None:
        ref = self.note_refs.get(note_id)
        return ref.system if ref is not None else None

    def systems_of(self, note_ids: Iterable[str]) -> tuple[int, ...]:
        found = {
            sys_idx
            for nid in note_ids
            if (sys_idx := self.system_of(nid)) is not None
        }
        return tuple(sorted(found))

    def owned_layers(
        self,
        note_ids: Iterable[str],
        *,
        role: str | None = None,
        exclusive: bool = False,
    ) -> tuple[ScoreGraphic, ...]:
        """Return deduplicated layers owned by note_ids.

        When ``exclusive=True``, a multi-owner layer (such as a Beam) is
        included only if ALL of its owners are present in ``note_ids``.
        """
        id_set = set(note_ids)
        if not id_set:
            return ()
        candidates = (
            select_score_layers(self.layers, role)
            if role is not None
            else self.layers
        )
        seen: set[str] = set()
        matched: list[ScoreGraphic] = []
        for layer in candidates:
            if not layer.owners or layer.svg_id in seen:
                continue
            if exclusive:
                ok = all(owner in id_set for owner in layer.owners)
            else:
                ok = any(owner in id_set for owner in layer.owners)
            if ok:
                seen.add(layer.svg_id)
                matched.append(layer)
        return tuple(matched)


@dataclass(frozen=True)
class ScoreSelection:
    """Immutable, chronologically ordered, chainable selection of NoteEvents."""

    events: tuple[NoteEvent, ...] = ()
    layer_index: ScoreLayerIndex | None = None

    def __post_init__(self) -> None:
        dedup: dict[str, NoteEvent] = {}
        for event in self.events:
            dedup[event.id] = event
        ordered = tuple(sorted(dedup.values(), key=_event_sort_key))
        object.__setattr__(self, "events", ordered)

    @classmethod
    def from_events(
        cls,
        events: Iterable[NoteEvent],
        *,
        layer_index: ScoreLayerIndex | None = None,
    ) -> ScoreSelection:
        return cls(tuple(events), layer_index=layer_index)

    @classmethod
    def from_manifest(
        cls,
        manifest: str | Path,
        *,
        svg: str | Path | None = None,
    ) -> ScoreSelection:
        events = read_note_events(manifest)
        index = ScoreLayerIndex.from_svg(svg) if svg is not None else None
        return cls(events, layer_index=index)

    @classmethod
    def from_score(
        cls,
        score,
        events: Iterable[NoteEvent],
    ) -> ScoreSelection:
        """Build a selection bound to a DrawingScore's layers and note refs."""
        index = ScoreLayerIndex(
            layers=tuple(getattr(score, "score_layers", ())),
            note_refs=dict(getattr(score, "note_refs", {})),
        )
        return cls(tuple(events), layer_index=index)

    # --- Container protocol ---

    def __len__(self) -> int:
        return len(self.events)

    def __iter__(self) -> Iterator[NoteEvent]:
        return iter(self.events)

    def __bool__(self) -> bool:
        return bool(self.events)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return ScoreSelection(self.events[index], layer_index=self.layer_index)
        return self.events[index]

    def __contains__(self, item: object) -> bool:
        if isinstance(item, str):
            return any(e.id == item for e in self.events)
        if isinstance(item, NoteEvent):
            return any(e.id == item.id for e in self.events)
        return False

    # --- Set algebra (|, &, -) ---

    def _merge_index(self, other: ScoreSelection) -> ScoreLayerIndex | None:
        return self.layer_index if self.layer_index is not None else other.layer_index

    def __or__(self, other: ScoreSelection) -> ScoreSelection:
        if not isinstance(other, ScoreSelection):
            return NotImplemented
        return ScoreSelection(
            self.events + other.events,
            layer_index=self._merge_index(other),
        )

    def __and__(self, other: ScoreSelection) -> ScoreSelection:
        if not isinstance(other, ScoreSelection):
            return NotImplemented
        other_ids = {e.id for e in other.events}
        return ScoreSelection(
            tuple(e for e in self.events if e.id in other_ids),
            layer_index=self._merge_index(other),
        )

    def __sub__(self, other: ScoreSelection) -> ScoreSelection:
        if not isinstance(other, ScoreSelection):
            return NotImplemented
        other_ids = {e.id for e in other.events}
        return ScoreSelection(
            tuple(e for e in self.events if e.id not in other_ids),
            layer_index=self._merge_index(other),
        )

    # --- Summary properties ---

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(e.id for e in self.events)

    @property
    def pitches(self) -> tuple[str, ...]:
        return tuple(e.pitch for e in self.events)

    @property
    def measures(self) -> tuple[int, ...]:
        return tuple(sorted({e.measure for e in self.events if e.measure is not None}))

    @property
    def staves(self) -> tuple[str, ...]:
        return tuple(sorted({e.staff for e in self.events if e.staff is not None}))

    @property
    def voices(self) -> tuple[str, ...]:
        return tuple(sorted({e.voice for e in self.events if e.voice is not None}))

    @property
    def systems(self) -> tuple[int, ...]:
        if self.layer_index is None:
            return ()
        return self.layer_index.systems_of(self.ids)

    @property
    def onset_beats(self) -> Fraction | None:
        if not self.events:
            return None
        return min(e.onset_exact_beats for e in self.events)

    @property
    def end_beats(self) -> Fraction | None:
        if not self.events:
            return None
        return max(e.onset_exact_beats + e.duration_exact_beats for e in self.events)

    # --- Chainable musical filters ---

    def _filtered(self, predicate: Callable[[NoteEvent], bool]) -> ScoreSelection:
        return ScoreSelection(
            tuple(e for e in self.events if predicate(e)),
            layer_index=self.layer_index,
        )

    def where(self, predicate: Callable[[NoteEvent], bool]) -> ScoreSelection:
        """Filter events by an arbitrary predicate."""
        return self._filtered(predicate)

    def by_staff(self, *staves: str) -> ScoreSelection:
        allowed = set(staves)
        return self._filtered(lambda e: e.staff in allowed)

    def by_voice(self, *voices: str) -> ScoreSelection:
        allowed = set(voices)
        return self._filtered(lambda e: e.voice in allowed)

    def by_measures(self, start: int, end: int | None = None) -> ScoreSelection:
        if start < 1:
            raise ValueError("El número de compás inicial debe ser >= 1")
        stop = start if end is None else end
        if stop < start:
            raise ValueError(f"Rango de compases invertido: {start}..{stop}")
        return self._filtered(
            lambda e: e.measure is not None and start <= e.measure <= stop
        )

    def by_beat_range(
        self,
        start: int | float | Fraction,
        end: int | float | Fraction,
        *,
        inclusive_end: bool = False,
    ) -> ScoreSelection:
        """Filter events whose global beat onset lies in [start, end) (or [start, end])."""
        lo = _to_fraction(start)
        hi = _to_fraction(end)
        if hi < lo:
            raise ValueError(f"Rango de tiempos invertido: {start}..{end}")
        if inclusive_end:
            return self._filtered(lambda e: lo <= e.onset_exact_beats <= hi)
        return self._filtered(lambda e: lo <= e.onset_exact_beats < hi)

    def by_ids(self, *ids: str) -> ScoreSelection:
        allowed = set(ids)
        return self._filtered(lambda e: e.id in allowed)

    def by_alias(self, *aliases: str) -> ScoreSelection:
        """Select notes tagged with explicit analytical aliases (\\musnimAlias)."""
        return self.by_ids(*aliases)

    def by_pitch_class(
        self, *pitch_classes: str, enharmonic: bool = False
    ) -> ScoreSelection:
        """Filter notes by pitch class (spelled strictly by default, or enharmonically)."""
        if enharmonic:
            allowed_semi = {pitch_class_semitone(pc) for pc in pitch_classes}
            return self._filtered(
                lambda e: pitch_class_semitone(e.pitch) in allowed_semi
            )
        allowed_spelled = {parse_pitch_class(pc) for pc in pitch_classes}
        return self._filtered(lambda e: parse_pitch_class(e.pitch) in allowed_spelled)

    def by_system(self, *systems: int) -> ScoreSelection:
        """Filter notes belonging to specific engraved system numbers."""
        if self.layer_index is None:
            raise LilyPondError(
                "by_system requiere una selección vinculada a ScoreLayerIndex o DrawingScore"
            )
        allowed = set(systems)
        return self._filtered(lambda e: self.layer_index.system_of(e.id) in allowed)  # type: ignore[union-attr]

    def window(self, start_id: str, count: int) -> ScoreSelection:
        """Return ``count`` consecutive notes in this selection starting at ``start_id``."""
        if count < 1:
            raise ValueError("count debe ser >= 1")
        for idx, event in enumerate(self.events):
            if event.id == start_id:
                return ScoreSelection(
                    self.events[idx : idx + count],
                    layer_index=self.layer_index,
                )
        raise LilyPondError(f"Nota inicial no encontrada en la selección: {start_id}")

    def highest(self) -> NoteEvent:
        """Return the highest-pitched NoteEvent in this selection using exact ratios."""
        if not self.events:
            raise LilyPondError("No se puede obtener highest() de una selección vacía")
        return max(self.events, key=lambda e: pitch_to_ratio(e.pitch))

    def lowest(self) -> NoteEvent:
        """Return the lowest-pitched NoteEvent in this selection using exact ratios."""
        if not self.events:
            raise LilyPondError("No se puede obtener lowest() de una selección vacía")
        return min(self.events, key=lambda e: pitch_to_ratio(e.pitch))

    # --- Chord & vertical grouping ---

    def chords(self, *, by_voice: bool = False) -> tuple[ScoreSelection, ...]:
        """Group simultaneous notes into ordered chord ScoreSelections.

        By default (``by_voice=False``), groups all notes sharing the same
        exact beat onset across staves (harmonic vertical slices).
        When ``by_voice=True``, groups separately by ``(staff, voice, chord_id/onset)``.
        """
        buckets: dict[tuple, list[NoteEvent]] = {}
        order: list[tuple] = []
        for event in self.events:
            if by_voice:
                key = (
                    event.onset_exact_beats,
                    event.staff or "",
                    event.voice or "",
                    event.chord_id or event.id,
                )
            else:
                key = (event.onset_exact_beats,)
            if key not in buckets:
                buckets[key] = []
                order.append(key)
            buckets[key].append(event)
        return tuple(
            ScoreSelection(tuple(buckets[k]), layer_index=self.layer_index)
            for k in order
        )

    def chord_at(
        self,
        measure: int,
        beat: int | float | Fraction,
        *,
        beats_per_measure: int | float | Fraction = 4,
    ) -> ScoreSelection:
        """Return all notes attacking at 1-indexed ``beat`` within ``measure``."""
        if measure < 1:
            raise ValueError("measure debe ser >= 1")
        beat_frac = _to_fraction(beat)
        if beat_frac < 1:
            raise ValueError("beat es 1-indexado (beat >= 1)")
        bpm = _to_fraction(beats_per_measure)
        in_measure = self.by_measures(measure)
        if not in_measure:
            return ScoreSelection((), layer_index=self.layer_index)
        measure_start = (measure - 1) * bpm
        target_onset = measure_start + (beat_frac - 1)
        return in_measure._filtered(lambda e: e.onset_exact_beats == target_onset)
