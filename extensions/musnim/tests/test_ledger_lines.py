"""Pure-geometry tests for ledger-line association across chords, voices, staves, and systems."""
import pytest

from musnim.engraving import LilyPondError
from musnim.ledger_lines import (
    BoundingBox,
    LedgerSegment,
    LedgerSpannerGroup,
    NoteGraphic,
    StaffRegion,
    associate_ledgers,
)


def make_staff(
    svg_id: str = "staff-1",
    *,
    y_center: float = 0.0,
    space: float = 1.0,
    x_min: float = 0.0,
    x_max: float = 20.0,
    staff: str | None = None,
    system: int | None = None,
) -> StaffRegion:
    half_h = 2.0 * space
    return StaffRegion(
        svg_id=svg_id,
        bbox=BoundingBox(x_min, x_max, y_center - half_h, y_center + half_h),
        staff=staff,
        system=system,
    )


def make_note(
    musical_id: str,
    *,
    x: float,
    y: float,
    width: float = 0.8,
    height: float = 0.7,
    staff: str | None = None,
    voice: str | None = None,
    system: int | None = None,
) -> NoteGraphic:
    return NoteGraphic(
        musical_id=musical_id,
        bbox=BoundingBox(x - width / 2, x + width / 2, y - height / 2, y + height / 2),
        staff=staff,
        voice=voice,
        system=system,
    )


def make_ledger(
    spanner_id: str,
    index: int,
    *,
    x_min: float,
    x_max: float,
    y: float,
    thickness: float = 0.12,
) -> LedgerSegment:
    return LedgerSegment(
        spanner_id=spanner_id,
        index=index,
        bbox=BoundingBox(x_min, x_max, y - thickness / 2, y + thickness / 2),
    )


def test_single_and_multiple_ledgers_above_and_below_ordered_outward():
    # Staff occupies y in [-2, +2], staff_space = 1.0.
    # C4 = -3.0 (1 ledger), A3 = -4.0 (2 ledgers), D4 = -2.5 (space: 0 ledgers)
    # G5 = +2.5 (space: 0 ledgers), A5 = +3.0 (1 ledger), B5 = +3.5 (1 ledger), C6 = +4.0 (2 ledgers)
    staff = make_staff()
    sp = LedgerSpannerGroup(
        svg_id="led-1",
        segments=(
            make_ledger("led-1", 0, x_min=1.3, x_max=2.7, y=-3.0),   # C4
            make_ledger("led-1", 1, x_min=4.3, x_max=5.7, y=-4.0),   # A3 outer
            make_ledger("led-1", 2, x_min=4.3, x_max=5.7, y=-3.0),   # A3 inner
            make_ledger("led-1", 3, x_min=10.3, x_max=11.7, y=3.0),  # A5
            make_ledger("led-1", 4, x_min=13.3, x_max=14.7, y=3.0),  # B5
            make_ledger("led-1", 5, x_min=16.3, x_max=17.7, y=4.0),  # C6 outer
            make_ledger("led-1", 6, x_min=16.3, x_max=17.7, y=3.0),  # C6 inner
        ),
    )
    notes = (
        make_note("c4", x=2.0, y=-3.0),
        make_note("a3", x=5.0, y=-4.0),
        make_note("d4", x=7.0, y=-2.5),
        make_note("g5", x=9.0, y=2.5),
        make_note("a5", x=11.0, y=3.0),
        make_note("b5", x=14.0, y=3.5),
        make_note("c6", x=17.0, y=4.0),
    )
    assoc = associate_ledgers((staff,), (sp,), notes)
    assert [s.index for s in assoc.ledgers_for_note("c4")] == [0]
    # Ordered outward from staff: -3.0 (inner) before -4.0 (outer)
    assert [s.index for s in assoc.ledgers_for_note("a3")] == [2, 1]
    assert assoc.ledgers_for_note("d4") == ()
    assert assoc.ledgers_for_note("g5") == ()
    assert [s.index for s in assoc.ledgers_for_note("a5")] == [3]
    assert [s.index for s in assoc.ledgers_for_note("b5")] == [4]
    # Ordered outward from staff: +3.0 (inner) before +4.0 (outer)
    assert [s.index for s in assoc.ledgers_for_note("c6")] == [6, 5]
    assert assoc.unassigned_segments == ()


