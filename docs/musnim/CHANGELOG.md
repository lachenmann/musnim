# Changelog — `manim-musnim`

Todas las etapas verificadas desde el arranque del fork (`ZAR-001`) hasta la graduación a **`0.1.0`**.

---

## `0.1.0` — Preparación de lanzamiento (diciembre 2026)

### Nuevas capacidades
- **Generador oficial de proyectos y CLI (`musnim`)** (`scaffold.py`, `cli.py`, `scripts/new_musnim_project.py`):
  - `musnim new <slug>` con 3 plantillas listas para compilar y renderizar (`minimal`, `pilot`, `expressive`).
  - `musnim inspect <ruta.ly>` con validación 100 % Python puro (emparejamiento 1:1 SVG ↔ `.events.json`, `0 <text>` residuales y asociación geométrica de líneas adicionales sin requerir Manim vía `associate_ledgers_from_svg`).
  - `musnim doctor` para diagnosticar Python, LilyPond (`MUSNIM_LILYPOND`), FFmpeg, PyCairo, PyAV, Manim y NumPy en macOS, Windows y Linux.
- **Prueba de estrés *Presto* (Scarlatti K. 141, cc. 1–18, 720p60)** (PR #19):
  - Cuantización exacta a fotogramas en `frame_locked_step_budget` (deriva `< 0.5` fr a 30 y 60 fps, sin advertencias sub-fotograma).
  - Re-articulación visual explícita en notas repetidas (`ActivePitchState.retriggered_midis` / `retrigger_counts`, pulso alternado marfil/cobre en `PianoKeyboardView`).
  - Compresión adaptable de `calligraphic_draw` en presupuestos de 1–5 fotogramas y endurecimiento `"harpsichord"` sin *clicks*, *clipping* ni offset DC.
- **Expresividad temporal, timbres musicales y cámara analítica** (PR #18):
  - `TempoMap` (*ritardando*, *accelerando*, cambios súbitos, *caesuras* / calderones) integrado con `ScoreTimeline` y síntesis de audio.
  - Perfiles de timbre `"pure"`, `"piano_warm"`, `"harpsichord"`, `"strings"` y `"organ"` en `note_event_audio.py`, más pista de audio externo opcional en `ScorePlayer`.
  - `ScoreCamera` (`MovingCameraScene`) con encuadres automáticos por sistema, selección o compás y seguimiento opcional `follow_systems=True`, validado en el piloto expresivo 720p30 de Chopin op. 28 nº 20.
- **Endurecimiento multiplataforma macOS / Windows 11 / Linux CI** (PR #16, PR #17):
  - Vectorización PyCairo multiplataforma (`svg_text.py`), rutas agnósticas (`MUSNIM_LILYPOND`), UTF-8 forzado en pipes de Windows, verificador unificado `scripts/verify_platform_parity.py` y reporte real de paridad en macOS (`arm64`), Windows 11 (`AMD64`) y Ubuntu CI.
- **Motor de escritura caligráfica estilo Manim** (PR #15):
  - Planificador puro `writing_plan.py` + `WriteScoreFrame`, `CalligraphicDraw`, `DirectionalStrokeDraw`, `write_score_frame`, `write_score` y `ScorePlayer(..., mode="draw")`, restaurando exactamente `fill_opacity` y `stroke_width` originales en glifos LilyPond.
- **Vistas paralelas sincronizadas** (PR #14):
  - Geometría pura en `pitch_space.py` + `PianoKeyboardView`, `PitchClassCircleView` y `TonnetzView` en `views.py`, acopladas en tiempo real a `ScorePlayer`.
- **Análisis musical y reproductor reutilizable** (PR #13):
  - Selectores encadenables `ScoreSelection` (`selection.py`), reloj *frame-locked* `ScoreTimeline` (`timeline.py`), `ScorePlayer` (`playback.py`) y primitivas divulgativas (`Spotlight`, `MotifBracket`, `HarmonicLabel`, `HarmonicRow`, `VoiceLeadingArrow`, `ExtractMotif`).
- **Capa B tipográfica y textual en SVG puro** (PR #12):
  - Conversión automática de `<text>` a `<path>` vía PyCairo (`svg_text.py`) garantizando `0` nodos `<text>` en dinámicas (`ff`, `p`, `mf`, `f`), grupos irregulares, números de compás, indicaciones de tempo, expresiones y letras. Validado en Chopin op. 28 nº 20 (cc. 1–5).
- **Extracción automática de manifiestos `.events.json` y Capa A completa** (PR #11):
  - Grabado semántico automático con `musnim.ily` (notas con fracciones exactas, silencios, ligaduras de prolongación, acordes, plicas, barras, corchetes, puntillos, alteraciones, articulaciones y reguladores). Validado en Bach BWV 772 (cc. 1–4).
- **Polifonía, líneas adicionales exactas y dibujo progresivo M3.1 / M3.2** (PR #7, PR #9, PR #10):
  - `DrawingScore`, `ledger_lines.py` (0 líneas adicionales sin asignar), `SemanticScore`, síntesis de notas sostenidas y QA audiovisual (`video_qa.py`).
- **Arranque del proyecto ZAR-001 (`0.1.0a0`)** (PR #1 borrador):
  - Bifurcación limpia de Manim Community 0.22.0, `ratios.py`, `engraving.py`, `audio.py` y piloto inicial *Also sprach Zarathustra* (720p30).
