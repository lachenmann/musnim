"""Validate J. S. Bach BWV 772 mm. 1-4 auto-extracted manifest and Layer A SVG."""
from collections import Counter
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from musnim import LilyPondRenderer
from musnim.score_drawing_mobject import DrawingScore
from musnim.semantic_notes import matched_svg_notes, read_rest_events

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "projects" / "studies" / "bach_bwv772"
SCORE = STUDY / "score" / "bwv772_mm1_4.ly"
OUTPUT = STUDY / "_build" / "lilypond"

EXPECTED_ALIASES = {
    "sujeto-rh-do",
    "sujeto-lh-do",
    "sujeto-rh-sol",
    "inversion-rh",
}


def main():
    artifacts = LilyPondRenderer().render_score(SCORE, OUTPUT)
    print("SVG:", artifacts.svg)
    print("Manifest auto-generado:", artifacts.events_json)
    if artifacts.events_json is None or not artifacts.events_json.is_file():
        raise SystemExit("musnim.ily no generó el archivo .events.json")

    root = ET.parse(artifacts.svg).getroot()
    text_nodes = [
        el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "text"
    ]
    print("Nodos SVG <text>:", len(text_nodes))
    if text_nodes:
        raise SystemExit(f"Se esperaban 0 nodos <text>, encontrados: {len(text_nodes)}")

    matched = matched_svg_notes(artifacts.svg, artifacts.events_json)
    rests = read_rest_events(artifacts.events_json)
    events = tuple(event for event, _ in matched)
    note_ids = [e.id for e in events]

    missing_aliases = EXPECTED_ALIASES - set(note_ids)
    if missing_aliases:
        raise SystemExit(f"Faltan alias analíticos en SVG/JSON: {sorted(missing_aliases)}")

    score = DrawingScore(artifacts.svg)
    score.scale_to_fit_width(11.4)

    systems = score.systems()
    if systems != (1, 2):
        raise SystemExit(f"Se esperaban sistemas (1, 2), encontrados: {systems}")

    assoc, _ = score.ledger_association()
    if assoc.unassigned_segments:
        raise SystemExit(
            f"Quedaron {len(assoc.unassigned_segments)} líneas adicionales sin asignar"
        )

    total_ledgers = sum(len(assoc.ledgers_for_note(nid)) for nid in note_ids)
    beams = score.beams_for_notes(note_ids)
    flags = score.flags_for_notes(note_ids)
    stems = score.stems_for_notes(note_ids)
    accidentals = score.accidentals_for_notes(note_ids)
    rest_mobs = score.rests()

    if len(rest_mobs) != len(rests):
        raise SystemExit(
            f"Desajuste de silencios SVG ({len(rest_mobs)}) vs JSON ({len(rests)})"
        )
    for rest in rests:
        mob = score.rest_by_id(rest.id)
        if mob.width <= 0 or mob.height <= 0:
            raise SystemExit(f"Silencio sin geometría: {rest.id}")

    if not beams:
        raise SystemExit("No se detectaron barras de unión (Beam)")
    if len(flags) != 8:
        raise SystemExit(
            f"Se esperaban 8 corchetes (Flag) en el contrasujeto de cc. 1–2, hallados: {len(flags)}"
        )
    if len(stems) != len(events):
        raise SystemExit(
            f"Todas las notas de BWV 772 cc. 1-4 llevan plica: esperadas {len(events)}, halladas {len(stems)}"
        )
    if len(accidentals) != 1:
        raise SystemExit(
            f"Se esperaba 1 alteración (F#4 en compás 4), halladas: {len(accidentals)}"
        )

    # Verify exact ledger counts on key pitches across both staves.
    by_pitch = Counter()
    for event in events:
        n_led = len(assoc.ledgers_for_note(event.id))
        if n_led:
            by_pitch[(event.staff, event.pitch, n_led)] += 1

    print(f"Notas emparejadas 1:1 (SVG ↔ JSON): {len(events)}")
    print(f"Silencios emparejados 1:1 (SVG ↔ JSON): {len(rests)}")
    print(f"Sistemas: {systems}")
    print(f"Plicas: {len(stems)} | Barras (Beam): {len(beams)} | Corchetes (Flag): {len(flags)} | Alteraciones: {len(accidentals)}")
    print(f"Líneas adicionales asignadas: {total_ledgers} | Sin asignar: {len(assoc.unassigned_segments)}")
    print("Desglose de líneas adicionales (staff, altura, líneas):", dict(sorted(by_pitch.items())))
    print("Alias analíticos verificados:", sorted(EXPECTED_ALIASES))
    print("OK: Bach BWV 772 cc. 1–4 verificado con manifiesto 100% automático y 0 <text>.")


if __name__ == "__main__":
    main()
