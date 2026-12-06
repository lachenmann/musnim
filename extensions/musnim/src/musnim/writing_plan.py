"""Pure-Python calligraphic score writing planner with strict deduplication and coverage.

Zero Manim dependency so every frame ordering, chronological/voice/measure
sequencing, ledger outward ordering, shared-layer deduplication, and full-score
coverage check runs deterministically across Linux, macOS, and Windows in CI.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction

from .engraving import LilyPondError
from .ledger_lines import LedgerAssociation, LedgerSegment
from .score_layers import ScoreGraphic
from .selection import ScoreLayerIndex
from .semantic_notes import DynamicEvent, MarkEvent, NoteEvent, RestEvent


# ---------------------------------------------------------------------------
# Role classifications & calligraphic priorities
# ---------------------------------------------------------------------------

FRAME_ROLE_ORDER: dict[str, int] = {
    "staff": 0,
    "brace": 1,
    "bracket": 1,
    "system-bar": 2,
    "clef": 3,
    "key": 4,
    "meter": 5,
    "time_signature": 5,
    "time-signature": 5,
    "tempo": 6,
    "bar-number": 7,
    "barline": 8,
    "span-bar": 8,
}

BARLINE_ROLES: frozenset[str] = frozenset({"barline", "span-bar"})

# Roles rendered with directional stroke creation vs. outline -> fill calligraphy.
STROKE_DRAW_ROLES: frozenset[str] = frozenset({
    "staff",
    "barline",
    "span-bar",
    "system-bar",
    "brace",
    "bracket",
    "ledger",
    "stem",
    "beam",
    "tie",
    "slur",
    "hairpin",
    "tuplet-bracket",
    "lyric-hyphen",
})

CALLIGRAPHIC_DRAW_ROLES: frozenset[str] = frozenset({
    "notehead",
    "clef",
    "key",
    "meter",
    "time_signature",
    "time-signature",
    "accidental",
    "dynamic",
    "tempo",
    "text-script",
    "bar-number",
    "tuplet-number",
    "rest",
    "multi-measure-rest",
    "dots",
    "dot",
    "articulation",
    "flag",
    "lyric",
})

# Calligraphic micro-order within a single musical writing step.
STEP_ROLE_ORDER: tuple[str, ...] = (
    "rest",
    "multi-measure-rest",
    "accidental",
    "ledger",
    "notehead",
    "dots",
    "stem",
    "flag",
    "beam",
    "articulation",
    "tie",
    "slur",
    "hairpin",
    "tuplet-bracket",
    "tuplet-number",
    "text-script",
    "dynamic",
    "lyric",
    "lyric-hyphen",
)

_STAFF_DISPLAY_PRIORITY: dict[str, int] = {
    "rh": 0,
    "treble": 0,
    "upper": 0,
    "right": 0,
    "soprano": 0,
    "lh": 1,
    "bass": 1,
    "lower": 1,
    "left": 1,
}


def draw_style_for_role(role: str) -> str:
    """Return ``'stroke'`` for linear/curved notation elements and ``'calligraphic'`` for filled glyphs."""
    if role in STROKE_DRAW_ROLES:
        return "stroke"
    return "calligraphic"


def _staff_sort_key(staff: str | None) -> tuple[int, str]:
    if not staff:
        return (99, "")
    low = staff.lower()
    return (_STAFF_DISPLAY_PRIORITY.get(low, 50), low)


def _rest_onset_beats(rest: RestEvent) -> Fraction:
    if rest.onset is not None:
        return rest.onset * 4
    return Fraction(rest.onset_beats).limit_denominator(1024)


# ---------------------------------------------------------------------------
# Planned layer & writing step dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlannedLayer:
    """One deduplicated visual unit to be drawn in the frame or a musical step."""

    key: str
    kind: str  # "layer" | "notehead" | "ledger_segment"
    role: str
    svg_id: str
    musical_id: str | None = None
    rest_id: str | None = None
    ledger_index: int | None = None
    system: int | None = None
    staff: str | None = None
    voice: str | None = None
    measure: int | None = None
    draw_style: str = "calligraphic"

    @classmethod
    def from_graphic(cls, ref: ScoreGraphic) -> PlannedLayer:
        return cls(
            key=f"layer:{ref.svg_id}",
            kind="layer",
            role=ref.role,
            svg_id=ref.svg_id,
            rest_id=ref.rest_id,
            system=ref.system,
            staff=ref.staff,
            voice=ref.voice,
            measure=ref.measure,
            draw_style=draw_style_for_role(ref.role),
        )

    @classmethod
    def from_notehead(
        cls,
        musical_id: str,
        svg_id: str,
        *,
        system: int | None = None,
        staff: str | None = None,
        voice: str | None = None,
        measure: int | None = None,
    ) -> PlannedLayer:
        return cls(
            key=f"note:{musical_id}",
            kind="notehead",
            role="notehead",
            svg_id=svg_id,
            musical_id=musical_id,
            system=system,
            staff=staff,
            voice=voice,
            measure=measure,
            draw_style="calligraphic",
        )

    @classmethod
    def from_ledger_segment(
        cls,
        seg: LedgerSegment,
        *,
        system: int | None = None,
        staff: str | None = None,
        measure: int | None = None,
    ) -> PlannedLayer:
        return cls(
            key=f"ledger:{seg.spanner_id}:{seg.index}",
            kind="ledger_segment",
            role="ledger",
            svg_id=seg.spanner_id,
            ledger_index=seg.index,
            system=system,
            staff=staff,
            measure=measure,
            draw_style="stroke",
        )


@dataclass(frozen=True)
class WritingStep:
    """One deterministic musical writing step with deduplicated calligraphic layers."""

    index: int
    beat: Fraction | None
    measure: int | None
    staff: str | None
    voice: str | None
    note_ids: tuple[str, ...] = ()
    rest_ids: tuple[str, ...] = ()
    layers: tuple[PlannedLayer, ...] = ()


@dataclass(frozen=True)
class ScoreWritingPlan:
    """Complete, strictly deduplicated drawing plan for a LilyPond score."""

    order: str
    beam_trigger: str
    barlines_in_frame: bool
    frame_layers: tuple[PlannedLayer, ...]
    steps: tuple[WritingStep, ...]
    unscheduled_layer_ids: tuple[str, ...] = ()

    @property
    def all_scheduled_keys(self) -> tuple[str, ...]:
        """All scheduled layer keys in execution order (guaranteed unique)."""
        keys = [layer.key for layer in self.frame_layers]
        for step in self.steps:
            keys.extend(layer.key for layer in step.layers)
        return tuple(keys)

    @property
    def musical_layers(self) -> tuple[PlannedLayer, ...]:
        """Flat tuple of all musical-step layers (excluding frame layers)."""
        return tuple(layer for step in self.steps for layer in step.layers)

    def frame_by_system(self) -> dict[int, tuple[PlannedLayer, ...]]:
        grouped: dict[int, list[PlannedLayer]] = defaultdict(list)
        for layer in self.frame_layers:
            sys_idx = layer.system if layer.system is not None else 1
            grouped[sys_idx].append(layer)
        return {k: tuple(v) for k, v in sorted(grouped.items())}

    def step_for_beat(self, beat: Fraction) -> WritingStep | None:
        for step in self.steps:
            if step.beat == beat:
                return step
        return None


# ---------------------------------------------------------------------------
# Plan builder
# ---------------------------------------------------------------------------


def _ordered_ledgers_for_note(
    note_id: str,
    ledger_association: LedgerAssociation,
) -> tuple[LedgerSegment, ...]:
    """Order a note's ledger segments strictly from the staff outward."""
    segs = ledger_association.ledgers_for_note(note_id)
    if len(segs) <= 1:
        return segs
    staff_region = ledger_association.staff_by_note.get(note_id)
    if staff_region is None:
        return segs
    return tuple(
        sorted(
            segs,
            key=lambda s: (
                staff_region.bbox.vertical_distance_to(s.bbox.cy),
                s.bbox.cx,
                s.index,
            ),
        )
    )


