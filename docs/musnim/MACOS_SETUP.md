# Musnim — Instalación y validación en macOS

El flujo es el mismo que en Windows (`WINDOWS_SETUP.md`), con un
bootstrap Bash equivalente que también sirve como punto de partida en Linux.

## Requisitos (Homebrew)

    brew install uv lilypond ffmpeg cairo pango pkgconf
    brew install --cask mactex-no-gui   # o BasicTeX + dvisvgm

pycairo no publica wheels para macOS: `uv sync` lo compila con meson
contra la cairo de Homebrew. Por eso `cairo`, `pango` y `pkgconf` son
obligatorios antes del primer `uv sync`.

## Instalación

    git clone https://github.com/lachenmann/musnim.git
    cd musnim
    git remote add upstream https://github.com/ManimCommunity/manim.git
    git switch --track origin/feature/M3-score-drawing
    ./scripts/bootstrap_unix.sh

El script instala Python 3.12 con uv, sincroniza el fork de Manim,
instala Musnim en modo editable con `--no-deps`, corre las pruebas y
comprueba `latex`, `dvisvgm`, `ffmpeg` y `lilypond` (o `MUSNIM_LILYPOND`).
Con `--render` genera además el MP4 480p15 de ZAR-001.

## Diagnósticos y render

    .venv/bin/python scripts/verify_lilypond.py
    .venv/bin/python scripts/inspect_semantic_notes.py
    .venv/bin/python scripts/inspect_score_drawing.py

    .venv/bin/python -m manim --disable_caching -ql projects/ZAR-001/scenes/score_drawing_demo.py AnimatedScoreDrawingDemo
    .venv/bin/python -m manim --disable_caching -ql projects/ZAR-001/scenes/semantic_notes_demo.py SemanticNotesDemo
    .venv/bin/python -m manim --disable_caching -ql projects/ZAR-001/scenes/semantic_notes_sustain_demo.py SemanticNotesSustainDemo
    .venv/bin/python -m manim --disable_caching -qm projects/ZAR-001/scenes/zarathustra_pitagorico.py ZarathustraPitagorico

    .venv/bin/python scripts/qa_score_drawing_video.py
    .venv/bin/python scripts/qa_semantic_notes_video.py
    .venv/bin/python scripts/qa_sustained_notes_video.py
    .venv/bin/python scripts/qa_zar001_video.py

pydub emite `SyntaxWarning: invalid escape sequence` con Python 3.12.
Son avisos de la dependencia, no de Musnim; se pueden silenciar con
`PYTHONWARNINGS=ignore::SyntaxWarning`.

## Primera validación completa en macOS — 05-12-2026

Commit base: `db5276da` (`feature/M3-score-drawing`).

| Componente | Versión |
| --- | --- |
| macOS | 27.2.1, Apple Silicon (arm64) |
| Python (uv) | 3.12.16 |
| Manim | fork 0.22.0 editable |
| LilyPond | 2.26.0 (Guile 3.0, Homebrew) |
| TeX | TeX Live 2026, pdfTeX 1.40.29, dvisvgm 3.6 |
| FFmpeg / PyAV | 9.1 / 16.1.0 |

### Pruebas y diagnósticos estructurales

- [x] `pytest`: **65 pruebas aprobadas**.
- [x] `verify_lilypond.py`: SVG con las tres notas; orden gráfico
      `g-1, c-1, c-2` distinto del musical `c-1, g-1, c-2`, igual que en Windows.
- [x] `inspect_semantic_notes.py`: tres cabezas accesibles por ID musical
      (0,555 × 0,463; 0,555 × 0,463; 0,586 × 0,463).
- [x] `inspect_score_drawing.py`: **OK** con pentagrama, clave, compás,
      línea adicional, tres plicas, barra final y tres cabezas.
      Distancia horizontal línea adicional–Do4: **0,000**.

Las geometrías coinciden con el registro de Windows del 26-10-2026 con
diferencias ≤ 0,02 unidades de Manim. La única diferencia mayor es la altura de
`draw-meter` (1,712 frente a 0,894), que corresponde al cambio posterior a
4/4 numérico apilado, no a la plataforma.

### Render y QA técnico

| Escena | Calidad | Duración | Resultado |
| --- | --- | --- | --- |
| AnimatedScoreDrawingDemo | 480p15 | 20,032 s | OK, H.264/AAC |
| SemanticNotesDemo | 480p15 | 19,029 s | OK, H.264/AAC |
| SemanticNotesSustainDemo | 480p15 | 20,032 s | OK, H.264/AAC |
| ZarathustraPitagorico | 720p30 | 79,164 s | OK, H.264/AAC |

Las duraciones son idénticas a las de los renders de Windows.
Ningún log contiene advertencias de SVG ni nodos `<text>` omitidos: los
cuatro SVG de LilyPond generados contienen **0** elementos `<text>`. La
única advertencia es la de FFmpeg `Some options were not used: {'shortest': '1'}`,
no bloqueante y también presente en Windows.

### Audio

El audio decodificado de `AnimatedScoreDrawingDemo` (PCM mono 48 kHz,
16 bits) tiene **961 536 muestras**, igual que en Windows. Su SHA-256
(`9a0461cc…22c3d`) difiere del de Windows (`d089ce50…145f2a`),
como era de esperar si cambia la versión del codificador AAC de FFmpeg/PyAV.
El contenido espectral coincide con el calendario:

| Tramo | Pico medido | Esperado |
| --- | --- | --- |
| 2–6 s | 130,8 Hz | Do3 ≈ 131 Hz |
| 8,5–10,5 s | 261,5 Hz | Do4 ≈ 262 Hz |
| 11,5–13,5 s | 392,5 Hz | Sol4 ≈ 392 Hz |
| 15–19 s | 523,2 Hz | Do5 ≈ 523 Hz |

La identidad bit a bit del audio sigue siendo una prueba válida *dentro de
una misma plataforma y versión de codificador*. Para comparar plataformas
conviene contrastar muestras y espectro, no el hash.

### Inspección visual por fotogramas

- [x] Dibujo progresivo: las cinco líneas del pentagrama (≈2 s), 4/4
      trazado por contornos (≈5 s), Do4 con su línea adicional (8,5 s)
      y resaltado naranja (9 s), Sol4 (12 s), Do5 (15 s), fórmula
      2:3:4 en banda propia y barra final (17,6–19,8 s).
- [x] Notas sostenidas: cada cabeza permanece iluminada durante su
      sonido y se apaga al final (9 / 10,9 / 12 / 13,9 / 15 / 19,5 s).
- [x] ZAR-001 720p30: título, partitura del motivo, MathTex
      10:12:15 y 4:5:6 legibles; los fotogramas a 27,5, 32,5 y 65,5 s
      caen dentro de fundidos secuenciales, sin doble exposición.

**Conclusión:** el flujo LilyPond → SVG → Manim → MP4 de M1/M3 es portable
a macOS sin cambios en el código. Queda pendiente repetir el render en Linux.