def test_chord_shared_ledgers_and_displaced_second_interval():
    staff = make_staff()
    sp = LedgerSpannerGroup(
        svg_id="led-1",
        segments=(
            # Chord 1 at x=3.0: <a'' c'''> shares ledger y=3.0; c''' also needs y=4.0
            make_ledger("led-1", 0, x_min=2.3, x_max=3.7, y=4.0),
            make_ledger("led-1", 1, x_min=2.3, x_max=3.7, y=3.0),
            # Chord 2: displaced 2nd <a'' b''> (x=7.0 and x=7.8) under one wide ledger
            make_ledger("led-1", 2, x_min=6.3, x_max=8.5, y=3.0),
            # Chord 3 at x=12.0: <c' d'> where d' sits in the space and needs no ledger
            make_ledger("led-1", 3, x_min=11.3, x_max=13.5, y=-3.0),
        ),
    )
    notes = (
        make_note("ch1-a5", x=3.0, y=3.0),
        make_note("ch1-c6", x=3.0, y=4.0),
        make_note("ch2-a5", x=7.0, y=3.0),
        make_note("ch2-b5", x=7.8, y=3.5),
        make_note("ch3-c4", x=12.0, y=-3.0),
        make_note("ch3-d4", x=12.8, y=-2.5),
    )
    assoc = associate_ledgers((staff,), (sp,), notes)
    assert [s.index for s in assoc.ledgers_for_note("ch1-a5")] == [1]
    assert [s.index for s in assoc.ledgers_for_note("ch1-c6")] == [1, 0]
    assert [s.index for s in assoc.ledgers_for_notes(("ch1-a5", "ch1-c6"))] == [1, 0]

    assert [s.index for s in assoc.ledgers_for_note("ch2-a5")] == [2]
    assert [s.index for s in assoc.ledgers_for_note("ch2-b5")] == [2]
    assert [s.index for s in assoc.ledgers_for_notes(("ch2-a5", "ch2-b5"))] == [2]

    assert [s.index for s in assoc.ledgers_for_note("ch3-c4")] == [3]
    assert assoc.ledgers_for_note("ch3-d4") == ()
    assert assoc.unassigned_segments == ()


def test_two_voices_opposite_and_same_side_at_same_x():
    staff = make_staff()
    sp = LedgerSpannerGroup(
        svg_id="led-1",
        segments=(
            # Beat 1 (x=4.0): soprano A5 above, alto A3 below
            make_ledger("led-1", 0, x_min=3.3, x_max=4.7, y=3.0),
            make_ledger("led-1", 1, x_min=3.3, x_max=4.7, y=-3.0),
            make_ledger("led-1", 2, x_min=3.3, x_max=4.7, y=-4.0),
            # Beat 2 (x=9.0): soprano C6 and alto A5 both above
            make_ledger("led-1", 3, x_min=8.3, x_max=9.7, y=3.0),
            make_ledger("led-1", 4, x_min=8.3, x_max=9.7, y=4.0),
        ),
    )
    notes = (
        make_note("sop-1", x=4.0, y=3.0, voice="soprano"),
        make_note("alt-1", x=4.0, y=-4.0, voice="alto"),
        make_note("sop-2", x=9.0, y=4.0, voice="soprano"),
        make_note("alt-2", x=9.0, y=3.0, voice="alto"),
    )
    assoc = associate_ledgers((staff,), (sp,), notes)
    assert [s.index for s in assoc.ledgers_for_note("sop-1")] == [0]
    assert [s.index for s in assoc.ledgers_for_note("alt-1")] == [1, 2]
    assert [s.index for s in assoc.ledgers_for_note("sop-2")] == [3, 4]
    assert [s.index for s in assoc.ledgers_for_note("alt-2")] == [3]
    assert [s.index for s in assoc.ledgers_for_notes(("sop-2", "alt-2"))] == [3, 4]
    assert assoc.unassigned_segments == ()