def build_score_writing_plan(
    layer_index: ScoreLayerIndex,
    events: Iterable[NoteEvent],
    *,
    rests: Iterable[RestEvent] = (),
    dynamics: Iterable[DynamicEvent] = (),
    marks: Iterable[MarkEvent] = (),
    ledger_association: LedgerAssociation | None = None,
    order: str = "chronological",
    beam_trigger: str = "first",
    barlines_in_frame: bool = True,
    measure_range: tuple[int, int] | None = None,
    empty_svg_ids: Iterable[str] = (),
) -> ScoreWritingPlan:
    """Build a deterministic, strictly deduplicated ``ScoreWritingPlan``.

    Parameters
    ----------
    layer_index:
        Pure-Python ``ScoreLayerIndex`` extracted from the score SVG.
    events:
        ``NoteEvent`` stream from the score event manifest.
    rests:
        Optional ``RestEvent`` stream for synchronizing rests chronologically.
    dynamics, marks:
        Optional manifest metadata (retained for signature symmetry and future filters).
    ledger_association:
        Optional ``LedgerAssociation`` (from ``DrawingScore.ledger_association()`` or
        ``associate_ledgers(...)``) to decompose ``ledger`` spanners into individual
        outward-ordered segments per note. When omitted, ledger spanners are scheduled
        at spanner granularity on their first note in the matching ``(system, staff)``.
    order:
        ``'chronological'`` (default), ``'by_voice'``, or ``'by_measure'``.
    beam_trigger:
        ``'first'`` (draw a shared Beam on its first appearing note, default) or
        ``'last'`` (draw a shared Beam once all of its owned notes have appeared).
    barlines_in_frame:
        If ``True`` (default), barlines and span-bars are scheduled in ``frame_layers``;
        if ``False``, measure-tagged barlines are deferred to the end of their measure.
    measure_range:
        Optional inclusive ``(start_measure, end_measure)`` restricting musical steps.
    empty_svg_ids:
        Optional SVG IDs known to have zero drawable points (e.g. C-major KeySignature)
        excluded from scheduling and coverage verification.
    """
    del dynamics, marks  # SVG layers already carry dynamic/tempo/text-script ownership.

    order_norm = order.lower().strip()
    if order_norm not in {"chronological", "by_voice", "by_measure"}:
        raise LilyPondError(
            f"Orden de escritura inválido: {order!r} "
            "(usa 'chronological', 'by_voice' o 'by_measure')"
        )
    beam_norm = beam_trigger.lower().strip()
    if beam_norm not in {"first", "last"}:
        raise LilyPondError(
            f"beam_trigger inválido: {beam_trigger!r} (usa 'first' o 'last')"
        )

    empty_ids = set(empty_svg_ids)
    all_events = tuple(events)
    all_rests = tuple(rests)

    if measure_range is not None:
        m_start, m_end = measure_range
        if m_start < 1 or m_end < m_start:
            raise LilyPondError(f"Rango de compases inválido: {measure_range}")
        selected_events = tuple(
            e for e in all_events
            if e.measure is not None and m_start <= e.measure <= m_end
        )
        selected_rests = tuple(
            r for r in all_rests
            if r.measure is not None and m_start <= r.measure <= m_end
        )
    else:
        selected_events = all_events
        selected_rests = all_rests

    # Active SVG layers excluding zero-point wrappers.
    active_graphics = tuple(
        ref for ref in layer_index.layers if ref.svg_id not in empty_ids
    )

    scheduled_keys: set[str] = set()

    def _claim(layer: PlannedLayer) -> PlannedLayer | None:
        if layer.key in scheduled_keys:
            return None
        scheduled_keys.add(layer.key)
        return layer

    # --- 1. Structural frame layers ---
    frame_candidates: list[ScoreGraphic] = []
    deferred_barlines_by_measure: dict[int, list[ScoreGraphic]] = defaultdict(list)

    for ref in active_graphics:
        if ref.role not in FRAME_ROLE_ORDER:
            continue
        if (
            not barlines_in_frame
            and ref.role in BARLINE_ROLES
            and ref.measure is not None
        ):
            deferred_barlines_by_measure[ref.measure].append(ref)
        else:
            frame_candidates.append(ref)

    frame_candidates.sort(
        key=lambda r: (
            r.system if r.system is not None else 0,
            FRAME_ROLE_ORDER[r.role],
            _staff_sort_key(r.staff),
            r.measure if r.measure is not None else 0,
            r.svg_id,
        )
    )
    frame_layers: list[PlannedLayer] = []
    for ref in frame_candidates:
        pl = _claim(PlannedLayer.from_graphic(ref))
        if pl is not None:
            frame_layers.append(pl)

    # --- 2. Index musical graphics for O(1) lookup during step construction ---
    rest_layers_by_rest_id: dict[str, list[ScoreGraphic]] = defaultdict(list)
    owned_layers_by_owner_and_role: dict[tuple[str, str], list[ScoreGraphic]] = defaultdict(list)
    beam_layers: dict[str, ScoreGraphic] = {}
    unowned_musical_layers: list[ScoreGraphic] = []
    ledger_spanners_by_sys_staff: dict[tuple[int | None, str | None], list[ScoreGraphic]] = defaultdict(list)

    for ref in active_graphics:
        if ref.role in FRAME_ROLE_ORDER:
            continue
        if ref.role == "ledger":
            if ledger_association is None:
                ledger_spanners_by_sys_staff[(ref.system, ref.staff)].append(ref)
            continue
        if ref.role in {"rest", "multi-measure-rest"} and ref.rest_id:
            rest_layers_by_rest_id[ref.rest_id].append(ref)
            continue
        if ref.owners:
            for owner_id in ref.owners:
                owned_layers_by_owner_and_role[(owner_id, ref.role)].append(ref)
            if ref.role == "beam":
                beam_layers[ref.svg_id] = ref
        else:
            unowned_musical_layers.append(ref)

    # --- 3. Partition events & rests into ordered buckets according to `order` ---
    @dataclass
    class _Bucket:
        beat: Fraction | None
        measure: int | None
        staff: str | None
        voice: str | None
        notes: list[NoteEvent]
        rests: list[RestEvent]

    buckets: list[_Bucket] = []

    if order_norm == "chronological":
        notes_by_beat: dict[Fraction, list[NoteEvent]] = defaultdict(list)
        rests_by_beat: dict[Fraction, list[RestEvent]] = defaultdict(list)
        for ev in selected_events:
            notes_by_beat[ev.onset_exact_beats].append(ev)
        for rest in selected_rests:
            rests_by_beat[_rest_onset_beats(rest)].append(rest)
        for beat in sorted(set(notes_by_beat) | set(rests_by_beat)):
            ns = sorted(
                notes_by_beat.get(beat, ()),
                key=lambda e: (_staff_sort_key(e.staff), e.voice or "", e.id),
            )
            rs = sorted(
                rests_by_beat.get(beat, ()),
                key=lambda r: (_staff_sort_key(r.staff), r.voice or "", r.id),
            )
            measure = next(
                (x.measure for x in (*ns, *rs) if x.measure is not None), None
            )
            staves = {x.staff for x in (*ns, *rs) if x.staff is not None}
            voices = {x.voice for x in (*ns, *rs) if x.voice is not None}
            buckets.append(
                _Bucket(
                    beat=beat,
                    measure=measure,
                    staff=next(iter(staves)) if len(staves) == 1 else None,
                    voice=next(iter(voices)) if len(voices) == 1 else None,
                    notes=ns,
                    rests=rs,
                )
            )

    elif order_norm == "by_voice":
        voice_keys_set: set[tuple[str | None, str | None]] = set()
        for ev in selected_events:
            voice_keys_set.add((ev.staff, ev.voice))
        for r in selected_rests:
            voice_keys_set.add((r.staff, r.voice))
        ordered_voices = sorted(
            voice_keys_set,
            key=lambda sv: (_staff_sort_key(sv[0]), sv[1] or ""),
        )
        for staff_k, voice_k in ordered_voices:
            v_notes = [
                e for e in selected_events if e.staff == staff_k and e.voice == voice_k
            ]
            v_rests = [
                r for r in selected_rests if r.staff == staff_k and r.voice == voice_k
            ]
            notes_by_beat = defaultdict(list)
            rests_by_beat = defaultdict(list)
            for ev in v_notes:
                notes_by_beat[ev.onset_exact_beats].append(ev)
            for r in v_rests:
                rests_by_beat[_rest_onset_beats(r)].append(r)
            for beat in sorted(set(notes_by_beat) | set(rests_by_beat)):
                ns = sorted(notes_by_beat.get(beat, ()), key=lambda e: e.id)
                rs = sorted(rests_by_beat.get(beat, ()), key=lambda r: r.id)
                measure = next(
                    (x.measure for x in (*ns, *rs) if x.measure is not None), None
                )
                buckets.append(
                    _Bucket(
                        beat=beat,
                        measure=measure,
                        staff=staff_k,
                        voice=voice_k,
                        notes=ns,
                        rests=rs,
                    )
                )

    else:  # order_norm == "by_measure"
        notes_by_m: dict[int, list[NoteEvent]] = defaultdict(list)
        rests_by_m: dict[int, list[RestEvent]] = defaultdict(list)
        for ev in selected_events:
            notes_by_m[ev.measure if ev.measure is not None else 1].append(ev)
        for r in selected_rests:
            rests_by_m[r.measure if r.measure is not None else 1].append(r)
        for m in sorted(set(notes_by_m) | set(rests_by_m)):
            ns = sorted(
                notes_by_m.get(m, ()),
                key=lambda e: (e.onset_exact_beats, _staff_sort_key(e.staff), e.voice or "", e.id),
            )
            rs = sorted(
                rests_by_m.get(m, ()),
                key=lambda r: (_rest_onset_beats(r), _staff_sort_key(r.staff), r.voice or "", r.id),
            )
            beat = min(
                [*(e.onset_exact_beats for e in ns), *(_rest_onset_beats(r) for r in rs)],
                default=None,
            )
            buckets.append(
                _Bucket(
                    beat=beat,
                    measure=m,
                    staff=None,
                    voice=None,
                    notes=ns,
                    rests=rs,
                )
            )

    # Track last bucket index per measure for deferred barlines (when barlines_in_frame=False).
    last_bucket_for_measure: dict[int, int] = {}
    first_bucket_for_measure: dict[int, int] = {}
    for b_idx, bucket in enumerate(buckets):
        if bucket.measure is not None:
            first_bucket_for_measure.setdefault(bucket.measure, b_idx)
            last_bucket_for_measure[bucket.measure] = b_idx

    # Pre-assign unowned musical layers to the most appropriate bucket so nothing is lost.
    extra_layers_by_bucket: dict[int, list[ScoreGraphic]] = defaultdict(list)
    if buckets:
        for ref in unowned_musical_layers:
            if ref.measure is not None and ref.measure in first_bucket_for_measure:
                target_idx = first_bucket_for_measure[ref.measure]
            elif ref.system is not None:
                target_idx = next(
                    (
                        i
                        for i, b in enumerate(buckets)
                        if any(
                            layer_index.system_of(e.id) == ref.system
                            for e in b.notes
                        )
                    ),
                    0,
                )
            else:
                target_idx = 0
            extra_layers_by_bucket[target_idx].append(ref)

    # --- 4. Materialize calligraphic layers per step ---
    seen_note_ids: set[str] = set()
    included_note_ids: set[str] = {e.id for e in selected_events}
    steps: list[WritingStep] = []

    for b_idx, bucket in enumerate(buckets):
        step_layers: list[PlannedLayer] = []
        note_ids = tuple(e.id for e in bucket.notes)
        rest_ids = tuple(r.id for r in bucket.rests)
        seen_note_ids.update(note_ids)

        def _append_layer(pl: PlannedLayer | None) -> None:
            if pl is not None:
                step_layers.append(pl)

        # (a) Rests & multi-measure rests + dots owned by those rests
        for r in bucket.rests:
            for ref in rest_layers_by_rest_id.get(r.id, ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))
            for ref in owned_layers_by_owner_and_role.get((r.id, "dots"), ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (b) Accidentals
        for ev in bucket.notes:
            for ref in owned_layers_by_owner_and_role.get((ev.id, "accidental"), ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (c) Ledger lines (ordered strictly from the staff outward!)
        if ledger_association is not None:
            for ev in bucket.notes:
                sys_idx = layer_index.system_of(ev.id)
                for seg in _ordered_ledgers_for_note(ev.id, ledger_association):
                    _append_layer(
                        _claim(
                            PlannedLayer.from_ledger_segment(
                                seg,
                                system=sys_idx,
                                staff=ev.staff,
                                measure=ev.measure,
                            )
                        )
                    )
        else:
            for ev in bucket.notes:
                sys_idx = layer_index.system_of(ev.id)
                for ref in ledger_spanners_by_sys_staff.get((sys_idx, ev.staff), ()):
                    _append_layer(_claim(PlannedLayer.from_graphic(ref)))
                for ref in ledger_spanners_by_sys_staff.get((None, None), ()):
                    _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (d) Noteheads
        for ev in bucket.notes:
            note_ref = layer_index.note_refs.get(ev.id)
            if note_ref is None:
                continue
            _append_layer(
                _claim(
                    PlannedLayer.from_notehead(
                        ev.id,
                        note_ref.svg_id,
                        system=note_ref.system,
                        staff=ev.staff or note_ref.staff,
                        voice=ev.voice or note_ref.voice,
                        measure=ev.measure,
                    )
                )
            )

        # (e) Dots (note-owned)
        for ev in bucket.notes:
            for ref in owned_layers_by_owner_and_role.get((ev.id, "dots"), ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (f) Stems
        for ev in bucket.notes:
            for ref in owned_layers_by_owner_and_role.get((ev.id, "stem"), ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (g) Flags
        for ev in bucket.notes:
            for ref in owned_layers_by_owner_and_role.get((ev.id, "flag"), ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (h) Beams (deduplicated; triggered on first or last appearing owner)
        for ev in bucket.notes:
            for ref in owned_layers_by_owner_and_role.get((ev.id, "beam"), ()):
                if beam_norm == "first":
                    _append_layer(_claim(PlannedLayer.from_graphic(ref)))
                else:
                    relevant_owners = [
                        o for o in ref.owners if o in included_note_ids
                    ]
                    if all(o in seen_note_ids for o in relevant_owners):
                        _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # (i) Articulations, ties, slurs, hairpins, tuplets, text-scripts, dynamics, lyrics
        for role in (
            "articulation",
            "tie",
            "slur",
            "hairpin",
            "tuplet-bracket",
            "tuplet-number",
            "text-script",
            "dynamic",
            "lyric",
            "lyric-hyphen",
        ):
            for ev in bucket.notes:
                for ref in owned_layers_by_owner_and_role.get((ev.id, role), ()):
                    _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # Any unowned musical layers attached to this bucket
        for ref in extra_layers_by_bucket.get(b_idx, ()):
            _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        # Deferred barlines closing this measure when barlines_in_frame=False
        if (
            not barlines_in_frame
            and bucket.measure is not None
            and last_bucket_for_measure.get(bucket.measure) == b_idx
        ):
            for ref in deferred_barlines_by_measure.get(bucket.measure, ()):
                _append_layer(_claim(PlannedLayer.from_graphic(ref)))

        if step_layers or note_ids or rest_ids:
            steps.append(
                WritingStep(
                    index=len(steps),
                    beat=bucket.beat,
                    measure=bucket.measure,
                    staff=bucket.staff,
                    voice=bucket.voice,
                    note_ids=note_ids,
                    rest_ids=rest_ids,
                    layers=tuple(step_layers),
                )
            )

    # --- 5. Full coverage verification ---
    unscheduled: list[str] = []
    if measure_range is None:
        for ref in active_graphics:
            if ref.role == "ledger" and ledger_association is not None:
                continue
            key = f"layer:{ref.svg_id}"
            if key not in scheduled_keys:
                unscheduled.append(ref.svg_id)
        if ledger_association is not None:
            for segs in ledger_association.ledgers_by_note.values():
                for seg in segs:
                    key = f"ledger:{seg.spanner_id}:{seg.index}"
                    if key not in scheduled_keys:
                        unscheduled.append(key)
            for seg in ledger_association.unassigned_segments:
                key = f"ledger:{seg.spanner_id}:{seg.index}"
                if key not in scheduled_keys:
                    unscheduled.append(key)
        for musical_id in layer_index.note_refs:
            key = f"note:{musical_id}"
            if key not in scheduled_keys:
                unscheduled.append(musical_id)
    else:
        for ev in selected_events:
            if ev.id in layer_index.note_refs and f"note:{ev.id}" not in scheduled_keys:
                unscheduled.append(ev.id)

    # Deduplicate unscheduled preserving order
    unscheduled_dedup = tuple(dict.fromkeys(unscheduled))

    return ScoreWritingPlan(
        order=order_norm,
        beam_trigger=beam_norm,
        barlines_in_frame=barlines_in_frame,
        frame_layers=tuple(frame_layers),
        steps=tuple(steps),
        unscheduled_layer_ids=unscheduled_dedup,
    )
