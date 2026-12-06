"""Stable musical event identities mapped onto LilyPond SVG identifiers.

The musical timeline is defined by the event manifest and independently
of the element order chosen by LilyPond in the SVG file.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import json
from math import isfinite
from pathlib import Path
from xml.etree import ElementTree as ET

from .engraving import LilyPondError, validate_note_coverage


@dataclass(frozen=True)
class SVGNoteRef:
    musical_id: str
    svg_id: str
    tag: str
    staff: str | None = None
    voice: str | None = None
    system: int | None = None


@dataclass(frozen=True)
class NoteEvent:
    id: str
    pitch: str
    onset_beats: float
    duration_beats: float
    staff: str | None = None
    voice: str | None = None
    chord_id: str | None = None
    measure: int | None = None
    onset: Fraction | None = None
    duration: Fraction | None = None
    tie_from: str | None = None
    is_tied_continuation: bool = False

    @property
    def onset_exact_beats(self) -> Fraction:
        """Exact quarter-note beat onset as a Fraction."""
        if self.onset is not None:
            return self.onset * 4
        return Fraction(self.onset_beats).limit_denominator(1024)

    @property
    def duration_exact_beats(self) -> Fraction:
        """Exact quarter-note beat duration as a Fraction."""
        if self.duration is not None:
            return self.duration * 4
        return Fraction(self.duration_beats).limit_denominator(1024)


@dataclass(frozen=True)
class RestEvent:
    id: str
    kind: str
    onset_beats: float
    duration_beats: float
    onset: Fraction | None = None
    duration: Fraction | None = None
    measure: int | None = None
    staff: str | None = None
    voice: str | None = None


@dataclass(frozen=True)
class DynamicEvent:
    text: str
    onset_beats: float
    onset: Fraction | None = None
    measure: int | None = None
    staff: str | None = None
    voice: str | None = None
    owners: tuple[str, ...] = ()


@dataclass(frozen=True)
class MarkEvent:
    kind: str
    text: str | None
    onset_beats: float
    onset: Fraction | None = None
    measure: int | None = None
    staff: str | None = None
    voice: str | None = None


def _optional_str(value: object, field: str, identifier: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise LilyPondError(f"Campo {field} inválido en nota: {identifier}")
    return value.strip()


def _optional_system(raw: str | None, identifier: str) -> int | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text.isdigit() or int(text) < 1:
        raise LilyPondError(f"Sistema inválido en nota {identifier}: {raw!r}")
    return int(text)


def _optional_measure(value: object, identifier: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise LilyPondError(f"Compás inválido en evento: {identifier}")
    return value


def _optional_fraction(
    value: object, field: str, identifier: str, *, allow_zero: bool
) -> Fraction | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise LilyPondError(f"Fracción {field} inválida en evento: {identifier}")
    try:
        parsed = Fraction(value)
    except (ValueError, ZeroDivisionError) as error:
        raise LilyPondError(f"Fracción {field} inválida en evento: {identifier}") from error
    if (allow_zero and parsed < 0) or (not allow_zero and parsed <= 0):
        raise LilyPondError(f"Fracción {field} fuera de rango en evento: {identifier}")
    return parsed


def read_svg_note_refs(source: str | Path) -> dict[str, SVGNoteRef]:
    """Map data-musnim-id to an ordinary SVG id regardless of DOM order."""
    try:
        root = ET.parse(source).getroot()
    except (ET.ParseError, OSError) as error:
        raise LilyPondError(f"SVG inválido: {source}") from error
    results: dict[str, SVGNoteRef] = {}
    graphic_ids: set[str] = set()
    for item in root.iter():
        musical_id = item.attrib.get("data-musnim-id")
        if musical_id is None:
            continue
        graphic_id = item.attrib.get("id")
        if not musical_id or not graphic_id:
            raise LilyPondError(
                "Una nota SVG carece de data-musnim-id o del atributo id: "
                f"{item.tag}"
            )
        if musical_id in results or graphic_id in graphic_ids:
            raise LilyPondError(
                f"Identificador musical o gráfico SVG repetido: "
                f"{musical_id}, {graphic_id}"
            )
        results[musical_id] = SVGNoteRef(
            musical_id=musical_id,
            svg_id=graphic_id,
            tag=item.tag.rsplit("}", 1)[-1],
            staff=_optional_str(
                item.attrib.get("data-musnim-staff"), "data-musnim-staff", musical_id
            ),
            voice=_optional_str(
                item.attrib.get("data-musnim-voice"), "data-musnim-voice", musical_id
            ),
            system=_optional_system(
                item.attrib.get("data-musnim-system"), musical_id
            ),
        )
        graphic_ids.add(graphic_id)
    if not results:
        raise LilyPondError(
            "El SVG no contiene notas con identificador data-musnim-id"
        )
    return results


def read_note_events(source: str | Path) -> tuple[NoteEvent, ...]:
    """Parse a typed musical event stream in chronological order."""
    try:
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
        raw_events = payload["events"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise LilyPondError(f"Manifiesto musical ilegible: {source}") from error
    if not isinstance(raw_events, list) or not raw_events:
        raise LilyPondError("El manifiesto musical debe contener eventos")
    events: list[NoteEvent] = []
    seen: set[str] = set()
    for raw in raw_events:
        try:
            identifier = raw["id"]
            pitch = raw["pitch"]
        except (TypeError, KeyError) as error:
            raise LilyPondError("Un evento musical está incompleto") from error
        if (
            not isinstance(identifier, str) or not identifier
            or not isinstance(pitch, str) or not pitch
            or identifier in seen
        ):
            raise LilyPondError(f"IDs o alturas inválidos: {identifier}")

        onset_frac = _optional_fraction(
            raw.get("onset"), "onset", identifier, allow_zero=True
        )
        duration_frac = _optional_fraction(
            raw.get("duration"), "duration", identifier, allow_zero=False
        )
        if "onset_beats" in raw and "duration_beats" in raw:
            onset = raw["onset_beats"]
            duration = raw["duration_beats"]
        elif onset_frac is not None and duration_frac is not None:
            onset = float(onset_frac * 4)
            duration = float(duration_frac * 4)
        else:
            raise LilyPondError("Un evento musical está incompleto")

        if (
            isinstance(onset, bool) or isinstance(duration, bool)
            or not isinstance(onset, (int, float))
            or not isinstance(duration, (int, float))
            or not isfinite(onset) or not isfinite(duration)
            or onset < 0 or duration <= 0
        ):
            raise LilyPondError(f"Tiempo inválido en nota: {identifier}")
        if events and onset < events[-1].onset_beats - 1e-9:
            raise LilyPondError("Los eventos deben ordenarse por inicio")

        tie_from = _optional_str(raw.get("tie_from"), "tie_from", identifier)
        raw_tied = raw.get("is_tied_continuation", tie_from is not None)
        if not isinstance(raw_tied, bool):
            raise LilyPondError(f"Estado de ligadura inválido en nota: {identifier}")
        if tie_from is not None and tie_from not in seen:
            raise LilyPondError(
                f"Ligadura apunta a nota origen inexistente o posterior: "
                f"{identifier} <- {tie_from}"
            )
        if tie_from is not None and not raw_tied:
            raise LilyPondError(
                f"Ligadura incoherente en {identifier}: tie_from definido sin is_tied_continuation"
            )

        events.append(NoteEvent(
            id=identifier, pitch=pitch,
            onset_beats=float(onset), duration_beats=float(duration),
            staff=_optional_str(raw.get("staff"), "staff", identifier),
            voice=_optional_str(raw.get("voice"), "voice", identifier),
            chord_id=_optional_str(raw.get("chord_id"), "chord_id", identifier),
            measure=_optional_measure(raw.get("measure"), identifier),
            onset=onset_frac,
            duration=duration_frac,
            tie_from=tie_from,
            is_tied_continuation=raw_tied,
        ))
        seen.add(identifier)
    return tuple(events)


def read_rest_events(source: str | Path) -> tuple[RestEvent, ...]:
    """Parse optional rest / multi-measure-rest events from a manifest."""
    try:
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as error:
        raise LilyPondError(f"Manifiesto musical ilegible: {source}") from error
    raw_rests = payload.get("rests")
    if raw_rests is None:
        return ()
    if not isinstance(raw_rests, list):
        raise LilyPondError("El campo rests del manifiesto debe ser una lista")
    rests: list[RestEvent] = []
    seen: set[str] = set()
    for raw in raw_rests:
        try:
            identifier = raw["id"]
            kind = raw.get("kind", "rest")
        except (TypeError, KeyError) as error:
            raise LilyPondError("Un silencio en el manifiesto está incompleto") from error
        if (
            not isinstance(identifier, str) or not identifier
            or identifier in seen
            or kind not in ("rest", "multi-measure-rest")
        ):
            raise LilyPondError(f"Silencio inválido en manifiesto: {identifier!r}")
        onset_frac = _optional_fraction(
            raw.get("onset"), "onset", identifier, allow_zero=True
        )
        duration_frac = _optional_fraction(
            raw.get("duration"), "duration", identifier, allow_zero=False
        )
        onset = raw.get("onset_beats", float(onset_frac * 4) if onset_frac is not None else None)
        duration = raw.get("duration_beats", float(duration_frac * 4) if duration_frac is not None else None)
        if (
            isinstance(onset, bool) or isinstance(duration, bool)
            or not isinstance(onset, (int, float))
            or not isinstance(duration, (int, float))
            or not isfinite(onset) or not isfinite(duration)
            or onset < 0 or duration <= 0
        ):
            raise LilyPondError(f"Tiempo inválido en silencio: {identifier}")
        rests.append(RestEvent(
            id=identifier,
            kind=kind,
            onset_beats=float(onset),
            duration_beats=float(duration),
            onset=onset_frac,
            duration=duration_frac,
            measure=_optional_measure(raw.get("measure"), identifier),
            staff=_optional_str(raw.get("staff"), "staff", identifier),
            voice=_optional_str(raw.get("voice"), "voice", identifier),
        ))
        seen.add(identifier)
    return tuple(rests)


def read_dynamic_events(source: str | Path) -> tuple[DynamicEvent, ...]:
    """Parse optional Layer B dynamic markings (pp..ff, sfz) from a manifest."""
    try:
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as error:
        raise LilyPondError(f"Manifiesto musical ilegible: {source}") from error
    raw_items = payload.get("dynamics")
    if raw_items is None:
        return ()
    if not isinstance(raw_items, list):
        raise LilyPondError("El campo dynamics del manifiesto debe ser una lista")
    result: list[DynamicEvent] = []
    for idx, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise LilyPondError(f"Dinámica inválida en posición {idx}")
        text = _optional_str(raw.get("text"), "text", f"dynamic[{idx}]")
        if text is None:
            raise LilyPondError(f"Dinámica sin texto en posición {idx}")
        onset_frac = _optional_fraction(
            raw.get("onset"), "onset", f"dynamic[{idx}]", allow_zero=True
        )
        onset = raw.get(
            "onset_beats",
            float(onset_frac * 4) if onset_frac is not None else None,
        )
        if (
            isinstance(onset, bool)
            or not isinstance(onset, (int, float))
            or not isfinite(onset)
            or onset < 0
        ):
            raise LilyPondError(f"Tiempo inválido en dinámica: {text}")
        raw_owners = raw.get("owners", [])
        if not isinstance(raw_owners, list) or any(
            not isinstance(item, str) or not item for item in raw_owners
        ):
            raise LilyPondError(f"Propietarios inválidos en dinámica: {text}")
        result.append(
            DynamicEvent(
                text=text,
                onset_beats=float(onset),
                onset=onset_frac,
                measure=_optional_measure(raw.get("measure"), f"dynamic[{idx}]"),
                staff=_optional_str(raw.get("staff"), "staff", f"dynamic[{idx}]"),
                voice=_optional_str(raw.get("voice"), "voice", f"dynamic[{idx}]"),
                owners=tuple(raw_owners),
            )
        )
    return tuple(result)


def read_mark_events(source: str | Path) -> tuple[MarkEvent, ...]:
    """Parse optional Layer B textual/tempo marks from a manifest."""
    try:
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as error:
        raise LilyPondError(f"Manifiesto musical ilegible: {source}") from error
    raw_items = payload.get("marks")
    if raw_items is None:
        return ()
    if not isinstance(raw_items, list):
        raise LilyPondError("El campo marks del manifiesto debe ser una lista")
    result: list[MarkEvent] = []
    for idx, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise LilyPondError(f"Marca inválida en posición {idx}")
        kind = _optional_str(raw.get("kind"), "kind", f"mark[{idx}]")
        if kind is None:
            raise LilyPondError(f"Marca sin tipo en posición {idx}")
        onset_frac = _optional_fraction(
            raw.get("onset"), "onset", f"mark[{idx}]", allow_zero=True
        )
        onset = raw.get(
            "onset_beats",
            float(onset_frac * 4) if onset_frac is not None else None,
        )
        if (
            isinstance(onset, bool)
            or not isinstance(onset, (int, float))
            or not isfinite(onset)
            or onset < 0
        ):
            raise LilyPondError(f"Tiempo inválido en marca: {kind}")
        result.append(
            MarkEvent(
                kind=kind,
                text=_optional_str(raw.get("text"), "text", f"mark[{idx}]"),
                onset_beats=float(onset),
                onset=onset_frac,
                measure=_optional_measure(raw.get("measure"), f"mark[{idx}]"),
                staff=_optional_str(raw.get("staff"), "staff", f"mark[{idx}]"),
                voice=_optional_str(raw.get("voice"), "voice", f"mark[{idx}]"),
            )
        )
    return tuple(result)


def matched_svg_notes(
    svg: str | Path, manifest: str | Path
) -> tuple[tuple[NoteEvent, SVGNoteRef], ...]:
    """Join the graphical notes and score events in the score's chronology."""
    events = read_note_events(manifest)
    refs = read_svg_note_refs(svg)
    validate_note_coverage([event.id for event in events], list(refs))
    matched: list[tuple[NoteEvent, SVGNoteRef]] = []
    for event in events:
        ref = refs[event.id]
        if event.staff and ref.staff and event.staff != ref.staff:
            raise LilyPondError(
                f"Pentagrama incoherente en {event.id}: "
                f"manifiesto={event.staff!r}, SVG={ref.staff!r}"
            )
        if event.voice and ref.voice and event.voice != ref.voice:
            raise LilyPondError(
                f"Voz incoherente en {event.id}: "
                f"manifiesto={event.voice!r}, SVG={ref.voice!r}"
            )
        matched.append((event, ref))
    return tuple(matched)


def group_events_by_onset(
    events: tuple[NoteEvent, ...], *, tolerance: float = 1e-9
) -> tuple[tuple[float, tuple[NoteEvent, ...]], ...]:
    """Group chronologically ordered events that share the same beat onset."""
    groups: list[tuple[float, list[NoteEvent]]] = []
    for event in events:
        if groups and abs(event.onset_beats - groups[-1][0]) <= tolerance:
            groups[-1][1].append(event)
        else:
            groups.append((event.onset_beats, [event]))
    return tuple((onset, tuple(items)) for onset, items in groups)
