"""Pure-geometry association of LilyPond ledger lines to individual noteheads.

LilyPond engraves all ledger lines of a staff-system inside a single
LedgerLineSpanner grob. This module maps each individual ledger segment to
the exact notehead(s) that require it, supporting:
- multiple ledger lines above or below a staff,
- chords (including shared ledgers and displaced second-interval noteheads),
- multiple simultaneous voices on the same staff,
- multi-staff scores (e.g. PianoStaff / StaffGroup), and
- multi-system line breaks.

The geometry works purely on bounding boxes (invariant to Y-up vs Y-down)
so it is unit-tested across platforms without requiring Manim or LilyPond.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from .engraving import LilyPondError


@dataclass(frozen=True)
class BoundingBox:
    """Axis-aligned 2D bounding box."""

    x_min: float
    x_max: float
    y_min: float
    y_max: float

    def __post_init__(self) -> None:
        values = (self.x_min, self.x_max, self.y_min, self.y_max)
        if not all(isfinite(v) for v in values):
            raise LilyPondError(f"Caja geométrica no finita: {self}")
        if self.x_max < self.x_min or self.y_max < self.y_min:
            raise LilyPondError(f"Caja geométrica invertida: {self}")

    @property
    def width(self) -> float:
        return self.x_max - self.x_min

    @property
    def height(self) -> float:
        return self.y_max - self.y_min

    @property
    def cx(self) -> float:
        return 0.5 * (self.x_min + self.x_max)

    @property
    def cy(self) -> float:
        return 0.5 * (self.y_min + self.y_max)

    def vertical_distance_to(self, y: float) -> float:
        if self.y_min <= y <= self.y_max:
            return 0.0
        if y < self.y_min:
            return self.y_min - y
        return y - self.y_max

    def horizontal_distance_to(self, x: float) -> float:
        if self.x_min <= x <= self.x_max:
            return 0.0
        if x < self.x_min:
            return self.x_min - x
        return x - self.x_max


@dataclass(frozen=True)
class StaffRegion:
    """One engraved StaffSymbol instance (one staff within one system)."""

    svg_id: str
    bbox: BoundingBox
    staff: str | None = None
    system: int | None = None
    line_count: int = 5

    def __post_init__(self) -> None:
        if self.line_count < 2:
            raise LilyPondError("Un pentagrama requiere al menos dos líneas")
        if self.bbox.height <= 0:
            raise LilyPondError(f"Pentagrama sin altura: {self.svg_id}")

    @property
    def staff_space(self) -> float:
        return self.bbox.height / (self.line_count - 1)


@dataclass(frozen=True)
class LedgerSegment:
    """One individual horizontal ledger line inside a LedgerLineSpanner."""

    spanner_id: str
    index: int
    bbox: BoundingBox


@dataclass(frozen=True)
class LedgerSpannerGroup:
    """A LilyPond LedgerLineSpanner and its individual ledger-line segments."""

    svg_id: str
    segments: tuple[LedgerSegment, ...]
    staff: str | None = None
    system: int | None = None


@dataclass(frozen=True)
class NoteGraphic:
    """A single engraved notehead with optional musical scoping metadata."""

    musical_id: str
    bbox: BoundingBox
    staff: str | None = None
    voice: str | None = None
    system: int | None = None


@dataclass(frozen=True)
class LedgerAssociation:
    """Complete mapping from noteheads and spanners to staff instances and ledgers."""

    ledgers_by_note: dict[str, tuple[LedgerSegment, ...]]
    staff_by_note: dict[str, StaffRegion]
    staff_by_spanner: dict[str, StaffRegion]
    unassigned_segments: tuple[LedgerSegment, ...]

    def ledgers_for_note(self, musical_id: str) -> tuple[LedgerSegment, ...]:
        if musical_id not in self.ledgers_by_note:
            raise LilyPondError(f"Nota desconocida en asociación de líneas: {musical_id}")
        return self.ledgers_by_note[musical_id]

    def ledgers_for_notes(
        self, musical_ids: Iterable[str]
    ) -> tuple[LedgerSegment, ...]:
        """Deduplicated ledger segments needed by a chord or set of notes."""
        seen: set[tuple[str, int]] = set()
        result: list[LedgerSegment] = []
        for musical_id in musical_ids:
            for segment in self.ledgers_for_note(musical_id):
                key = (segment.spanner_id, segment.index)
                if key not in seen:
                    seen.add(key)
                    result.append(segment)
        return tuple(result)


def _filter_staves(
    staves: tuple[StaffRegion, ...],
    *,
    staff: str | None,
    system: int | None,
    label: str,
) -> tuple[StaffRegion, ...]:
    candidates = tuple(
        region
        for region in staves
        if (staff is None or region.staff == staff)
        and (system is None or region.system == system)
    )
    if not candidates:
        raise LilyPondError(
            f"No existe pentagrama compatible para {label} "
            f"(staff={staff!r}, system={system!r})"
        )
    return candidates


def _resolve_spanner_staff(
    spanner: LedgerSpannerGroup,
    staves: tuple[StaffRegion, ...],
) -> StaffRegion:
    candidates = _filter_staves(
        staves,
        staff=spanner.staff,
        system=spanner.system,
        label=f"LedgerLineSpanner {spanner.svg_id}",
    )
    if len(candidates) == 1 or not spanner.segments:
        return candidates[0]

    def score(region: StaffRegion) -> tuple[float, float]:
        x_margin = region.staff_space
        horiz = sum(
            max(0.0, region.bbox.horizontal_distance_to(seg.bbox.cx) - x_margin)
            for seg in spanner.segments
        ) / len(spanner.segments)
        vert = sum(
            region.bbox.vertical_distance_to(seg.bbox.cy)
            for seg in spanner.segments
        ) / len(spanner.segments)
        return (horiz, vert)

    return min(candidates, key=score)


def _resolve_note_staff(
    note: NoteGraphic,
    staves: tuple[StaffRegion, ...],
) -> StaffRegion:
    candidates = _filter_staves(
        staves,
        staff=note.staff,
        system=note.system,
        label=f"nota {note.musical_id}",
    )
    if len(candidates) == 1:
        return candidates[0]

    def score(region: StaffRegion) -> tuple[float, float]:
        x_margin = region.staff_space
        horiz = max(0.0, region.bbox.horizontal_distance_to(note.bbox.cx) - x_margin)
        vert = region.bbox.vertical_distance_to(note.bbox.cy)
        return (horiz, vert)

    return min(candidates, key=score)


def _match_ledgers_for_note(
    note: NoteGraphic,
    staff: StaffRegion,
    segments: tuple[LedgerSegment, ...],
) -> tuple[LedgerSegment, ...]:
    if not segments:
        return ()

    space = staff.staff_space
    x_tol = 0.05 * space
    y_tol = 0.25 * space
    outer_edge_margin = 0.5 * space

    note_cx = note.bbox.cx
    note_cy = note.bbox.cy

    if note_cy > staff.bbox.y_max + outer_edge_margin:
        matched = [
            seg
            for seg in segments
            if seg.bbox.x_min - x_tol <= note_cx <= seg.bbox.x_max + x_tol
            and staff.bbox.y_max + outer_edge_margin < seg.bbox.cy <= note_cy + y_tol
        ]
        matched.sort(key=lambda seg: seg.bbox.cy - staff.bbox.y_max)
        return tuple(matched)

    if note_cy < staff.bbox.y_min - outer_edge_margin:
        matched = [
            seg
            for seg in segments
            if seg.bbox.x_min - x_tol <= note_cx <= seg.bbox.x_max + x_tol
            and note_cy - y_tol <= seg.bbox.cy < staff.bbox.y_min - outer_edge_margin
        ]
        matched.sort(key=lambda seg: staff.bbox.y_min - seg.bbox.cy)
        return tuple(matched)

    return ()


def associate_ledgers(
    staves: Iterable[StaffRegion],
    spanners: Iterable[LedgerSpannerGroup],
    notes: Iterable[NoteGraphic],
) -> LedgerAssociation:
    """Associate every notehead with its owning staff and exact ledger segments."""
    staff_list = tuple(staves)
    if not staff_list:
        raise LilyPondError("Se requiere al menos un pentagrama para asociar líneas adicionales")
    spanner_list = tuple(spanners)
    note_list = tuple(notes)

    staff_by_spanner: dict[str, StaffRegion] = {}
    segments_by_staff: dict[str, list[LedgerSegment]] = {
        region.svg_id: [] for region in staff_list
    }
    for spanner in spanner_list:
        owner_staff = _resolve_spanner_staff(spanner, staff_list)
        staff_by_spanner[spanner.svg_id] = owner_staff
        segments_by_staff[owner_staff.svg_id].extend(spanner.segments)

    staff_by_note: dict[str, StaffRegion] = {}
    ledgers_by_note: dict[str, tuple[LedgerSegment, ...]] = {}
    claimed: set[tuple[str, int]] = set()

    for note in note_list:
        if note.musical_id in ledgers_by_note:
            raise LilyPondError(f"Nota repetida en asociación de líneas: {note.musical_id}")
        owner_staff = _resolve_note_staff(note, staff_list)
        staff_by_note[note.musical_id] = owner_staff
        matched = _match_ledgers_for_note(
            note, owner_staff, tuple(segments_by_staff[owner_staff.svg_id])
        )
        ledgers_by_note[note.musical_id] = matched
        for seg in matched:
            claimed.add((seg.spanner_id, seg.index))

    unassigned = tuple(
        seg
        for spanner in spanner_list
        for seg in spanner.segments
        if (seg.spanner_id, seg.index) not in claimed
    )
    return LedgerAssociation(
        ledgers_by_note=ledgers_by_note,
        staff_by_note=staff_by_note,
        staff_by_spanner=staff_by_spanner,
        unassigned_segments=unassigned,
    )
