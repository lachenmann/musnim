# Musnim — Motor abierto de animación y análisis musical (`0.1.0`)

**Musnim** es una bifurcación y extensión modular de [Manim Community Edition](https://github.com/ManimCommunity/manim) (0.22.x) orientada a la divulgación, grabado vectorial y análisis musical animado. Conserva intacto el núcleo de Manim para facilitar actualizaciones *upstream* y concentra toda la ingeniería musical en `extensions/musnim`.

- **Versión:** `0.1.0` (licencia MIT en todo el código Musnim; licencias originales preservadas para Manim Community).
- **Plataformas verificadas:** macOS (`arm64`), Windows 11 (`AMD64`) y Linux CI (Python 3.11 / 3.12 + LilyPond 2.26.0).

---

## Instalación rápida

### macOS / Linux
```bash
bash scripts/bootstrap_unix.sh
source .venv/bin/activate
```
Consulta detalles en [docs/musnim/MACOS_SETUP.md](docs/musnim/MACOS_SETUP.md).

### Windows 11 (PowerShell)
```powershell
.\scripts\bootstrap_windows.ps1
.\.venv\Scripts\Activate.ps1
```
*(Si LilyPond 2.26.0 está fuera del `PATH`, define `MUSNIM_LILYPOND`, p. ej. `D:\Herramientas\lilypond-2.26.0\bin\lilypond.exe`.)*  
Consulta detalles en [docs/musnim/WINDOWS_SETUP.md](docs/musnim/WINDOWS_SETUP.md).

---

## Inicio rápido en 3 comandos

```bash
# 1. Comprueba Python, LilyPond 2.26, FFmpeg, PyCairo, PyAV y Manim
musnim doctor

# 2. Crea un proyecto nuevo listo para compilar (plantillas: minimal | pilot | expressive)
musnim new mi_estudio --title "Preludio en Do" --composer "J. S. Bach" --template pilot

# 3. Inspecciona el SVG/manifiesto y renderiza en 720p30
musnim inspect projects/studies/mi_estudio/score/mi_estudio.ly
manim render -qm projects/studies/mi_estudio/scenes/mi_estudio_demo.py MiEstudioDemo
```

*(Si prefieres no activar el `PATH` del entorno virtual, puedes usar el wrapper equivalente `python scripts/new_musnim_project.py mi_estudio`.)*

---

## Capacidades verificadas en `0.1.0`

| Capacidad | Módulos principales | Evidencia verificada |
|---|---|---|
| **Grabado semántico automático (Capa A + Capa B)** | `engraving.py`, `musnim.ily`, `svg_text.py`, `ledger_lines.py` | 1:1 SVG ↔ `.events.json` automático, **0 `<text>`** residuales (PyCairo), **0** líneas adicionales sin asignar |
| **Selectores y análisis divulgativo** | `selection.py`, `analysis.py`, `score_drawing_mobject.py` | `ScoreSelection`, `Spotlight`, `MotifBracket`, `HarmonicLabel`, `HarmonicRow`, `VoiceLeadingArrow`, `ExtractMotif` |
| **Escritura caligráfica estilo Manim** | `writing_plan.py`, `writing.py` | `write_score_frame`, `write_score`, `calligraphic_draw`, `ScorePlayer(..., mode="draw")` con restauración exacta de estilos |
| **Vistas paralelas sincronizadas** | `pitch_space.py`, `views.py` | `PianoKeyboardView` (con re-articulación visual en notas repetidas), `PitchClassCircleView` y `TonnetzView` |
| **Expresividad temporal, timbres y cámara** | `tempo_map.py`, `timeline.py`, `note_event_audio.py`, `camera.py`, `playback.py` | `TempoMap` (*rit./accel./caesura*), reloj *frame-locked* (`< 0.5` fr de deriva hasta 60 fps *Presto*), 5 timbres (`pure`, `piano_warm`, `harpsichord`, `strings`, `organ`), `ScoreCamera` |
| **Acústica exacta y QA audiovisual** | `ratios.py`, `audio.py`, `video_qa.py` | Razones `Fraction` (pitagórica/justa), `assess_media` / `inspect_with_ffprobe` |
| **Generador de proyectos y CLI** | `scaffold.py`, `cli.py` | `musnim new`, `musnim inspect`, `musnim doctor` en Python puro (sin importar Manim al iniciar) |

---

## Estudios y pilotos incluidos

- **Bach — Invención en Do mayor, BWV 772 (cc. 1–4):** `projects/studies/bach_bwv772` (análisis contrapuntístico, vistas paralelas y escritura caligráfica 720p30).
- **Chopin — Preludio en Do menor, op. 28 nº 20 (cc. 1–5):** `projects/studies/chopin_op28_20` (Capa B tipográfica, *ritardando* real con `TempoMap`, `piano_warm` y `ScoreCamera` 720p30).
- **Scarlatti — Sonata en Re menor, K. 141 (cc. 1–18):** `projects/studies/scarlatti_k141` (prueba de estrés *Presto* a `10.8` ataques/s, timbre `harpsichord` y re-articulación visual en 720p60).
- **Strauss — *Also sprach Zarathustra*, op. 30 (`ZAR-001`):** `projects/ZAR-001` (piloto fundacional de proporciones y afinación).

---

## Índice de documentación (`docs/musnim/`)

- **Arquitectura y estado:** [ARCHITECTURE.md](docs/musnim/ARCHITECTURE.md) · [CHECKLIST.md](docs/musnim/CHECKLIST.md) · [ROADMAP.md](docs/musnim/ROADMAP.md) · [CHANGELOG.md](docs/musnim/CHANGELOG.md) · [RELEASE_0_1_0.md](docs/musnim/RELEASE_0_1_0.md)
- **Instalación y paridad multiplataforma:** [MACOS_SETUP.md](docs/musnim/MACOS_SETUP.md) · [WINDOWS_SETUP.md](docs/musnim/WINDOWS_SETUP.md) · [CROSS_PLATFORM_VALIDATION.md](docs/musnim/CROSS_PLATFORM_VALIDATION.md)
- **Diseño técnico por hito:**
  - [M3_SEMANTIC_NOTES.md](docs/musnim/M3_SEMANTIC_NOTES.md) · [M3_PROGRESSIVE_SCORE_DRAWING.md](docs/musnim/M3_PROGRESSIVE_SCORE_DRAWING.md) · [M3_POLYPHONIC_LEDGERS.md](docs/musnim/M3_POLYPHONIC_LEDGERS.md)
  - [M3_AUTO_EVENTS_AND_LAYER_A.md](docs/musnim/M3_AUTO_EVENTS_AND_LAYER_A.md) · [M3_LAYER_B_TEXT_AND_DYNAMICS.md](docs/musnim/M3_LAYER_B_TEXT_AND_DYNAMICS.md)
  - [M3_ANALYSIS_AND_PLAYBACK.md](docs/musnim/M3_ANALYSIS_AND_PLAYBACK.md) · [M3_PARALLEL_VIEWS.md](docs/musnim/M3_PARALLEL_VIEWS.md) · [M3_CALLIGRAPHIC_WRITING.md](docs/musnim/M3_CALLIGRAPHIC_WRITING.md)
  - [M3_TEMPO_CAMERA_AUDIO.md](docs/musnim/M3_TEMPO_CAMERA_AUDIO.md) · [M3_PRESTO_STRESS_TEST.md](docs/musnim/M3_PRESTO_STRESS_TEST.md)
- **Calidad audiovisual:** [VIDEO_QA.md](docs/musnim/VIDEO_QA.md) · [VIDEO_REVIEW_2026-10-26.md](docs/musnim/VIDEO_REVIEW_2026-10-26.md) · [M3_VIDEO_REVIEW_2026-10-26.md](docs/musnim/M3_VIDEO_REVIEW_2026-10-26.md)
