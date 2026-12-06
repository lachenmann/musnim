"""Unit tests for Layer A notation vocabulary, auto-extracted v0.3 manifests, and tied audio."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import wave

import numpy as np
import pytest

from musnim.engraving import EngravingArtifacts, LilyPondError, LilyPondRenderer
from musnim.note_event_audio import (
    make_note_schedule,
    resolve_tied_audio_spans,
    synthesize_scheduled_notes,
)
from musnim.ratios import pitch_to_ratio
from musnim.score_layers import (
    read_score_layers,
    require_score_layer,
    select_score_layers,
)
from musnim.semantic_notes import (
    NoteEvent,
    matched_svg_notes,
    read_note_events,
    read_rest_events,
)


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def test_layer_a_all_grobs_roles_owners_subtypes_and_rest_ids(tmp_path):
    svg = _write(
        tmp_path,
        "layer_a.svg",
        """<svg xmlns="http://www.w3.org/2000/svg">
          <g id="key-rh-1" data-musnim-role="key" data-musnim-staff="rh" data-musnim-system="1"/>
          <g id="key-lh-2" data-musnim-role="key" data-musnim-staff="lh" data-musnim-system="1"/>
          <g id="rest-r-1" data-musnim-role="rest" data-musnim-rest-id="r-1" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="mmr-mmr-2" data-musnim-role="multi-measure-rest" data-musnim-rest-id="mmr-2" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="beam-1" data-musnim-role="beam" data-musnim-owner="motivo-sol,n-2,n-3" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="flag-1" data-musnim-role="flag" data-musnim-owner="n-5" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="dots-1" data-musnim-role="dots" data-musnim-owner="n-4" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="dots-r" data-musnim-role="dots" data-musnim-owner="r-1" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="tie-1" data-musnim-role="tie" data-musnim-owner="n-4,n-5" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="slur-1" data-musnim-role="slur" data-musnim-owner="motivo-sol,n-2,n-3,n-4" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="art-1" data-musnim-role="articulation" data-musnim-owner="n-5" data-musnim-subtype="staccato" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="art-2" data-musnim-role="articulation" data-musnim-owner="motivo-sol" data-musnim-subtype="accent" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="art-3" data-musnim-role="articulation" data-musnim-owner="n-2" data-musnim-subtype="tenuto" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="art-4" data-musnim-role="articulation" data-musnim-owner="n-3" data-musnim-subtype="fermata" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="hp-1" data-musnim-role="hairpin" data-musnim-owner="motivo-sol,n-2,n-3" data-musnim-subtype="crescendo" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
          <g id="hp-2" data-musnim-role="hairpin" data-musnim-owner="n-4,n-5" data-musnim-subtype="decrescendo" data-musnim-staff="rh" data-musnim-voice="soprano" data-musnim-system="1"/>
        </svg>""",
    )
    layers = read_score_layers(svg)
    assert len(select_score_layers(layers, "key")) == 2
    assert require_score_layer(layers, "key", staff="rh", system=1).svg_id == "key-rh-1"
    assert require_score_layer(layers, "rest", rest_id="r-1").svg_id == "rest-r-1"
    assert require_score_layer(layers, "multi-measure-rest", rest_id="mmr-2").svg_id == "mmr-mmr-2"

    beam = require_score_layer(layers, "beam", owner="motivo-sol")
    assert beam.owners == ("motivo-sol", "n-2", "n-3")
    assert require_score_layer(layers, "beam", owner="n-3") == beam

    assert require_score_layer(layers, "flag", owner="n-5").svg_id == "flag-1"
    assert require_score_layer(layers, "dots", owner="n-4").svg_id == "dots-1"
    assert require_score_layer(layers, "dots", owner="r-1").svg_id == "dots-r"
    assert require_score_layer(layers, "tie", owner="n-4").owners == ("n-4", "n-5")
    assert require_score_layer(layers, "tie", owner="n-5").svg_id == "tie-1"
    assert require_score_layer(layers, "slur", owner="n-2").svg_id == "slur-1"

    assert len(select_score_layers(layers, "articulation")) == 4
    for sub, owner in (
        ("staccato", "n-5"),
        ("accent", "motivo-sol"),
        ("tenuto", "n-2"),
        ("fermata", "n-3"),
    ):
        art = require_score_layer(layers, "articulation", subtype=sub)
        assert art.owners == (owner,)

    assert require_score_layer(layers, "hairpin", subtype="crescendo").svg_id == "hp-1"
    assert require_score_layer(layers, "hairpin", subtype="decrescendo", owner="n-5").svg_id == "hp-2"


def test_layer_a_rejects_empty_subtype_or_rest_id(tmp_path):
    with pytest.raises(LilyPondError, match="data-musnim-subtype"):
        read_score_layers(
            _write(tmp_path, "bad_sub.svg", '<svg><g id="a" data-musnim-role="articulation" data-musnim-subtype=" "/></svg>')
        )
    with pytest.raises(LilyPondError, match="data-musnim-rest-id"):
        read_score_layers(
            _write(tmp_path, "bad_rest.svg", '<svg><g id="r" data-musnim-role="rest" data-musnim-rest-id=""/></svg>')
        )


def test_v03_auto_manifest_exact_fractions_aliases_ties_and_rests(tmp_path):
    manifest = _write(
        tmp_path,
        "auto.events.json",
        json.dumps(
            {
                "schema": "musnim.note-events.v0.3",
                "generator": "musnim.ily",
                "beat_unit": "quarter",
                "events": [
                    {
                        "id": "motivo-do",
                        "pitch": "C4",
                        "onset": "1/16",
                        "duration": "1/16",
                        "measure": 1,
                        "staff": "rh",
                        "voice": "soprano",
                        "chord_id": None,
                        "tie_from": None,
                        "is_tied_continuation": False,
                    },
                    {
                        "id": "n-2",
                        "pitch": "D4",
                        "onset": "1/8",
                        "duration": "3/8",
                        "onset_beats": 0.5,
                        "duration_beats": 1.5,
                        "measure": 1,
                        "staff": "rh",
                        "voice": "soprano",
                        "chord_id": None,
                        "tie_from": None,
                        "is_tied_continuation": False,
                    },
                    {
                        "id": "n-3",
                        "pitch": "D4",
                        "onset": "1/2",
                        "duration": "1/4",
                        "onset_beats": 2.0,
                        "duration_beats": 1.0,
                        "measure": 1,
                        "staff": "rh",
                        "voice": "soprano",
                        "chord_id": None,
                        "tie_from": "n-2",
                        "is_tied_continuation": True,
                    },
                ],
                "rests": [
                    {
                        "id": "r-1",
                        "kind": "rest",
                        "onset": "0/1",
                        "duration": "1/16",
                        "measure": 1,
                        "staff": "rh",
                        "voice": "soprano",
                    },
                    {
                        "id": "mmr-2",
                        "kind": "multi-measure-rest",
                        "onset": "1/1",
                        "duration": "1/1",
                        "measure": 2,
                        "staff": "rh",
                        "voice": "soprano",
                    },
                ],
            }
        ),
    )
    svg = _write(
        tmp_path,
        "auto.svg",
        '<svg>'
        '<g id="note-n-3" data-musnim-id="n-3" data-musnim-staff="rh" data-musnim-voice="soprano"/>'
        '<g id="note-motivo-do" data-musnim-id="motivo-do" data-musnim-staff="rh" data-musnim-voice="soprano"/>'
        '<g id="note-n-2" data-musnim-id="n-2" data-musnim-staff="rh" data-musnim-voice="soprano"/>'
        '</svg>',
    )
    matched = matched_svg_notes(svg, manifest)
    assert [e.id for e, _ in matched] == ["motivo-do", "n-2", "n-3"]
    e0, e1, e2 = [e for e, _ in matched]
    assert e0.onset == Fraction(1, 16)
    assert e0.onset_exact_beats == Fraction(1, 4)
    assert e0.onset_beats == pytest.approx(0.25)
    assert e1.duration == Fraction(3, 8)
    assert e1.duration_exact_beats == Fraction(3, 2)
    assert e2.tie_from == "n-2"
    assert e2.is_tied_continuation is True
    assert e2.measure == 1

    rests = read_rest_events(manifest)
    assert [(r.id, r.kind, r.onset, r.duration, r.measure) for r in rests] == [
        ("r-1", "rest", Fraction(0, 1), Fraction(1, 16), 1),
        ("mmr-2", "multi-measure-rest", Fraction(1, 1), Fraction(1, 1), 2),
    ]


def test_v03_manifest_rejects_broken_ties_and_legacy_rests_default_empty(tmp_path):
    legacy = _write(
        tmp_path,
        "legacy.json",
        json.dumps({"events": [{"id": "c-1", "pitch": "C4", "onset_beats": 0, "duration_beats": 1}]}),
    )
    assert read_rest_events(legacy) == ()

    bad_tie = _write(
        tmp_path,
        "bad_tie.json",
        json.dumps(
            {
                "events": [
                    {
                        "id": "n-1",
                        "pitch": "C4",
                        "onset_beats": 0,
                        "duration_beats": 1,
                        "tie_from": "missing",
                        "is_tied_continuation": True,
                    }
                ]
            }
        ),
    )
    with pytest.raises(LilyPondError, match="nota origen inexistente"):
        read_note_events(bad_tie)

    incoherent_tie = _write(
        tmp_path,
        "incoherent_tie.json",
        json.dumps(
            {
                "events": [
                    {"id": "n-1", "pitch": "C4", "onset_beats": 0, "duration_beats": 1},
                    {
                        "id": "n-2",
                        "pitch": "C4",
                        "onset_beats": 1,
                        "duration_beats": 1,
                        "tie_from": "n-1",
                        "is_tied_continuation": False,
                    },
                ]
            }
        ),
    )
    with pytest.raises(LilyPondError, match="Ligadura incoherente"):
        read_note_events(incoherent_tie)


def test_tied_notes_sustain_continuously_without_reattack(tmp_path):
    # Three-note tie chain in monophonic mode: C4 (0..1) ~ C4 (1..2) ~ C4 (2..3)
    tied_events = (
        NoteEvent("n-1", "C4", 0.0, 1.0, onset=Fraction(0, 4), duration=Fraction(1, 4)),
        NoteEvent(
            "n-2", "C4", 1.0, 1.0,
            onset=Fraction(1, 4), duration=Fraction(1, 4),
            tie_from="n-1", is_tied_continuation=True,
        ),
        NoteEvent(
            "n-3", "C4", 2.0, 1.0,
            onset=Fraction(2, 4), duration=Fraction(1, 4),
            tie_from="n-2", is_tied_continuation=True,
        ),
    )
    tied_sched = make_note_schedule(
        tied_events, lead_in_seconds=0.0, seconds_per_beat=1.0, tuning="just"
    )
    spans = resolve_tied_audio_spans(tied_sched)
    assert len(spans) == 1
    assert spans[0].origin_id == "n-1"
    assert spans[0].note_ids == ("n-1", "n-2", "n-3")
    assert spans[0].start_seconds == pytest.approx(0.0)
    assert spans[0].end_seconds == pytest.approx(3.0)

    # Compare actual PCM energy at the 1.0 s boundary: tied sustains smoothly,
    # untied dips to ~0 because of the release/attack envelope.
    untied_events = (
        NoteEvent("u-1", "C4", 0.0, 1.0),
        NoteEvent("u-2", "C4", 1.0, 1.0),
        NoteEvent("u-3", "C4", 2.0, 1.0),
    )
    untied_sched = make_note_schedule(
        untied_events, lead_in_seconds=0.0, seconds_per_beat=1.0, tuning="just"
    )
    sr = 16000
    tied_wav = synthesize_scheduled_notes(
        tmp_path / "tied.wav", tied_sched, sample_rate=sr, include_low_c_intro=False
    )
    untied_wav = synthesize_scheduled_notes(
        tmp_path / "untied.wav", untied_sched, sample_rate=sr, include_low_c_intro=False
    )

    def rms_around(path: Path, t_sec: float, half_ms: float = 15.0) -> float:
        with wave.open(str(path), "rb") as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
        center = int(t_sec * sr)
        rad = int((half_ms / 1000.0) * sr)
        return float(np.sqrt(np.mean(pcm[center - rad : center + rad] ** 2)))

    tied_boundary_rms = rms_around(tied_wav, 1.0)
    untied_boundary_rms = rms_around(untied_wav, 1.0)
    assert tied_boundary_rms > untied_boundary_rms * 4.0


def test_polyphonic_chord_ties_and_mismatched_tie_pitch_rejected():
    chord_tied = (
        NoteEvent("a1", "F#4", 0, 1),
        NoteEvent("b1", "A4", 0, 1),
        NoteEvent("a2", "F#4", 1, 1, tie_from="a1", is_tied_continuation=True),
        NoteEvent("b2", "A4", 1, 1, tie_from="b1", is_tied_continuation=True),
    )
    sched = make_note_schedule(
        chord_tied, lead_in_seconds=0.0, seconds_per_beat=1.0, polyphonic=True, tuning="just"
    )
    spans = resolve_tied_audio_spans(sched)
    assert [(s.origin_id, s.note_ids, s.duration_seconds) for s in spans] == [
        ("a1", ("a1", "a2"), 2.0),
        ("b1", ("b1", "b2"), 2.0),
    ]

    bad_pitch = (
        NoteEvent("x1", "C4", 0, 1),
        NoteEvent("x2", "D4", 1, 1, tie_from="x1", is_tied_continuation=True),
    )
    bad_sched = make_note_schedule(
        bad_pitch, lead_in_seconds=0.0, seconds_per_beat=1.0, tuning="just"
    )
    with pytest.raises(LilyPondError, match="alturas distintas"):
        resolve_tied_audio_spans(bad_sched)


def test_double_accidentals_in_pitch_to_ratio():
    assert pitch_to_ratio("F##4", tuning="pythagorean") > pitch_to_ratio("F#4", tuning="pythagorean")
    assert pitch_to_ratio("Bbb4", tuning="just") < pitch_to_ratio("Bb4", tuning="just")


def test_render_score_returns_and_caches_events_json(tmp_path, monkeypatch):
    score = _write(
        tmp_path,
        "study.ly",
        '\\version "2.26.0"\n\\include "musnim.ily"\n\\score { { c4 } \\musnimLayout }\n',
    )
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        out_base = Path(cmd[cmd.index("-o") + 1])
        out_base.with_suffix(".cropped.svg").write_text('<svg><g id="n1" data-musnim-id="n-1"/></svg>', encoding="utf-8")
        out_base.with_suffix(".events.json").write_text('{"events":[{"id":"n-1","pitch":"C4","onset_beats":0,"duration_beats":1}]}', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("musnim.engraving.subprocess.run", fake_run)
    renderer = LilyPondRenderer(executable="fake-lilypond")
    out_dir = tmp_path / "build"

    first = renderer.render_score(score, out_dir)
    assert isinstance(first, EngravingArtifacts)
    assert first.svg.is_file()
    assert first.events_json is not None and first.events_json.is_file()
    assert len(calls) == 1

    # Second call uses cache for both SVG and events JSON.
    second = renderer.render_score(score, out_dir)
    assert second == first
    assert len(calls) == 1

    # If events.json is deleted, render_score re-invokes LilyPond for musnim.ily scores.
    first.events_json.unlink()
    third = renderer.render_score(score, out_dir)
    assert third.events_json is not None and third.events_json.is_file()
    assert len(calls) == 2


def test_musnim_ily_declares_all_layer_a_interfaces_and_helpers():
    ily = (
        Path(__file__).resolve().parents[1]
        / "src" / "musnim" / "lilypond" / "musnim.ily"
    ).read_text(encoding="utf-8")
    for token in (
        "key-signature-interface",
        "rest-interface",
        "beam-interface",
        "flag-interface",
        "dots-interface",
        "tie-interface",
        "slur-interface",
        "script-interface",
        "hairpin-interface",
        "musnimAlias",
        "musnimLayout",
        "musnim.note-events.v0.3",
    ):
        assert token in ily
