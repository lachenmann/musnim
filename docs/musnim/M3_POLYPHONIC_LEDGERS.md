# M3.2 — Polifonía, acordes, varios pentagramas/sistemas y líneas adicionales

Estado: VALIDADO EN MACOS (05-12-2026).
Rama: `feature/M3-polyphonic-ledgers`, basada en `feature/M3-score-drawing`.

## Objetivo

Cerrar el criterio pendiente de M3.1: generalizar la asociación de
líneas adicionales (`LedgerLineSpanner`) y el contrato semántico de
Musnim a partituras con:

- múltiples líneas adicionales arriba y abajo de un pentagrama (1, 2 o más),
- acordes con plica compartida y notas en intervalos de segunda desplazados,
- notas sin plica (redondas y acordes de redondas),
- alteraciones accidentales enlazadas a su cabeza de nota,
- varias voces simultáneas en un mismo pentagrama con duraciones independientes,
- varios pentagramas (`PianoStaff` con clave de sol y clave de fa),
- varios sistemas separados por `\break`, sin nodos SVG `<text>`.

## Arquitectura implementada

1. **Helper reutilizable de LilyPond 2.26 (`extensions/musnim/src/musnim/lilypond/musnim.ily`)**
   - `\musnimStaff #"rh"`, `\musnimVoice #"rh" #"soprano"`, `\musnimGroup`,
     `\musnimNote #"id" #"staff" #"voice"` y `\musnimLayout`.
   - Genera `id` SVG únicos por instancia incluso tras saltos de sistema
     (`\break`), evitando duplicados entre sistemas.
   - Asigna `data-musnim-staff`, `data-musnim-voice` y `data-musnim-system`.
   - En `Stem` y `Flag` deduce automáticamente todos los propietarios de un
     acorde (`data-musnim-owner="s-3,s-4"`); en `Accidental` enlaza con su
     cabeza padre.
   - `\musnimLayout` etiqueta `Score.SystemStartBar` y desactiva
     `Bar_number_engraver` para garantizar **0 nodos `<text>`** en el SVG.
   - `LilyPondRenderer` añade `-I <musnim/lilypond>` automáticamente e incluye
     `musnim.ily` en el hash de caché cuando la partitura lo referencia.

2. **Metadatos semánticos extendidos (`score_layers.py`, `semantic_notes.py`)**
   - `ScoreGraphic` incorpora `owners` (tupla de IDs para plicas compartidas),
     `staff`, `voice` y `system`, manteniendo compatibilidad completa con M3.1.
   - `select_score_layers(...)` permite filtrar capas por rol, propietario,
     pentagrama, voz o sistema.
   - `NoteEvent` y `SVGNoteRef` aceptan `staff`, `voice`, `system` y `chord_id`
     opcionales; `matched_svg_notes` valida coherencia entre manifiesto y SVG.
   - `group_events_by_onset` agrupa eventos simultáneos por tiempo de ataque.

3. **Motor geométrico puro (`musnim.ledger_lines`)**
   - Independiente de Manim y del sentido del eje Y, probado en CI en
     Windows, macOS y Linux sin binarios gráficos.
   - Empareja cada `LedgerLineSpanner` y cada `NoteHead` con su instancia
     exacta de `StaffSymbol` (por `staff`/`system` y proximidad geométrica).
   - Asocia a cada cabeza únicamente los segmentos de su pentagrama/sistema
     que la cubren horizontalmente y se encuentran entre el borde del
     pentagrama y la cabeza (con margen `0,25 × espacio`), ordenados desde el
     pentagrama hacia afuera.
   - Expone `unassigned_segments` para detectar líneas adicionales huérfanas
     y `ledgers_for_notes(...)` con deduplicación para acordes y voces.

4. **Adaptador Manim (`DrawingScore` en `score_drawing_mobject.py`)**
   - Nuevos métodos: `layers(...)`, `systems()`, `stem_for_note(...)`,
     `stems_for_notes(...)`, `accidentals_for_note(...)`,
     `accidentals_for_notes(...)`, `flags_for_notes(...)`,
     `ledger_association(...)`, `ledgers_for_note(...)` y
     `ledgers_for_notes(...)`.

5. **Razones exactas y audio polifónico (`ratios.py`, `note_event_audio.py`)**
   - `pitch_to_ratio(pitch, tuning="just"|"pythagorean")` devuelve `Fraction`
     exactas respecto de `C4 = 1` en cualquier octava.
   - `make_note_schedule(..., polyphonic=True, tuning="just")` habilita
     acordes y voces superpuestas conservando el comportamiento monofónico
     estricto por defecto para los pilotos anteriores.

## Laboratorio polifónico (`polyphonic_ledgers`)

- Partitura: `projects/ZAR-001/score/polyphonic_ledgers.ly`
- Manifiesto: `projects/ZAR-001/score/polyphonic_ledgers_events.json`
- Diagnóstico: `scripts/inspect_polyphonic_score.py`
- Escena: `projects/ZAR-001/scenes/polyphonic_score_drawing_demo.py`
- QA técnico: `scripts/qa_polyphonic_score_video.py`

Estudio didáctico de 3 compases (22 notas, 2 pentagramas `rh`/`lh`, 3 voces
`soprano`/`alto`/`bass`, 2 sistemas): motivo Do–Sol–Do con pedal, Do mayor
4:5:6 con líneas adicionales opuestas en el espacio entre pentagramas (`C4`
bajo `rh` y `E4` sobre `lh`), Do menor 10:12:15 con bemol `Eb5`, dominante
Sol mayor y resolución final en redondas sin plica.

### Comandos de verificación

    .venv/bin/python -m pytest -c extensions/musnim/pyproject.toml extensions/musnim/tests -q
    .venv/bin/python scripts/inspect_polyphonic_score.py
    .venv/bin/python -m manim --disable_caching -ql projects/ZAR-001/scenes/polyphonic_score_drawing_demo.py PolyphonicScoreDrawingDemo
    .venv/bin/python scripts/qa_polyphonic_score_video.py

## Registro de validación real (macOS, 05-12-2026)

- [x] `pytest`: **80 pruebas aprobadas** (65 previas intactas + 15 nuevas).
- [x] Regresión M3.1 (`inspect_score_drawing.py`): **OK** sin cambios.
- [x] `inspect_polyphonic_score.py`: **OK** — 22 notas, 2 pentagramas,
      2 sistemas, **0 nodos `<text>`**, **0 líneas adicionales sin asignar**,
      conteos exactos (0, 1 y 2 líneas por nota), 4 acordes con plica
      compartida, 5 redondas sin plica y 1 alteración bemol en `s-5` (`Eb5`).
- [x] Render `PolyphonicScoreDrawingDemo` (480p15) + `qa_polyphonic_score_video.py`:
      **OK** — **22,067 s**, 854 × 480, 15 fps, H.264/AAC, sin advertencias SVG.
- [x] Espectro de audio verificado en los 6 tramos armónicos: todas las
      alturas coinciden en ≤ 0,5 Hz con sus razones exactas de entonación justa.
- [x] Revisión visual por fotogramas (2,5 / 4,8 / 6,2 / 7,6 / 9,5 / 11,2 /
      14,2 / 16,6 / 19,0 s): trazado progresivo por sistemas, polifonía
      independiente de voces, líneas adicionales opuestas sin cruce entre
      pentagramas, bemol, barra interior en compás 3, redondas sin plica y
      doble barra final.