@pytest.mark.parametrize("with_system_tags", [True, False])
def test_multi_staff_and_multi_system_without_crosstalk(with_system_tags):
    # Two systems stacked vertically (system 1 near y=15/5, system 2 near y=-5/-15).
    # In system 1, RH has a low C4 ledger (y=12) and LH has a high E4 ledger (y=8),
    # both at the SAME x=5.0 inside the gap between RH and LH!
    sys1 = 1 if with_system_tags else None
    sys2 = 2 if with_system_tags else None
    staves = (
        make_staff("st-rh-1", y_center=15.0, staff="rh", system=sys1),
        make_staff("st-lh-1", y_center=5.0, staff="lh", system=sys1),
        make_staff("st-rh-2", y_center=-5.0, staff="rh", system=sys2),
        make_staff("st-lh-2", y_center=-15.0, staff="lh", system=sys2),
    )
    spanners = (
        LedgerSpannerGroup(
            "led-rh-1",
            (make_ledger("led-rh-1", 0, x_min=4.3, x_max=5.7, y=12.0),),
            staff="rh",
            system=sys1,
        ),
        LedgerSpannerGroup(
            "led-lh-1",
            (
                make_ledger("led-lh-1", 0, x_min=4.3, x_max=5.7, y=8.0),
                make_ledger("led-lh-1", 1, x_min=4.3, x_max=5.7, y=9.0),
            ),
            staff="lh",
            system=sys1,
        ),
        LedgerSpannerGroup(
            "led-rh-2",
            (make_ledger("led-rh-2", 0, x_min=4.3, x_max=5.7, y=-2.0),),
            staff="rh",
            system=sys2,
        ),
        LedgerSpannerGroup(
            "led-lh-2",
            (make_ledger("led-lh-2", 0, x_min=4.3, x_max=5.7, y=-18.0),),
            staff="lh",
            system=sys2,
        ),
    )
    notes = (
        make_note("rh-s1", x=5.0, y=12.0, staff="rh", system=sys1),
        make_note("lh-s1", x=5.0, y=9.0, staff="lh", system=sys1),
        make_note("rh-s2", x=5.0, y=-2.0, staff="rh", system=sys2),
        make_note("lh-s2", x=5.0, y=-18.0, staff="lh", system=sys2),
    )
    assoc = associate_ledgers(staves, spanners, notes)
    assert [(s.spanner_id, s.index) for s in assoc.ledgers_for_note("rh-s1")] == [
        ("led-rh-1", 0)
    ]
    assert [(s.spanner_id, s.index) for s in assoc.ledgers_for_note("lh-s1")] == [
        ("led-lh-1", 0),
        ("led-lh-1", 1),
    ]
    assert [(s.spanner_id, s.index) for s in assoc.ledgers_for_note("rh-s2")] == [
        ("led-rh-2", 0)
    ]
    assert [(s.spanner_id, s.index) for s in assoc.ledgers_for_note("lh-s2")] == [
        ("led-lh-2", 0)
    ]
    assert assoc.staff_by_note["rh-s1"].svg_id == "st-rh-1"
    assert assoc.staff_by_note["lh-s2"].svg_id == "st-lh-2"
    assert assoc.unassigned_segments == ()


def test_reports_unassigned_ledger_segments_and_rejects_invalid_inputs():
    staff = make_staff()
    orphan = make_ledger("led-1", 0, x_min=15.0, x_max=16.4, y=-3.0)
    assoc = associate_ledgers(
        (staff,),
        (LedgerSpannerGroup("led-1", (orphan,)),),
        (make_note("inside", x=4.0, y=0.0),),
    )
    assert assoc.ledgers_for_note("inside") == ()
    assert assoc.unassigned_segments == (orphan,)

    with pytest.raises(LilyPondError, match="al menos un pentagrama"):
        associate_ledgers((), (), ())

    with pytest.raises(LilyPondError, match="Nota desconocida"):
        assoc.ledgers_for_note("missing")
