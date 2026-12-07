# Arquitectura Musnim `0.1.0`

```text
               Manim Community 0.22.x (fork actualizable)
                                  |
                         extensions/musnim
        +-------------------------+-------------------------+
        |                                                   |
  Núcleo Python puro (CI sin Manim)             Capa Manim (carga perezosa PEP 562)
  - ratios.py           (acústica Fraction)     - score_drawing_mobject.py (DrawingScore)
  - engraving.py        (LilyPond + musnim.ily) - analysis.py              (Spotlight, HarmonicRow...)
  - svg_text.py         (PyCairo <text>->path)  - views.py                 (Keyboard, Circle, Tonnetz)
  - score_layers.py     (capas semánticas SVG)  - writing.py               (WriteScoreFrame, Draw)
  - ledger_lines.py     (líneas adicionales)    - camera.py                (ScoreCamera)
  - semantic_notes.py   (manifiesto .events)    - playback.py              (ScorePlayer)
  - selection.py        (ScoreSelection)
  - tempo_map.py        (rubato / caesura)
  - timeline.py         (reloj frame-locked)
  - pitch_space.py      (geometría + re-ataque)
  - writing_plan.py     (orden caligráfico)
  - note_event_audio.py (5 timbres + dinámicas)
  - video_qa.py         (ffprobe QA)
  - scaffold.py / cli.py (musnim new/inspect/doctor)
                                  |
                  projects/studies/* & projects/ZAR-001
                                  |
                      LilyPond 2.26.0 + Manim + FFmpeg
```

## Principios y contratos técnicos

1. **Separación estricta núcleo puro / capa Manim (PEP 562):**
   Hacer `import musnim` no importa Manim ni Cairo. Toda la aritmética racional, extracción de eventos, asociación de líneas adicionales, selección musical, `TempoMap`, reloj *frame-locked*, geometría de vistas, planificación de escritura, síntesis de audio, scaffolding y CLI corren en Python puro y se prueban en CI sobre Windows, macOS y Linux.
2. **Manifiesto automático 1:1 independiente del orden DOM:**
   `musnim.ily` etiqueta automáticamente cada cabeza de nota (`data-musnim-id`) y cada capa gráfica (`data-musnim-role`) en LilyPond 2.26.0 y genera `<base>.events.json` con inicios y duraciones exactas (`Fraction`), alturas, compases, pentagramas, voces, ligaduras, silencios, dinámicas y marcas.
3. **SVG 100 % vectorial (`0 <text>`):**
   `svg_text.py` vectoriza todo elemento `<text>` (dinámicas, números de compás, grupos irregulares, indicaciones de tempo/expresión y letras) a `<path>` mediante PyCairo con resolución multiplataforma de fuentes, evitando cualquier pérdida tipográfica en `SVGMobject` de Manim.
4. **Líneas adicionales exactas por geometría:**
   `ledger_lines.py` asocia cada segmento de `LedgerLineSpanner` a las cabezas que lo requieren tanto sobre `DrawingScore` como directamente sobre el SVG (`associate_ledgers_from_svg`), sin depender del signo del eje Y ni dejar segmentos huérfanos.
5. **Reloj *frame-locked* sin deriva acumulada:**
   `timeline.py` cuantiza cada espera y duración de animación a múltiplos enteros de fotograma (`frame_locked_step_budget`), manteniendo la deriva acumulada estrictamente `< 0.5` fotogramas incluso en pasajes *Presto* de `10+` ataques/s a 30 y 60 fps.
6. **Extensibilidad y sincronización *upstream*:**
   El núcleo de Manim Community permanece intacto salvo el aislamiento de `conftest.py` en la raíz del fork. Todo el código de Musnim vive en `extensions/musnim`, `projects/`, `scripts/` y `docs/musnim/`.
7. **Ética de audio externo:**
   La síntesis interna (`note_event_audio.py`) sirve para validación, análisis y demostración con 5 timbres musicales; las grabaciones externas autorizadas se conectan opcionalmente mediante `external_audio_path` en `ScorePlayer` y nunca se suben al repositorio público sin licencia verificable.
