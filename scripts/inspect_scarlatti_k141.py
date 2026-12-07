"""Validate D. Scarlatti Sonata in D minor, K. 141 (mm. 1–18) SVG, auto-JSON, and Presto clock."""
from __future__ import annotations

from pathlib import Path
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from musnim import (
    LilyPondRenderer,
    ScoreTimeline,
    TempoMap,
    active_pitch_state_from_step,
    count_svg_text_nodes,
    simulate_frame_locked_clock,
)
from musnim.score_drawing_mobject import DrawingScore
from musnim.score_layers import select_score_layers
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_mark_events,
    read_rest_events,
)

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "projects" / "studies" / "scarlatti_k141"
SCORE = STUDY / "score" / "scarlatti_k141_mm1_18.ly"
OUTPUT = STUDY / "_build" / "lilypond"


def main() -> int:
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
    rests = read_rest_events(artifacts.events_json)
    dynamics = read_dynamic_events(artifacts.events_json)
    marks = read_mark_events(artifacts.events_json)
    note_ids = [e.id for e in events]

    score = DrawingScore(artifacts.svg)
    score.scale_to_fit_width(12.2)

    systems = score.systems()
    if systems != (1, 2, 3):
        raise SystemExit(f"Se esperaban sistemas (1, 2, 3), encontrados: {systems}")

    assoc, _ = score.ledger_association()
    if assoc.unassigned_segments:
        raise SystemExit(
            f"Quedaron {len(assoc.unassigned_segments)} líneas adicionales sin asignar"
        )
    total_ledgers = sum(len(assoc.ledgers_for_note(nid)) for nid in note_ids)

    keys = score.key_signatures()
    beams = score.beams_for_notes(note_ids)
    dots = score.dots_for_notes(note_ids)
    accs = score.accidentals_for_notes(note_ids)
    slurs = score.layers("slur")
    artics = score.layers("articulation")
    dyn_mobs = score.dynamics()
    bar_nums = score.bar_numbers()
    tempos = score.tempo_marks()

    dyn_texts = [d.text for d in dynamics]
    if dyn_texts != ["f", "mf", "f"]:
        raise SystemExit(f"Se esperaban dinámicas ['f', 'mf', 'f'], halladas: {dyn_texts}")

    bar_texts = [
        part.text
        for part in select_score_layers(score.score_layers, "bar-number")
    ]
    measures = sorted({e.measure for e in events})
    if len(measures) != 18 or measures[0] != 1 or measures[-1] != 18:
        raise SystemExit(f"Se esperaban compases 1..18, hallados: {measures}")

    checks = [
        ("Armaduras (1 bemol × 2 pentagramas × 3 sistemas)", keys, 6),
        ("Barras (Beam)", beams, 17),
        ("Alteraciones (Accidental: C#)", accs, 8),
        ("Ligaduras de expresión (Slur)", slurs, 2),
        ("Articulaciones (Staccato)", artics, 10),
        ("Dinámicas (DynamicText f, mf, f)", dyn_mobs, 3),
        ("Números de compás (BarNumber)", bar_nums, 2),
        ("Indicación de tempo (Allegro)", tempos, 1),
    ]
    for label, group, min_expected in checks:
        if len(group) < min_expected:
            raise SystemExit(
                f"{label}: esperados >= {min_expected}, encontrados {len(group)}"
            )
        for mob in group:
            if mob.width <= 0 or mob.height <= 0:
                raise SystemExit(f"{label} contiene geometría Manim vacía")

    # Presto clock & repeated-note re-articulation telemetry
    # Dotted quarter = 108 BPM => quarter = 162 BPM (16th note = 92.6 ms)
    tmap = TempoMap.constant(162.0)
    timeline = ScoreTimeline.from_events(events, rests=rests, tempo_map=tmap)
    step_times = [s.time_seconds for s in timeline.steps]
    drift_30, final_30 = simulate_frame_locked_clock(
        step_times, timeline.end_seconds, fps=30.0
    )
    drift_60, final_60 = simulate_frame_locked_clock(
        step_times, timeline.end_seconds, fps=60.0
    )

    prev_midis: frozenset[int] = frozenset()
    prev_counts: dict[int, int] = {}
    retrig_steps = 0
    max_streak = 1
    for step in timeline.steps:
        st = active_pitch_state_from_step(
            step,
            timeline=timeline,
            previous_midis=prev_midis,
            previous_retrigger_counts=prev_counts,
        )
        if st.retriggered_midis:
            retrig_steps += 1
            max_streak = max(max_streak, max(st.retrigger_counts.values(), default=1))
        prev_midis = st.active_midis
        prev_counts = dict(st.retrigger_counts)

    if retrig_steps < 50 or max_streak < 6:
        raise SystemExit(
            f"Se esperaban ráfagas repetidas (>=50 pasos, racha>=6), hallado: "
            f"{retrig_steps} pasos, racha={max_streak}"
        )
    if drift_30 > (1.0 / 30.0) + 1e-6 or drift_60 > (1.0 / 60.0) + 1e-6:
        raise SystemExit(
            f"Deriva excedió 1 fotograma: 30fps={drift_30:.4f}s, 60fps={drift_60:.4f}s"
        )

    rh_count = sum(1 for e in events if e.staff == "rh")
    lh_count = sum(1 for e in events if e.staff == "lh")
    print(f"Notas emparejadas 1:1 (SVG ↔ JSON): {len(events)} (RH={rh_count}, LH={lh_count})")
    print(f"Silencios (Rest): {len(rests)} | Líneas adicionales asignadas: {total_ledgers} (0 sin asignar)")
    print(f"Sistemas: {systems} | Armaduras: {len(keys)} | Barras: {len(beams)} | Puntillos: {len(dots)}")
    print(f"Alteraciones: {len(accs)} | Ligaduras: {len(slurs)} | Articulaciones: {len(artics)}")
    print(f"Dinámicas: {dyn_texts} ({len(dyn_mobs)} grupos) | Tempo: {len(tempos)} | Compases: {bar_texts}")
    print(f"Marcas en JSON: {[(m.kind, m.text, m.measure) for m in marks]}")
    print(
        f"Presto @ 162 qBPM (negra con puntillo=108): {len(timeline.steps)} pasos, "
        f"duración={timeline.duration_seconds:.3f}s, ráfagas repetidas={retrig_steps} (racha máx={max_streak})"
    )
    print(
        f"Deriva reloj frame-locked: 30fps={drift_30*1000:.2f} ms (final={final_30:.3f}s) | "
        f"60fps={drift_60*1000:.2f} ms (final={final_60:.3f}s)"
    )
    print("OK: Scarlatti K. 141 (mm. 1–18) pasó todas las comprobaciones de diagnóstico Presto.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
