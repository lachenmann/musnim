"""Validate F. Chopin Prelude Op. 28 No. 20 (mm. 1-5) Layer A + Layer B SVG & auto-JSON."""
from pathlib import Path
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from musnim import LilyPondRenderer, count_svg_text_nodes
from musnim.score_drawing_mobject import DrawingScore
from musnim.score_layers import select_score_layers
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_mark_events,
)

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "projects" / "studies" / "chopin_op28_20"
SCORE = STUDY / "score" / "chopin_op28_20_mm1_5.ly"
OUTPUT = STUDY / "_build" / "lilypond"


def main():
    artifacts = LilyPondRenderer().render_score(SCORE, OUTPUT)
    print("SVG vectorizado:", artifacts.svg)
    print("Manifest auto-generado:", artifacts.events_json)
    if artifacts.events_json is None or not artifacts.events_json.is_file():
        raise SystemExit("musnim.ily no generó el manifiesto .events.json")

    remaining_text = count_svg_text_nodes(artifacts.svg)
    print("Nodos SVG <text> restantes:", remaining_text)
    if remaining_text != 0:
        raise SystemExit(
            f"Quedaron {remaining_text} nodos <text> sin vectorizar en {artifacts.svg}"
        )

    matched = matched_svg_notes(artifacts.svg, artifacts.events_json)
    events = tuple(e for e, _ in matched)
    note_ids = [e.id for e in events]
    dynamics = read_dynamic_events(artifacts.events_json)
    marks = read_mark_events(artifacts.events_json)

    score = DrawingScore(artifacts.svg)
    score.scale_to_fit_width(11.6)

    systems = score.systems()
    if systems != (1, 2):
        raise SystemExit(f"Se esperaban sistemas (1, 2), encontrados: {systems}")

    assoc, _ = score.ledger_association()
    if assoc.unassigned_segments:
        raise SystemExit(
            f"Quedaron {len(assoc.unassigned_segments)} líneas adicionales sin asignar"
        )
    total_ledgers = sum(len(assoc.ledgers_for_note(nid)) for nid in note_ids)

    keys = score.key_signatures()
    dots = score.dots_for_notes(note_ids)
    beams = score.beams_for_notes(note_ids)
    hairpins = score.hairpins()
    dyn_mobs = score.dynamics()
    bar_nums = score.bar_numbers()
    tempos = score.tempo_marks()
    scripts = score.text_scripts()

    dyn_texts = [d.text for d in dynamics]
    if dyn_texts != ["ff", "p"]:
        raise SystemExit(f"Se esperaban dinámicas ['ff', 'p'], halladas: {dyn_texts}")

    mark_summary = [(m.kind, m.text, m.measure) for m in marks]
    bar_texts = [
        part.text
        for part in select_score_layers(score.score_layers, "bar-number")
    ]

    checks = [
        ("Armaduras (3 bemoles × 2 pentagramas × 2 sistemas)", keys, 4),
        ("Puntillos (Dots)", dots, 15),
        ("Barras (Beam)", beams, 4),
        ("Reguladores (Hairpin)", hairpins, 2),
        ("Dinámicas (DynamicText ff y p)", dyn_mobs, 2),
        ("Números de compás (BarNumber)", bar_nums, 4),
        ("Indicación de tempo (Largo)", tempos, 1),
        ("Indicación textual (rit.)", scripts, 1),
    ]
    for label, group, min_expected in checks:
        if len(group) < min_expected:
            raise SystemExit(
                f"{label}: esperados >= {min_expected}, encontrados {len(group)}"
            )
        for mob in group:
            if mob.width <= 0 or mob.height <= 0:
                raise SystemExit(f"{label} contiene geometría Manim vacía")

    print(f"Notas emparejadas 1:1 (SVG ↔ JSON): {len(events)}")
    print(f"Sistemas: {systems} | Armaduras (KeySignature): {len(keys)}")
    print(f"Puntillos (Dots): {len(dots)} | Barras (Beam): {len(beams)} | Reguladores (Hairpin): {len(hairpins)}")
    print(f"Dinámicas: {dyn_texts} ({len(dyn_mobs)} grupos) | Tempo: {len(tempos)} | TextScript: {len(scripts)}")
    print(f"Números de compás (BarNumber): {bar_texts}")
    print(f"Marcas en JSON: {mark_summary}")
    print(f"Líneas adicionales asignadas: {total_ledgers} | Sin asignar: {len(assoc.unassigned_segments)}")
    print("OK: Chopin op. 28 nº 20 (cc. 1–5) verificado — Capa A + Capa B vectoriales con 0 <text>.")


if __name__ == "__main__":
    main()
