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
from pathlib import Path
import re
from typing import Iterable
import xml.etree.ElementTree as ET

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


# ---------------------------------------------------------------------------
# Pure-SVG bounding-box extraction for headless / Manim-free ledger inspection
# ---------------------------------------------------------------------------

_TRANSFORM_RE = re.compile(r"([a-zA-Z]+)\(([^)]*)\)")
_PATH_TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")


def _apply_affine(
    m: tuple[float, float, float, float, float, float], x: float, y: float
) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return (a * x + c * y + e, b * x + d * y + f)


def _mul_affine(
    m1: tuple[float, float, float, float, float, float],
    m2: tuple[float, float, float, float, float, float],
) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * e2 + c1 * f2 + e1,
        b1 * e2 + d1 * f2 + f1,
    )


def _parse_svg_transform(raw: str | None) -> tuple[float, float, float, float, float, float]:
    mat = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not raw:
        return mat
    for op, args_str in _TRANSFORM_RE.findall(raw):
        vals = [float(v) for v in re.split(r"[\s,]+", args_str.strip()) if v]
        op_l = op.lower()
        if op_l == "translate":
            tx = vals[0] if len(vals) >= 1 else 0.0
            ty = vals[1] if len(vals) >= 2 else 0.0
            mat = _mul_affine(mat, (1.0, 0.0, 0.0, 1.0, tx, ty))
        elif op_l == "scale":
            sx = vals[0] if len(vals) >= 1 else 1.0
            sy = vals[1] if len(vals) >= 2 else sx
            mat = _mul_affine(mat, (sx, 0.0, 0.0, sy, 0.0, 0.0))
        elif op_l == "matrix" and len(vals) == 6:
            mat = _mul_affine(mat, tuple(vals))  # type: ignore[arg-type]
    return mat


def _svg_path_points(d: str) -> list[tuple[float, float]]:
    tokens = _PATH_TOKEN_RE.findall(d)
    pts: list[tuple[float, float]] = []
    idx = 0
    cmd = ""
    cx = cy = sx = sy = 0.0
    n = len(tokens)
    while idx < n:
        tok = tokens[idx]
        if tok.isalpha():
            cmd = tok
            idx += 1
            if cmd in ("Z", "z"):
                cx, cy = sx, sy
                continue
        if not cmd:
            break
        rel = cmd.islower()
        u = cmd.upper()
        if u in ("M", "L", "T"):
            x, y = float(tokens[idx]), float(tokens[idx + 1])
            idx += 2
            cx, cy = (cx + x, cy + y) if rel else (x, y)
            if u == "M":
                sx, sy = cx, cy
                cmd = "l" if rel else "L"
            pts.append((cx, cy))
        elif u == "H":
            x = float(tokens[idx])
            idx += 1
            cx = cx + x if rel else x
            pts.append((cx, cy))
        elif u == "V":
            y = float(tokens[idx])
            idx += 1
            cy = cy + y if rel else y
            pts.append((cx, cy))
        elif u == "C":
            vals = [float(tokens[idx + k]) for k in range(6)]
            idx += 6
            for k in (0, 2, 4):
                px = cx + vals[k] if rel else vals[k]
                py = cy + vals[k + 1] if rel else vals[k + 1]
                pts.append((px, py))
            cx = cx + vals[4] if rel else vals[4]
            cy = cy + vals[5] if rel else vals[5]
        elif u in ("S", "Q"):
            vals = [float(tokens[idx + k]) for k in range(4)]
            idx += 4
            for k in (0, 2):
                px = cx + vals[k] if rel else vals[k]
                py = cy + vals[k + 1] if rel else vals[k + 1]
                pts.append((px, py))
            cx = cx + vals[2] if rel else vals[2]
            cy = cy + vals[3] if rel else vals[3]
        elif u == "A":
            vals = [float(tokens[idx + k]) for k in range(7)]
            idx += 7
            cx = cx + vals[5] if rel else vals[5]
            cy = cy + vals[6] if rel else vals[6]
            pts.append((cx, cy))
        else:
            break
    return pts


