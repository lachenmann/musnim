"""Manim musical score with separately selectable LilyPond graphic layers."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from manim import VGroup

from .engraving import LilyPondError
from .ledger_lines import (
    BoundingBox,
    LedgerAssociation,
    LedgerSegment,
    LedgerSpannerGroup,
    NoteGraphic,
    StaffRegion,
    associate_ledgers,
)
from .score_layers import (
    ScoreGraphic,
    read_score_layers,
    require_score_layer,
    select_score_layers,
)
from .selection import ScoreLayerIndex, ScoreSelection
from .semantic_mobject import SemanticScore
from .semantic_notes import NoteEvent


def _mobject_bbox(mob) -> BoundingBox:
    return BoundingBox(
        x_min=float(mob.get_left()[0]),
        x_max=float(mob.get_right()[0]),
        y_min=float(mob.get_bottom()[1]),
        y_max=float(mob.get_top()[1]),
    )


@dataclass(frozen=True)
class SelectionBundle:
    """Resolved, deduplicated Manim VMobjects belonging to a ScoreSelection."""

    selection: ScoreSelection
    noteheads: tuple = ()
    stems: tuple = ()
    ledgers: tuple = ()
    accidentals: tuple = ()
    dots: tuple = ()
    flags: tuple = ()
    beams: tuple = ()
    ties: tuple = ()
    slurs: tuple = ()
    articulations: tuple = ()
    tuplets: tuple = ()
    dynamics: tuple = ()
    hairpins: tuple = ()
    text_scripts: tuple = ()
    lyrics: tuple = ()

    @property
    def mobjects(self) -> tuple:
        """Deduplicated flat tuple of the original VMobject references."""
        seen: set[int] = set()
        ordered = []
        for group in (
            self.ledgers,
            self.accidentals,
            self.stems,
            self.beams,
            self.flags,
            self.dots,
            self.noteheads,
            self.ties,
            self.slurs,
            self.articulations,
            self.tuplets,
            self.dynamics,
            self.hairpins,
            self.text_scripts,
            self.lyrics,
        ):
            for mob in group:
                key = id(mob)
                if key not in seen:
                    seen.add(key)
                    ordered.append(mob)
        return tuple(ordered)

    def as_vgroup(self) -> VGroup:
        """Return a VGroup referencing the original VMobjects (for bounds / in-place animations)."""
        return VGroup(*self.mobjects)

    def clone(self) -> VGroup:
        """Return an independent deep copy of the bundle without mutating the source score."""
        return VGroup(*(mob.copy() for mob in self.mobjects))


class DrawingScore(SemanticScore):
    """A score whose staves, clefs, meters, ledgers, stems, accidentals, and
    barlines can be animated individually across chords, voices, and systems.

    Each SVG graphical ID resolves to its actual VMobjects, including
    their parent transformations. The entire score remains LilyPond-made.
    """

    def __init__(self, file_name: str | Path, **kwargs):
        self.score_layers = read_score_layers(file_name)
        super().__init__(file_name, **kwargs)

    def _try_resolve_graphic(self, ref: ScoreGraphic):
        graphic_id = ref.svg_id
        group = self.id_to_vgroup_dict.get(graphic_id)
        if group is not None and len(group.get_all_points()) > 0:
            return group

        shape = self._shapes_by_svg_id.get(graphic_id)
        if shape is not None and shape.has_points():
            return shape
        return None

    def _resolve_graphic(self, ref: ScoreGraphic):
        mob = self._try_resolve_graphic(ref)
        if mob is not None:
            return mob
        raise LilyPondError(
            f"Elemento {ref.role} (owner={ref.owner}) sin geometría "
            f"Manim: SVG id={ref.svg_id}. Ejecuta "
            "scripts/inspect_score_drawing.py."
        )

    def layer(
        self,
        role: str,
        *,
        owner: str | None = None,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        subtype: str | None = None,
        rest_id: str | None = None,
        text: str | None = None,
        measure: int | None = None,
    ):
        """Find a single engraved component by its LilyPond metadata."""
        ref = require_score_layer(
            self.score_layers,
            role,
            owner=owner,
            staff=staff,
            voice=voice,
            system=system,
            subtype=subtype,
            rest_id=rest_id,
            text=text,
            measure=measure,
        )
        return self._resolve_graphic(ref)

    def layers(
        self,
        role: str | None = None,
        *,
        owner: str | None = None,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        subtype: str | None = None,
        rest_id: str | None = None,
        text: str | None = None,
        measure: int | None = None,
    ) -> tuple:
        """Find all engraved components matching the given semantic filters."""
        refs = select_score_layers(
            self.score_layers,
            role,
            owner=owner,
            staff=staff,
            voice=voice,
            system=system,
            subtype=subtype,
            rest_id=rest_id,
            text=text,
            measure=measure,
        )
        return tuple(self._resolve_graphic(ref) for ref in refs)

    def _visible_layers(
        self,
        role: str,
        *,
        owner: str | None = None,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        subtype: str | None = None,
        text: str | None = None,
        measure: int | None = None,
    ) -> tuple:
        """Like layers(), skipping empty zero-point SVG wrappers gracefully."""
        refs = select_score_layers(
            self.score_layers,
            role,
            owner=owner,
            staff=staff,
            voice=voice,
            system=system,
            subtype=subtype,
            text=text,
            measure=measure,
        )
        mobs = (self._try_resolve_graphic(ref) for ref in refs)
        return tuple(mob for mob in mobs if mob is not None)

    def systems(self) -> tuple[int, ...]:
        """Return sorted distinct system numbers declared in the SVG."""
        found = {
            part.system for part in self.score_layers if part.system is not None
        }
        found.update(
            ref.system for ref in self.note_refs.values() if ref.system is not None
        )
        return tuple(sorted(found))

    def key_signatures(
        self, *, staff: str | None = None, system: int | None = None
    ) -> tuple:
        """Return engraved KeySignature graphics with visible accidentals.

        C major / A minor emit an empty KeySignature group in LilyPond; those
        zero-point groups are omitted gracefully.
        """
        refs = select_score_layers(
            self.score_layers, "key", staff=staff, system=system
        )
        mobs = (self._try_resolve_graphic(ref) for ref in refs)
        return tuple(mob for mob in mobs if mob is not None)

    def multi_measure_rests(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
    ) -> tuple:
        """Return engraved MultiMeasureRest graphics."""
        return self.layers(
            "multi-measure-rest", staff=staff, voice=voice, system=system
        )

    def rests(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        include_multi_measure: bool = True,
    ) -> tuple:
        """Return engraved Rest (and optionally MultiMeasureRest) graphics."""
        regular = self.layers("rest", staff=staff, voice=voice, system=system)
        if not include_multi_measure:
            return regular
        return regular + self.multi_measure_rests(
            staff=staff, voice=voice, system=system
        )

    def rest_by_id(self, rest_id: str):
        """Return a specific Rest or MultiMeasureRest graphic by its semantic rest ID."""
        matches = select_score_layers(self.score_layers, rest_id=rest_id)
        if len(matches) != 1:
            raise LilyPondError(
                f"Se esperaba exactamente un silencio con id={rest_id!r}; "
                f"encontrados: {len(matches)}"
            )
        return self._resolve_graphic(matches[0])

    def hairpins(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        subtype: str | None = None,
    ) -> tuple:
        """Return engraved crescendo/decrescendo Hairpin graphics."""
        return self.layers(
            "hairpin", staff=staff, voice=voice, system=system, subtype=subtype
        )

    def stem_for_note(self, musical_id: str):
        """Return the stem attached to musical_id (solo or chord), or None for whole notes."""
        refs = select_score_layers(self.score_layers, "stem", owner=musical_id)
        if not refs:
            return None
        if len(refs) > 1:
            raise LilyPondError(
                f"Múltiples plicas asociadas a la nota {musical_id}: "
                f"{[r.svg_id for r in refs]}"
            )
        return self._resolve_graphic(refs[0])

    def _dedup_owned_layers(
        self,
        role: str,
        musical_ids: Iterable[str],
        *,
        subtype: str | None = None,
        skip_empty: bool = False,
    ) -> tuple:
        seen_ids: set[str] = set()
        result = []
        for musical_id in musical_ids:
            for ref in select_score_layers(
                self.score_layers, role, owner=musical_id, subtype=subtype
            ):
                if ref.svg_id not in seen_ids:
                    seen_ids.add(ref.svg_id)
                    mob = (
                        self._try_resolve_graphic(ref)
                        if skip_empty
                        else self._resolve_graphic(ref)
                    )
                    if mob is not None:
                        result.append(mob)
        return tuple(result)

    # --- Layer B (typography & dynamics) public API ---

    def dynamics(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        subtype: str | None = None,
        measure: int | None = None,
    ) -> tuple:
        """Return engraved DynamicText graphics (pp, p, mp, mf, f, ff, sfz, ...)."""
        return self.layers(
            "dynamic",
            staff=staff,
            voice=voice,
            system=system,
            subtype=subtype,
            measure=measure,
        )

    def dynamics_for_notes(
        self, musical_ids: Iterable[str], *, subtype: str | None = None
    ) -> tuple:
        """Return deduplicated DynamicText graphics attached to any of the given notes."""
        return self._dedup_owned_layers("dynamic", musical_ids, subtype=subtype)

    def tuplet_numbers(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
    ) -> tuple:
        """Return engraved TupletNumber graphics (3, 5, ...)."""
        return self._visible_layers(
            "tuplet-number", staff=staff, voice=voice, system=system
        )

    def tuplet_brackets(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
    ) -> tuple:
        """Return visible engraved TupletBracket graphics."""
        return self._visible_layers(
            "tuplet-bracket", staff=staff, voice=voice, system=system
        )

    def tuplets_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated TupletNumber and visible TupletBracket graphics for notes."""
        ids = tuple(musical_ids)
        return (
            self._dedup_owned_layers("tuplet-number", ids, skip_empty=True)
            + self._dedup_owned_layers("tuplet-bracket", ids, skip_empty=True)
        )

    def bar_numbers(
        self, *, system: int | None = None, measure: int | None = None
    ) -> tuple:
        """Return engraved BarNumber graphics (when enabled via \\musnimBarNumbers)."""
        return self._visible_layers(
            "bar-number", system=system, measure=measure
        )

    def tempo_marks(
        self, *, system: int | None = None, measure: int | None = None
    ) -> tuple:
        """Return engraved MetronomeMark graphics (e.g. Largo, quarter = 60)."""
        return self._visible_layers("tempo", system=system, measure=measure)

    def text_scripts(
        self,
        *,
        staff: str | None = None,
        voice: str | None = None,
        system: int | None = None,
        text: str | None = None,
    ) -> tuple:
        """Return engraved TextScript markings (e.g. rit., dolce)."""
        return self._visible_layers(
            "text-script", staff=staff, voice=voice, system=system, text=text
        )

    def text_scripts_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated TextScript markings attached to any of the given notes."""
        return self._dedup_owned_layers("text-script", musical_ids, skip_empty=True)

    def lyrics(
        self,
        *,
        system: int | None = None,
        include_hyphens: bool = False,
    ) -> tuple:
        """Return engraved LyricText (and optionally LyricHyphen) graphics."""
        syllables = self._visible_layers("lyric", system=system)
        if not include_hyphens:
            return syllables
        return syllables + self._visible_layers("lyric-hyphen", system=system)

    def lyrics_for_notes(
        self, musical_ids: Iterable[str], *, include_hyphens: bool = False
    ) -> tuple:
        """Return deduplicated LyricText (and optionally LyricHyphen) graphics for notes."""
        ids = tuple(musical_ids)
        syllables = self._dedup_owned_layers("lyric", ids, skip_empty=True)
        if not include_hyphens:
            return syllables
        return syllables + self._dedup_owned_layers(
            "lyric-hyphen", ids, skip_empty=True
        )

    def stems_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated stems for a chord or simultaneous group of notes."""
        return self._dedup_owned_layers("stem", musical_ids)

    def beams_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated beams connecting any of the given notes."""
        return self._dedup_owned_layers("beam", musical_ids)

    def flags_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated flags for a chord or simultaneous group of notes."""
        return self._dedup_owned_layers("flag", musical_ids)

    def dots_for_note(self, musical_id: str) -> tuple:
        """Return augmentation dot graphic(s) owned by a notehead or rest ID."""
        return self._dedup_owned_layers("dots", (musical_id,))

    def dots_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated augmentation dot graphics for a group of notes/rests."""
        return self._dedup_owned_layers("dots", musical_ids)

    def ties_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated Tie curves attached to any of the given notes."""
        return self._dedup_owned_layers("tie", musical_ids)

    def slurs_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated Slur curves spanning any of the given notes."""
        return self._dedup_owned_layers("slur", musical_ids)

    def articulations_for_note(
        self, musical_id: str, *, subtype: str | None = None
    ) -> tuple:
        """Return Script articulation graphic(s) (staccato, accent, tenuto, fermata) for one note."""
        return self._dedup_owned_layers("articulation", (musical_id,), subtype=subtype)

    def articulations_for_notes(
        self, musical_ids: Iterable[str], *, subtype: str | None = None
    ) -> tuple:
        """Return deduplicated Script articulation graphics for a group of notes."""
        return self._dedup_owned_layers("articulation", musical_ids, subtype=subtype)

    def hairpins_for_notes(
        self, musical_ids: Iterable[str], *, subtype: str | None = None
    ) -> tuple:
        """Return deduplicated Hairpin graphics associated with any of the given notes."""
        return self._dedup_owned_layers("hairpin", musical_ids, subtype=subtype)

    def accidentals_for_note(self, musical_id: str) -> tuple:
        """Return accidental graphic(s) owned by a single notehead."""
        return self._dedup_owned_layers("accidental", (musical_id,))

    def accidentals_for_notes(self, musical_ids: Iterable[str]) -> tuple:
        """Return deduplicated accidental graphics for a group of notes."""
        return self._dedup_owned_layers("accidental", musical_ids)

    def _ledger_segments_by_spanner(self) -> tuple[list[LedgerSpannerGroup], dict[tuple[str, int], object]]:
        spanners: list[LedgerSpannerGroup] = []
        mobjects: dict[tuple[str, int], object] = {}
        for ref in select_score_layers(self.score_layers, "ledger"):
            group = self._try_resolve_graphic(ref)
            if group is None:
                continue
            leaves = tuple(group.family_members_with_points())
            segments: list[LedgerSegment] = []
            for idx, leaf in enumerate(leaves):
                seg = LedgerSegment(
                    spanner_id=ref.svg_id,
                    index=idx,
                    bbox=_mobject_bbox(leaf),
                )
                segments.append(seg)
                mobjects[(ref.svg_id, idx)] = leaf
            spanners.append(
                LedgerSpannerGroup(
                    svg_id=ref.svg_id,
                    segments=tuple(segments),
                    staff=ref.staff,
                    system=ref.system,
                )
            )
        return spanners, mobjects

    def ledger_association(
        self,
        *,
        staff_by_note: Mapping[str, str] | None = None,
    ) -> tuple[LedgerAssociation, dict[tuple[str, int], object]]:
        """Compute exact notehead-to-ledger-line associations across all staves and systems."""
        staves = [
            StaffRegion(
                svg_id=ref.svg_id,
                bbox=_mobject_bbox(self._resolve_graphic(ref)),
                staff=ref.staff,
                system=ref.system,
            )
            for ref in select_score_layers(self.score_layers, "staff")
        ]
        spanners, mobjects = self._ledger_segments_by_spanner()
        notes = []
        for musical_id, ref in self.note_refs.items():
            head = self.note(musical_id)
            staff = ref.staff
            if staff_by_note and musical_id in staff_by_note:
                override_staff = staff_by_note[musical_id]
                if staff and override_staff and staff != override_staff:
                    raise LilyPondError(
                        f"Pentagrama incoherente en {musical_id}: "
                        f"SVG={staff!r}, mapa={override_staff!r}"
                    )
                staff = override_staff
            notes.append(
                NoteGraphic(
                    musical_id=musical_id,
                    bbox=_mobject_bbox(head),
                    staff=staff,
                    voice=ref.voice,
                    system=ref.system,
                )
            )
        return associate_ledgers(staves, spanners, notes), mobjects

    def ledgers_for_note(
        self,
        musical_id: str,
        *,
        staff_by_note: Mapping[str, str] | None = None,
    ) -> tuple:
        """Return individual Manim ledger-line VMobjects for one notehead."""
        assoc, mobjects = self.ledger_association(staff_by_note=staff_by_note)
        return tuple(
            mobjects[(seg.spanner_id, seg.index)]
            for seg in assoc.ledgers_for_note(musical_id)
        )

    def ledgers_for_notes(
        self,
        musical_ids: Iterable[str],
        *,
        staff_by_note: Mapping[str, str] | None = None,
    ) -> tuple:
        """Return deduplicated Manim ledger-line VMobjects for a chord or voice group."""
        assoc, mobjects = self.ledger_association(staff_by_note=staff_by_note)
        return tuple(
            mobjects[(seg.spanner_id, seg.index)]
            for seg in assoc.ledgers_for_notes(musical_ids)
        )

    def select(self, events: Iterable[NoteEvent]) -> ScoreSelection:
        """Create a chainable ScoreSelection bound to this score's SVG layers and refs."""
        return ScoreSelection.from_score(self, events)

    def bundle(
        self,
        selection: ScoreSelection | Iterable[str],
        *,
        include_shared_beams: bool = False,
        include_slurs: bool = True,
        include_ties: bool = True,
        include_articulations: bool = True,
        include_tuplets: bool = True,
        include_dynamics: bool = False,
        include_hairpins: bool = False,
        include_text_scripts: bool = False,
        include_lyrics: bool = False,
        staff_by_note: Mapping[str, str] | None = None,
    ) -> SelectionBundle:
        """Package a ScoreSelection into deduplicated VMobject layers without duplicating submobjects."""
        if isinstance(selection, ScoreSelection):
            sel = selection
            note_ids = sel.ids
        else:
            note_ids = tuple(selection)
            sel = ScoreSelection((), layer_index=ScoreLayerIndex(self.score_layers, self.note_refs))

        if not note_ids:
            return SelectionBundle(selection=sel)

        index = ScoreLayerIndex(self.score_layers, self.note_refs)
        noteheads = tuple(self.note(nid) for nid in note_ids)
        stems = self.stems_for_notes(note_ids)
        ledgers = self.ledgers_for_notes(note_ids, staff_by_note=staff_by_note)
        accidentals = self.accidentals_for_notes(note_ids)
        dots = self.dots_for_notes(note_ids)
        flags = self.flags_for_notes(note_ids)

        beam_refs = index.owned_layers(
            note_ids, role="beam", exclusive=not include_shared_beams
        )
        beams = tuple(
            mob for ref in beam_refs if (mob := self._try_resolve_graphic(ref)) is not None
        )
        ties = self.ties_for_notes(note_ids) if include_ties else ()
        slurs = self.slurs_for_notes(note_ids) if include_slurs else ()
        articulations = (
            self.articulations_for_notes(note_ids) if include_articulations else ()
        )
        tuplets = self.tuplets_for_notes(note_ids) if include_tuplets else ()
        dynamics = self.dynamics_for_notes(note_ids) if include_dynamics else ()
        hairpins = self.hairpins_for_notes(note_ids) if include_hairpins else ()
        text_scripts = (
            self.text_scripts_for_notes(note_ids) if include_text_scripts else ()
        )
        lyrics = self.lyrics_for_notes(note_ids) if include_lyrics else ()

        return SelectionBundle(
            selection=sel,
            noteheads=noteheads,
            stems=stems,
            ledgers=ledgers,
            accidentals=accidentals,
            dots=dots,
            flags=flags,
            beams=beams,
            ties=ties,
            slurs=slurs,
            articulations=articulations,
            tuplets=tuplets,
            dynamics=dynamics,
            hairpins=hairpins,
            text_scripts=text_scripts,
            lyrics=lyrics,
        )
