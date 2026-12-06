# M3.3 — Extracción automática de eventos y vocabulario de notación Capa A

Estado: VALIDADO EN MACOS (05-12-2026).
Rama: `feature/M3-auto-events-and-notation`, basada en `feature/ZAR-001-bootstrap`.

## 1. Extracción automática del manifiesto desde `musnim.ily`

Al incluir `\include "musnim.ily"` y `\musnimLayout` en una partitura LilyPond 2.26, los engravers de Scheme (`musnim-score-engraver`, `musnim-staff-engraver`, `musnim-voice-engraver`):

- Etiquetan automáticamente cada `NoteHead` con un `data-musnim-id` determinista (`n-1`, `n-2`, …), respetando cualquier alias analítico opcional declarado con `\musnimAlias #"motivo-do"` o `\musnimNote` (retrocompatible con M3.2).
- Exportan `<base>.events.json` en formato `musnim.note-events.v0.3` sincronizado 1 a 1 con el SVG generado, con:
  - `id`, `pitch` (notación científica), `onset` y `duration` como fracciones exactas en redondas (`"1/16"`, `"3/8"`, …), `onset_beats` y `duration_beats` en negras, `measure`, `staff`, `voice`, `chord_id`, `tie_from` y `is_tied_continuation`.
  - Lista paralela `rests` con cada `Rest` y `MultiMeasureRest` (`id`, `kind`, `onset`, `duration`, `measure`, `staff`, `voice`).
- El JSON permanece como archivo explícito e inspeccionable que el autor puede editar o sobreescribir cuando necesite *rubato* o pausas pedagógicas.

### Integración Python

- `LilyPondRenderer.render_score(source, destination) -> EngravingArtifacts(svg, events_json)`: compila y cachea conjuntamente el SVG recortado y el `.events.json` (`render_svg` sigue intacto).
- `semantic_notes.py`: `NoteEvent` incorpora `measure`, `onset` (`Fraction`), `duration` (`Fraction`), `tie_from`, `is_tied_continuation` y las propiedades `onset_exact_beats` / `duration_exact_beats`. `read_rest_events` lee `rests` (devolviendo `()` en manifiestos `v0.1`/`v0.2`).
- `note_event_audio.py`: `resolve_tied_audio_spans` fusiona cadenas de notas ligadas (`Tie`) en un único `AudioSpan` continuo para que `synthesize_scheduled_notes` prolongue la nota origen sin re-ataque ni caída de envolvente, manteniendo el modo monofónico por defecto y el modo polifónico explícito.

## 2. Vocabulario de notación Capa A (0 nodos `<text>`)

Todos los grobs de **Capa A** se graban como gráficos vectoriales puros sin introducir nodos `<text>` en el SVG (dinámicas textuales `DynamicText`, números de tresillo `TupletNumber`, letras y texto general quedan reservados para Capa B):

| Grob LilyPond | `data-musnim-role` | Propietario / ID | API en `DrawingScore` |
| --- | --- | --- | --- |
| `KeySignature` | `key` | contexto (`staff`, `system`) | `key_signatures(staff=..., system=...)` (omite armaduras vacías en Do mayor / La menor) |
| `Rest` | `rest` | `data-musnim-rest-id` | `rests(...)`, `rest_by_id(rest_id)` |
| `MultiMeasureRest` | `multi-measure-rest` | `data-musnim-rest-id` | `multi_measure_rests(...)`, `rests(..., include_multi_measure=True)`, `rest_by_id(rest_id)` |
| `Beam` | `beam` | `data-musnim-owner` (notas barradas) | `beams_for_notes(ids)` |
| `Flag` | `flag` | `data-musnim-owner` (notas de la plica) | `flags_for_notes(ids)` |
| `Dots` | `dots` | `data-musnim-owner` (nota o silencio) | `dots_for_note(id)`, `dots_for_notes(ids)` |
| `Tie` | `tie` | `data-musnim-owner` (`origen,destino`) | `ties_for_notes(ids)` |
| `Slur` | `slur` | `data-musnim-owner` (notas abarcadas) | `slurs_for_notes(ids)` |
| `Script` | `articulation` | `data-musnim-owner` + `data-musnim-subtype` (`staccato`, `accent`, `tenuto`, `fermata`) | `articulations_for_note(id, subtype=...)`, `articulations_for_notes(ids, subtype=...)` |
| `Hairpin` | `hairpin` | `data-musnim-owner` + `data-musnim-subtype` (`crescendo`, `decrescendo`) | `hairpins(...)`, `hairpins_for_notes(ids, subtype=...)` |

Toda la API de M3.2 (`ledgers_for_note`, `ledgers_for_notes`, `stems_for_notes`, `accidentals_for_notes`, `layers`, `systems`) permanece intacta.

## 3. Estudio de dominio público: Bach BWV 772 (cc. 1–4)

Ubicación: `projects/studies/bach_bwv772/` (independiente de `ZAR-001`).

- Partitura: `projects/studies/bach_bwv772/score/bwv772_mm1_4.ly` (sin ningún JSON manual; 4 `\musnimAlias` temáticos opcionales).
- Diagnóstico: `scripts/inspect_bwv772.py`.
- Escena: `projects/studies/bach_bwv772/scenes/bwv772_study_demo.py` (`BachInvention1StudyDemo`).
- QA: `scripts/qa_bwv772_video.py`.

### Resultados verificados (05-12-2026)

- **Pruebas unitarias:** **91 aprobadas** (80 previas + 11 nuevas de Capa A, v0.3, audio ligado y contrato BWV 772).
- **Regresiones ZAR-001 / M3.1 / M3.2:** `verify_lilypond.py`, `inspect_semantic_notes.py`, `inspect_score_drawing.py` e `inspect_polyphonic_score.py` en **OK**.
- **Diagnóstico BWV 772:** 87 notas emparejadas 1:1 (SVG ↔ JSON auto-generado), 5 silencios, 2 sistemas, 87 plicas, 21 barras (`Beam`), 8 corchetes (`Flag`), 1 alteración (`F#4`), 11 líneas adicionales asignadas, **0 sin asignar**, **0 nodos `<text>`** y 4 alias analíticos verificados.
- **Render y QA audiovisual:** `BachInvention1StudyDemo.mp4` — **20,0 s exactos**, 854 × 480, 15 fps, H.264/AAC, sincronización por fotograma (`self.renderer.time`), sin advertencias SVG; espectro FFT verificado en compases 1, 3 y 4 y fotogramas inspeccionados.
