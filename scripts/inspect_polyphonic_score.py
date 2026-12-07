"""Validate polyphonic M3.2 LilyPond SVG layers, systems, stems, accidentals, and ledgers."""
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from musnim import LilyPondRenderer
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes

ROOT = Path(__file__).resolve().parents[1]
SCORE = ROOT / "projects" / "ZAR-001" / "score"
OUTPUT = ROOT / "projects" / "ZAR-001" / "_build" / "lilypond"

EXPECTED_LEDGER_COUNTS = {
    "b-1": 2, "b-2": 0, "a-1": 1, "s-1": 0,
    "s-2": 0,
    "b-3": 2, "a-2": 1, "s-3": 0, "s-4": 2,
    "b-4": 2, "a-3": 2, "s-5": 0, "s-6": 2,
    "b-5": 0, "a-4": 1, "s-7": 0, "s-8": 1,
    "b-6": 2, "b-7": 0, "a-5": 1, "s-9": 0, "s-10": 2,
}

STEMLESS_NOTES = {"b-6", "b-7", "a-5", "s-9", "s-10"}
SHARED_STEM_CHORDS = [
    ("b-1", "b-2"),
    ("s-3", "s-4"),
    ("s-5", "s-6"),
    ("s-7", "s-8"),
]


def main():
    svg = LilyPondRenderer().render_svg(SCORE / "polyphonic_ledgers.ly", OUTPUT)
    print("SVG:", svg)

    root = ET.parse(svg).getroot()
    text_nodes = [
        el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "text"
    ]
    print("Nodos SVG <text>:", len(text_nodes))
    if text_nodes:
        raise SystemExit(f"Se esperaban 0 nodos <text>, encontrados: {len(text_nodes)}")

    matched = matched_svg_notes(svg, SCORE / "polyphonic_ledgers_events.json")
    score = DrawingScore(svg)
    score.scale_to_fit_width(11.0)

    systems = score.systems()
    print("Sistemas:", systems)
    if systems != (1, 2):
        raise SystemExit(f"Se esperaban sistemas (1, 2), encontrados: {systems}")

    for sys_idx in systems:
        staves = score.layers("staff", system=sys_idx)
        clefs = score.layers("clef", system=sys_idx)
        braces = score.layers("brace", system=sys_idx)
        sys_bars = score.layers("system-bar", system=sys_idx)
        print(
            f"  Sistema {sys_idx}: staves={len(staves)}, clefs={len(clefs)}, "
            f"braces={len(braces)}, system-bars={len(sys_bars)}"
        )
        if len(staves) != 2 or len(clefs) != 2 or len(braces) != 1 or len(sys_bars) != 1:
            raise SystemExit(f"Estructura incompleta en sistema {sys_idx}")

    assoc, _ = score.ledger_association()
    print("Líneas adicionales sin asignar:", len(assoc.unassigned_segments))
    if assoc.unassigned_segments:
        raise SystemExit(
            f"Quedaron {len(assoc.unassigned_segments)} líneas adicionales sin dueño"
        )

    for event, ref in matched:
        head = score.note(event.id)
        ledgers = score.ledgers_for_note(event.id)
        stem = score.stem_for_note(event.id)
        accidentals = score.accidentals_for_note(event.id)
        expected = EXPECTED_LEDGER_COUNTS[event.id]
        print(
            f"  {event.id:4s} {event.pitch:3s} sys={ref.system} staff={ref.staff} "
            f"voice={ref.voice:7s} ledgers={len(ledgers)} (exp {expected}) "
            f"stem={'sí' if stem is not None else 'no'} acc={len(accidentals)}"
        )
        if head.width <= 0 or head.height <= 0:
            raise SystemExit(f"Geometría vacía en {event.id}")
        if len(ledgers) != expected:
            raise SystemExit(
                f"Conteo de líneas adicionales incorrecto en {event.id}: "
                f"esperado {expected}, obtenido {len(ledgers)}"
            )
        if event.id in STEMLESS_NOTES and stem is not None:
            raise SystemExit(f"Redonda {event.id} no debería tener plica")
        if event.id not in STEMLESS_NOTES and stem is None:
            raise SystemExit(f"Nota {event.id} debería tener plica")

    for chord in SHARED_STEM_CHORDS:
        stems = score.stems_for_notes(chord)
        if len(stems) != 1:
            raise SystemExit(
                f"Acorde {chord} debería compartir 1 plica; encontradas: {len(stems)}"
            )

    if len(score.accidentals_for_note("s-5")) != 1:
        raise SystemExit("Falta la alteración bemol de s-5 (Eb5)")

    print(
        "OK: 22 notas, 2 pentagramas, 2 sistemas, 0 <text>, plicas compartidas, "
        "redondas sin plica, bemol y todas las líneas adicionales verificadas."
    )


if __name__ == "__main__":
    main()
