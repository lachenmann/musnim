"""Unit tests for Layer B notation vocabulary, SVG <text>->path outlining, and dynamic audio."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import wave
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from musnim.engraving import LilyPondError, LilyPondRenderer
from musnim.note_event_audio import make_note_schedule, synthesize_scheduled_notes
from musnim.score_layers import (
    read_score_layers,
    require_score_layer,
    select_score_layers,
)
from musnim.semantic_notes import (
    DynamicEvent,
    NoteEvent,
    read_dynamic_events,
    read_mark_events,
)
from musnim.svg_text import (
    TextStyle,
    count_svg_text_nodes,
    outline_svg_text,
)


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


def _fake_outliner(text: str, style: TextStyle) -> tuple[str, float]:
    w = max(0.5, len(text) * style.font_size * 0.5)
    x0 = style.x
    if style.anchor == "middle":
        x0 -= w / 2.0
    elif style.anchor == "end":
        x0 -= w
    return f"M{x0:.2f} {style.y:.2f}L{x0 + w:.2f} {style.y:.2f}L{x0 + w:.2f} {style.y - style.font_size:.2f}Z", w


def test_layer_b_all_grobs_metadata_and_combined_layer_a_b(tmp_path):
    svg = _write(
        tmp_path,
        "layer_ab.svg",
        """<svg xmlns="http://www.w3.org/2000/svg">
          <g id="key-rh-1" data-musnim-role="key" data-musnim-staff="rh" data-musnim-system="1"/>
          <g id="bn-2" data-musnim-role="bar-number" data-musnim-system="2" data-musnim-text="2" data-musnim-measure="2"/>
          <g id="tempo-1" data-musnim-role="tempo" data-musnim-system="1" data-musnim-text="Largo" data-musnim-measure="1"/>
          <g id="dyn-1" data-musnim-role="dynamic" data-musnim-owner="n-1,n-2" data-musnim-subtype="ff" data-musnim-text="ff" data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="1" data-musnim-measure="1"/>
          <g id="dyn-2" data-musnim-role="dynamic" data-musnim-owner="n-6" data-musnim-subtype="p" data-musnim-text="p" data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="2" data-musnim-measure="2"/>
          <g id="beam-1" data-musnim-role="beam" data-musnim-owner="n-3,n-4,n-5" data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="1"/>
          <g id="tn-1" data-musnim-role="tuplet-number" data-musnim-owner="n-3,n-4,n-5" data-musnim-subtype="3" data-musnim-text="3" data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="1" data-musnim-measure="1"/>
          <g id="tb-1" data-musnim-role="tuplet-bracket" data-musnim-owner="n-3,n-4,n-5" data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="1" data-musnim-measure="1"/>
          <g id="tie-1" data-musnim-role="tie" data-musnim-owner="n-6,n-7" data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="2"/>
          <g id="ts-1" data-musnim-role="text-script" data-musnim-owner="n-6" data-musnim-text="rit." data-musnim-staff="rh" data-musnim-voice="v1" data-musnim-system="2" data-musnim-measure="2"/>
          <g id="lyr-1" data-musnim-role="lyric" data-musnim-owner="n-1,n-2" data-musnim-text="Do" data-musnim-system="1" data-musnim-measure="1"/>
          <g id="lyh-1" data-musnim-role="lyric-hyphen" data-musnim-owner="n-1,n-2,n-3" data-musnim-system="1" data-musnim-measure="1"/>
        </svg>""",
    )
    layers = read_score_layers(svg)
    assert require_score_layer(layers, "bar-number", measure=2).text == "2"
    assert require_score_layer(layers, "tempo", measure=1).text == "Largo"

    ff = require_score_layer(layers, "dynamic", owner="n-2", subtype="ff")
    assert ff.owners == ("n-1", "n-2")
    assert ff.measure == 1
    assert require_score_layer(layers, "dynamic", owner="n-6").subtype == "p"

    # Combined Layer A (beam) + Layer B (tuplet-number, tuplet-bracket) share owners
    assert require_score_layer(layers, "beam", owner="n-4").owners == ("n-3", "n-4", "n-5")
    assert require_score_layer(layers, "tuplet-number", owner="n-4").text == "3"
    assert require_score_layer(layers, "tuplet-bracket", owner="n-5").svg_id == "tb-1"

    # Tied note + TextScript
    assert require_score_layer(layers, "tie", owner="n-6").owners == ("n-6", "n-7")
    assert require_score_layer(layers, "text-script", owner="n-6", text="rit.").measure == 2

    # Lyrics + hyphen
    assert require_score_layer(layers, "lyric", owner="n-1").text == "Do"
    assert len(select_score_layers(layers, "lyric-hyphen", owner="n-3")) == 1


def test_layer_b_rejects_invalid_measure_or_empty_text(tmp_path):
    with pytest.raises(LilyPondError, match="Compás inválido"):
        read_score_layers(
            _write(tmp_path, "bad_m.svg", '<svg><g id="b" data-musnim-role="bar-number" data-musnim-measure="0"/></svg>')
        )
    with pytest.raises(LilyPondError, match="data-musnim-text"):
        read_score_layers(
            _write(tmp_path, "bad_t.svg", '<svg><g id="t" data-musnim-role="text-script" data-musnim-text="  "/></svg>')
        )


def test_outline_svg_text_noop_when_zero_text_nodes(tmp_path):
    svg = _write(
        tmp_path,
        "clean.svg",
        '<svg xmlns="http://www.w3.org/2000/svg"><g id="n1" data-musnim-id="n-1"><path d="M0 0L1 1Z"/></g></svg>',
    )
    assert count_svg_text_nodes(svg) == 0
    out_path, converted = outline_svg_text(svg, text_to_path=_fake_outliner)
    assert out_path == svg
    assert converted == 0


def test_outline_svg_text_preserves_musnim_wrappers_and_styles(tmp_path):
    raw = _write(
        tmp_path,
        "score.cropped.svg",
        """<svg xmlns="http://www.w3.org/2000/svg">
          <g id="tempo-1" data-musnim-role="tempo" data-musnim-text="Largo">
            <g transform="translate(5.0, 2.0)">
              <text font-family="serif" font-weight="bold" font-size="2.2" fill="currentColor">
                <tspan>Largo</tspan>
              </text>
            </g>
          </g>
          <g id="ts-1" data-musnim-role="text-script" data-musnim-owner="n-1" data-musnim-text="rit.">
            <text font-family="serif" font-style="italic" font-size="2.0" text-anchor="middle" x="3.0" y="4.0">
              <tspan>ri</tspan><tspan font-weight="bold">t.</tspan>
            </text>
          </g>
          <g id="empty-wrap"><text>   </text></g>
        </svg>""",
    )
    assert count_svg_text_nodes(raw) == 3
    seen_styles: list[tuple[str, TextStyle]] = []

    def spy_outliner(text: str, style: TextStyle) -> tuple[str, float]:
        seen_styles.append((text, style))
        return _fake_outliner(text, style)

    out_path, converted = outline_svg_text(raw, text_to_path=spy_outliner)
    assert out_path.name == "score.outlined.svg"
    assert converted == 2
    assert count_svg_text_nodes(out_path) == 0

    # Verify all data-musnim-* wrappers survived and contain real <path> elements.
    layers = read_score_layers(out_path)
    assert require_score_layer(layers, "tempo", text="Largo").svg_id == "tempo-1"
    assert require_score_layer(layers, "text-script", owner="n-1", text="rit.").svg_id == "ts-1"

    root = ET.parse(out_path).getroot()
    paths = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "path"]
    assert len(paths) == 3  # 1 for Largo + 2 tspans for rit.
    assert seen_styles[0][0] == "Largo" and seen_styles[0][1].weight == "bold"
    assert seen_styles[1][0] == "ri" and seen_styles[1][1].style == "italic"
    assert seen_styles[2][0] == "t." and seen_styles[2][1].weight == "bold"


def test_real_pycairo_text_outlining_when_cairo_installed(tmp_path):
    pytest.importorskip("cairo")
    raw = _write(
        tmp_path,
        "cairo_probe.svg",
        """<svg xmlns="http://www.w3.org/2000/svg">
          <g id="tempo-1" data-musnim-role="tempo" data-musnim-text="Largo">
            <text font-family="serif" font-weight="bold" font-size="2.2"><tspan>Largo</tspan></text>
          </g>
          <g id="tn-1" data-musnim-role="tuplet-number" data-musnim-owner="n-1">
            <text font-family="serif" font-style="italic" font-size="1.75"><tspan>3</tspan></text>
          </g>
        </svg>""",
    )
    out_path, converted = outline_svg_text(raw)
    assert converted == 2
    assert count_svg_text_nodes(out_path) == 0
    root = ET.parse(out_path).getroot()
    paths = [el.attrib["d"] for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "path"]
    assert len(paths) == 2
    assert all(d.startswith("M") and "Z" in d for d in paths)


def test_renderer_outlines_and_caches_svg_with_text(tmp_path, monkeypatch):
    score = _write(
        tmp_path,
        "chopin.ly",
        '\\version "2.26.0"\n\\include "musnim.ily"\n\\score { { c4 } \\musnimBarNumbers }\n',
    )
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        base = Path(cmd[cmd.index("-o") + 1])
        base.with_suffix(".cropped.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg">'
            '<g id="n1" data-musnim-id="n-1"><path d="M0 0L1 1Z"/></g>'
            '<g id="bn1" data-musnim-role="bar-number" data-musnim-text="1">'
            '<text font-size="1.75"><tspan>1</tspan></text></g></svg>',
            encoding="utf-8",
        )
        base.with_suffix(".events.json").write_text(
            '{"events":[{"id":"n-1","pitch":"C4","onset_beats":0,"duration_beats":1}]}',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("musnim.engraving.subprocess.run", fake_run)
    monkeypatch.setattr(
        "musnim.engraving.outline_svg_text",
        lambda src, dst=None: outline_svg_text(src, dst, text_to_path=_fake_outliner),
    )

    renderer = LilyPondRenderer(executable="fake-lilypond")
    out_dir = tmp_path / "build"
    first = renderer.render_score(score, out_dir)
    assert first.svg.name.endswith(".outlined.svg")
    assert count_svg_text_nodes(first.svg) == 0
    assert len(calls) == 1

    # Cache hit skips LilyPond.
    second = renderer.render_score(score, out_dir)
    assert second == first
    assert len(calls) == 1


def test_dynamic_and_mark_manifest_parsing_and_audio_contrast(tmp_path):
    manifest = _write(
        tmp_path,
        "dyn.events.json",
        json.dumps(
            {
                "schema": "musnim.note-events.v0.3",
                "events": [
                    {"id": "n-1", "pitch": "C4", "onset": "0/1", "duration": "1/2"},
                    {"id": "n-2", "pitch": "C4", "onset": "1/2", "duration": "1/2"},
                ],
                "dynamics": [
                    {"text": "ff", "onset": "0/1", "measure": 1, "staff": "rh", "voice": "v1", "owners": ["n-1"]},
                    {"text": "p", "onset": "1/2", "measure": 1, "staff": "rh", "voice": "v1", "owners": ["n-2"]},
                ],
                "marks": [
                    {"kind": "tempo", "text": "Largo", "onset": "0/1", "measure": 1, "staff": None, "voice": None},
                    {"kind": "text-script", "text": "rit.", "onset": "1/2", "measure": 1, "staff": "rh", "voice": "v1"},
                ],
            }
        ),
    )
    dyns = read_dynamic_events(manifest)
    marks = read_mark_events(manifest)
    assert [(d.text, d.onset, d.owners) for d in dyns] == [
        ("ff", Fraction(0, 1), ("n-1",)),
        ("p", Fraction(1, 2), ("n-2",)),
    ]
    assert [(m.kind, m.text, m.measure) for m in marks] == [
        ("tempo", "Largo", 1),
        ("text-script", "rit.", 1),
    ]

    events = (
        NoteEvent("n-1", "C4", 0.0, 2.0, onset=Fraction(0, 1), duration=Fraction(1, 2)),
        NoteEvent("n-2", "C4", 2.0, 2.0, onset=Fraction(1, 2), duration=Fraction(1, 2)),
    )
    sched = make_note_schedule(events, lead_in_seconds=0.0, seconds_per_beat=1.0, tuning="just")
    sr = 16000
    dyn_wav = synthesize_scheduled_notes(
        tmp_path / "dyn.wav", sched, sample_rate=sr, include_low_c_intro=False, dynamics=dyns
    )
    with wave.open(str(dyn_wav), "rb") as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
    rms_ff = float(np.sqrt(np.mean(pcm[int(0.5 * sr) : int(1.5 * sr)] ** 2)))
    rms_p = float(np.sqrt(np.mean(pcm[int(2.5 * sr) : int(3.5 * sr)] ** 2)))
    assert rms_ff > rms_p * 2.0

    # Without opt-in dynamics, both halves have identical RMS.
    flat_wav = synthesize_scheduled_notes(
        tmp_path / "flat.wav", sched, sample_rate=sr, include_low_c_intro=False
    )
    with wave.open(str(flat_wav), "rb") as w:
        flat_pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float)
    rms_1 = float(np.sqrt(np.mean(flat_pcm[int(0.5 * sr) : int(1.5 * sr)] ** 2)))
    rms_2 = float(np.sqrt(np.mean(flat_pcm[int(2.5 * sr) : int(3.5 * sr)] ** 2)))
    assert rms_1 == pytest.approx(rms_2, rel=0.02)


def test_musnim_ily_declares_layer_b_and_keeps_bar_numbers_opt_in():
    ily = (
        Path(__file__).resolve().parents[1]
        / "src" / "musnim" / "lilypond" / "musnim.ily"
    ).read_text(encoding="utf-8")
    for token in (
        "dynamic-interface",
        "tuplet-number-interface",
        "tuplet-bracket-interface",
        "bar-number-interface",
        "metronome-mark-interface",
        "text-script-interface",
        "lyric-syllable-interface",
        "lyric-hyphen-interface",
        "musnimBarNumbers",
    ):
        assert token in ily
    default_layout = ily.split("musnimLayout =", 1)[1].split("musnimBarNumbers =", 1)[0]
    assert r"\remove Bar_number_engraver" in default_layout
