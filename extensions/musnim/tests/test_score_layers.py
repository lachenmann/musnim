"""Score layer metadata is independent of XML shape-order variations."""
from pathlib import Path

import pytest

from musnim.engraving import LilyPondError
from musnim.score_layers import (
    read_score_layers,
    require_score_layer,
    select_score_layers,
)


def svg(tmp_path, source):
    path = tmp_path / "score.svg"
    path.write_text(source, encoding="utf-8")
    return path


@pytest.mark.parametrize("reverse", [False, True])
def test_resolves_graphic_roles_and_note_stems_by_owner(tmp_path, reverse):
    elements = [
        '<g id="line-group" data-musnim-role="staff"><path d="M0 0L4 0"/></g>',
        '<g id="clef" data-musnim-role="clef"><path d="M0 0L1 2"/></g>',
        '<g id="stem-g" data-musnim-role="stem" data-musnim-owner="g-1">'
        '<path d="M0 0L1 0"/></g>',
        '<g id="stem-c" data-musnim-role="stem" data-musnim-owner="c-1">'
        '<path d="M0 0L1 0"/></g>',
        '<g id="meter" data-musnim-role="meter"><path d="M1 0L1 2"/></g>',
        '<g id="bar" data-musnim-role="barline"><path d="M2 0L2 2"/></g>',
    ]
    if reverse:
        elements.reverse()
    layers = read_score_layers(svg(tmp_path, "<svg>"+"".join(elements)+"</svg>"))
    assert require_score_layer(layers, "staff").svg_id == "line-group"
    assert require_score_layer(layers, "clef").svg_id == "clef"
    assert require_score_layer(layers, "meter").svg_id == "meter"
    assert require_score_layer(layers, "barline").svg_id == "bar"
    assert require_score_layer(layers, "stem", owner="c-1").svg_id == "stem-c"
    assert require_score_layer(layers, "stem", owner="g-1").svg_id == "stem-g"


def test_missing_required_role_raises_explanation(tmp_path):
    layers = read_score_layers(svg(tmp_path, '<svg/>'))
    with pytest.raises(LilyPondError, match="exactamente un"):
        require_score_layer(layers, "staff")


def test_repeated_graphical_id_rejected(tmp_path):
    document = '<svg><g data-musnim-role="clef" id="same"/>' + (
        '<g data-musnim-role="staff" id="same"/></svg>'
    )
    with pytest.raises(LilyPondError, match="duplicado"):
        read_score_layers(svg(tmp_path, document))


def test_duplicate_role_is_ambiguous(tmp_path):
    document = (
        '<svg><g data-musnim-role="staff" id="a"/>'
        '<g data-musnim-role="staff" id="b"/></svg>'
    )
    with pytest.raises(LilyPondError, match="exactamente un"):
        require_score_layer(read_score_layers(svg(tmp_path, document)), "staff")


def test_missing_id_rejected(tmp_path):
    with pytest.raises(LilyPondError, match="sin id"):
        read_score_layers(svg(tmp_path, '<svg><g data-musnim-role="clef"/></svg>'))


def test_drawing_lilypond_file_has_all_expected_markers():
    import re

    root = Path(__file__).resolve().parents[3]
    score = (
        root / "projects" / "ZAR-001" / "score" / "naturmotiv_drawing.ly"
    ).read_text(encoding="utf-8")
    for grob in ("StaffSymbol", "Clef", "TimeSignature", "Stem", "BarLine", "LedgerLineSpanner"):
        assert f"{grob}.output-attributes" in score

    roles = re.findall(r'\(data-musnim-role \. "([^"]+)"\)', score)
    assert sorted(roles) == sorted(
        ["staff", "clef", "meter", "stem", "stem", "stem", "barline", "ledger"]
    )
    owners = re.findall(r'\(data-musnim-owner \. "([^"]+)"\)', score)
    assert owners == ["c-1", "g-1", "c-2"]
    ids = re.findall(r'\(data-musnim-id \. "([^"]+)"\)', score)
    assert ids == ["c-1", "g-1", "c-2"]