def _collect_leaf_bboxes(
    element: ET.Element, parent_mat: tuple[float, float, float, float, float, float]
) -> list[BoundingBox]:
    mat = _mul_affine(parent_mat, _parse_svg_transform(element.attrib.get("transform")))
    tag = element.tag.rsplit("}", 1)[-1]
    boxes: list[BoundingBox] = []
    if tag == "line":
        p1 = _apply_affine(
            mat, float(element.attrib.get("x1", 0.0)), float(element.attrib.get("y1", 0.0))
        )
        p2 = _apply_affine(
            mat, float(element.attrib.get("x2", 0.0)), float(element.attrib.get("y2", 0.0))
        )
        boxes.append(
            BoundingBox(
                min(p1[0], p2[0]), max(p1[0], p2[0]), min(p1[1], p2[1]), max(p1[1], p2[1])
            )
        )
    elif tag == "rect":
        x = float(element.attrib.get("x", 0.0))
        y = float(element.attrib.get("y", 0.0))
        w = float(element.attrib.get("width", 0.0))
        h = float(element.attrib.get("height", 0.0))
        corners = [
            _apply_affine(mat, x, y),
            _apply_affine(mat, x + w, y),
            _apply_affine(mat, x, y + h),
            _apply_affine(mat, x + w, y + h),
        ]
        xs = [p[0] for p in corners]
        ys = [p[1] for p in corners]
        boxes.append(BoundingBox(min(xs), max(xs), min(ys), max(ys)))
    elif tag == "path" and element.attrib.get("d"):
        raw_pts = _svg_path_points(element.attrib["d"])
        if raw_pts:
            tpts = [_apply_affine(mat, px, py) for px, py in raw_pts]
            xs = [p[0] for p in tpts]
            ys = [p[1] for p in tpts]
            boxes.append(BoundingBox(min(xs), max(xs), min(ys), max(ys)))
    for child in element:
        boxes.extend(_collect_leaf_bboxes(child, mat))
    return boxes


def _union_bboxes(boxes: Iterable[BoundingBox]) -> BoundingBox | None:
    items = list(boxes)
    if not items:
        return None
    return BoundingBox(
        min(b.x_min for b in items),
        max(b.x_max for b in items),
        min(b.y_min for b in items),
        max(b.y_max for b in items),
    )


def associate_ledgers_from_svg(source: str | Path) -> LedgerAssociation:
    """Compute notehead-to-ledger association directly from a LilyPond SVG (no Manim required)."""
    try:
        root = ET.parse(source).getroot()
    except (ET.ParseError, OSError) as error:
        raise LilyPondError(f"No se puede leer SVG para líneas adicionales: {source}") from error

    staves: list[StaffRegion] = []
    spanners: list[LedgerSpannerGroup] = []
    notes: list[NoteGraphic] = []

    def _walk(el: ET.Element, parent_mat: tuple[float, float, float, float, float, float]) -> None:
        mat = _mul_affine(parent_mat, _parse_svg_transform(el.attrib.get("transform")))
        role = el.attrib.get("data-musnim-role")
        musical_id = el.attrib.get("data-musnim-id")
        svg_id = el.attrib.get("id", "")
        staff = el.attrib.get("data-musnim-staff")
        sys_raw = el.attrib.get("data-musnim-system")
        system = int(sys_raw) if sys_raw and sys_raw.isdigit() else None

        if role == "staff" and svg_id:
            leaves = _collect_leaf_bboxes(el, parent_mat)
            bbox = _union_bboxes(leaves)
            if bbox is not None and bbox.height > 0:
                staves.append(
                    StaffRegion(
                        svg_id=svg_id,
                        bbox=bbox,
                        staff=staff,
                        system=system,
                        line_count=max(2, len(leaves)),
                    )
                )
            return
        if role == "ledger" and svg_id:
            leaves = _collect_leaf_bboxes(el, parent_mat)
            if leaves:
                segments = tuple(
                    LedgerSegment(spanner_id=svg_id, index=i, bbox=b)
                    for i, b in enumerate(leaves)
                )
                spanners.append(
                    LedgerSpannerGroup(
                        svg_id=svg_id,
                        segments=segments,
                        staff=staff,
                        system=system,
                    )
                )
            return
        if musical_id:
            leaves = _collect_leaf_bboxes(el, parent_mat)
            bbox = _union_bboxes(leaves)
            if bbox is not None:
                notes.append(
                    NoteGraphic(
                        musical_id=musical_id,
                        bbox=bbox,
                        staff=staff,
                        system=system,
                    )
                )
            return

        for child in el:
            _walk(child, mat)

    _walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    return associate_ledgers(staves, spanners, notes)