def test_initial_grobs_are_tagged_at_staff_creation():
    """Regression: LilyPond 2.26 exported only Stem role in first version."""
    root = Path(__file__).resolve().parents[3]
    source = (
        root / "projects" / "ZAR-001" / "score" / "naturmotiv_drawing.ly"
    ).read_text(encoding="utf-8")
    prefix = source.split(r"\clef treble", 1)[0]
    context = prefix.split(r"\new Staff \with {", 1)[1]
    for grob in ("StaffSymbol", "Clef", "TimeSignature", "BarLine", "LedgerLineSpanner"):
        assert r"\override " + grob + ".output-attributes" in context
    for grob in ("Clef", "TimeSignature", "BarLine"):
        assert r"\once \override " + grob + ".output-attributes" not in source
    # Music-specific noteheads and stems keep their single-event overrides.
    assert source.count(r"\once \override Stem.output-attributes") == 3
    assert source.count(r"\once \override NoteHead.output-attributes") == 3


def test_drawing_score_uses_numeric_four_four():
    """The source must request 4/4 digits instead of common-time C."""
    score = (
        Path(__file__).resolve().parents[3]
        / "projects" / "ZAR-001" / "score" / "naturmotiv_drawing.ly"
    ).read_text(encoding="utf-8")
    assert r"\numericTimeSignature" in score
    assert score.index(r"\numericTimeSignature") < score.index(r"\time 4/4")



def test_ledger_spanner_is_staff_level_and_selectable(tmp_path):
    """LilyPond manages ledger lines by staff; the pilot has one ledger."""
    document = (
        '<svg><g id="draw-ledgers" data-musnim-role="ledger">'
        '<path d="M0 0 L2 0"/></g>'
        '<g id="draw-staff" data-musnim-role="staff">'
        '<path d="M0 1 L7 1"/></g></svg>'
    )
    layers = read_score_layers(svg(tmp_path, document))
    layer = require_score_layer(layers, "ledger")
    assert layer.svg_id == "draw-ledgers"
    assert layer.owner is None


def test_chord_shared_stem_owners_and_multi_staff_system_filters(tmp_path):
    document = (
        '<svg>'
        '<g id="st-rh-1" data-musnim-role="staff" data-musnim-staff="rh" data-musnim-system="1"/>'
        '<g id="st-lh-1" data-musnim-role="staff" data-musnim-staff="lh" data-musnim-system="1"/>'
        '<g id="st-rh-2" data-musnim-role="staff" data-musnim-staff="rh" data-musnim-system="2"/>'
        '<g id="stem-ch" data-musnim-role="stem" data-musnim-owner="s-1,s-2" '
        '   data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>'
        '</svg>'
    )
    layers = read_score_layers(svg(tmp_path, document))
    assert len(select_score_layers(layers, "staff")) == 3
    assert len(select_score_layers(layers, "staff", staff="rh")) == 2
    assert require_score_layer(layers, "staff", staff="rh", system=2).svg_id == "st-rh-2"

    stem = require_score_layer(layers, "stem", owner="s-1")
    assert stem.svg_id == "stem-ch"
    assert stem.owners == ("s-1", "s-2")
    assert require_score_layer(layers, "stem", owner="s-2") == stem
    assert stem.voice == "soprano"
    assert stem.system == 1


def test_invalid_multi_owner_or_system_metadata_rejected(tmp_path):
    with pytest.raises(LilyPondError, match="duplicado"):
        read_score_layers(
            svg(tmp_path, '<svg><g id="x" data-musnim-role="stem" data-musnim-owner="a,a"/></svg>')
        )
    with pytest.raises(LilyPondError, match="vacío"):
        read_score_layers(
            svg(tmp_path, '<svg><g id="x" data-musnim-role="stem" data-musnim-owner="a,,b"/></svg>')
        )
    with pytest.raises(LilyPondError, match="Sistema inválido"):
        read_score_layers(
            svg(tmp_path, '<svg><g id="x" data-musnim-role="staff" data-musnim-system="0"/></svg>')
        )
