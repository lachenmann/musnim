# M3 — Prueba de estrés *Presto* en `musnim` (Scarlatti K. 141)

## 1. Objetivo y laboratorio musical

Para someter el motor completo de `musnim` —reloj *frame-locked*, escritura caligráfica (`mode="draw"`), teclado paralelo (`PianoKeyboardView`), síntesis `"harpsichord"` y cámara analítica (`ScoreCamera`)— a condiciones reales de alta velocidad, se incorporó el estudio de dominio público de la **Sonata en Re menor, K. 141 (L. 422), cc. 1–18** de Domenico Scarlatti:

- **Fuente LilyPond:** `projects/studies/scarlatti_k141/score/scarlatti_k141_mm1_18.ly` (3/8, Re menor, `Allegro`, 3 sistemas equilibrados de 6 compases, extracción 100 % automática de `.events.json` vía `musnim.ily`, `0` nodos `<text>` residuales y `0` líneas adicionales sin asignar).
- **Densidad de ataques:** 172 notas (`RH = 103`, `LH = 69`), 28 silencios, 17 barras, 8 alteraciones (`C#`), 14 *staccatos*, 2 ligaduras, dinámicas en terraza barroca (`f` → `mf` → `f`) y acordes con *acciaccatura* española (`<bes, cis d g>`).
- **Régimen temporal *Presto*:** negra con puntillo = `108 BPM` (`162 qBPM`), equivalente a **`92.6 ms` por semicorchea (`10.8` ataques/s)** con **63 pasos de notas repetidas consecutivas** (rachas de 6 ataques idénticos seguidos sobre `D5`, `F5`, `E5`, `A5`, `D4`, `F4`, `E4`, `A4`).

---

## 2. Cuellos de botella detectados y endurecimientos aplicados

| Área | Cuello de botella en *Presto* (`~92.6 ms`/ataque) | Solución implementada |
|---|---|---|
| **Cuantización del reloj** (`timeline.py`) | `frame_locked_step_budget` devolvía `wait_before` sin redondear a múltiplos de fotograma; cuando el hueco era `0.5–1.0` fotogramas (`~18–29 ms` a 30 fps), Manim emitía advertencias repetidas de `Scene.wait() too short` en cada compás. | `wait_before` se cuantiza directamente a múltiplos exactos de fotograma (`max(1, round(gap * fps)) / fps`), preservando deriva acumulada `< 0.5` fotogramas y eliminando toda advertencia de sub-fotograma. |
| **Notas repetidas en vistas paralelas** (`pitch_space.py`, `playback.py`, `views.py`) | Con 6 semicorcheas consecutivas sobre la misma altura (`D5 × 6`), el estado activo solo reportaba `active_midis`, haciendo que la tecla pareciera estática (indistinguible de una nota ligada o tenida). | `ActivePitchState` incorpora `attack_midis`, `sustained_midis`, `retriggered_midis` y `retrigger_counts`, alimentados paso a paso desde `ScorePlayer.play`. `PianoKeyboardView` alterna en cada re-ataque consecutivo entre un destello marfil-oro luminoso (`+58 % #FFFDF0`, borde blanco `2.6`) y un cobre saturado (`+42 % #7C320B`), diferenciándolo tanto de ataques nuevos como de notas ligadas/sostenidas (`opacity = 0.84`). |
| **Escritura caligráfica en presupuestos de 1–5 fotogramas** (`writing.py`) | En *Presto*, cada paso dispone de solo 2–3 fotogramas a 30 fps (o 5–6 a 60 fps); un `outline_fraction` alto o `lag_ratio` amplio podía dejar trazos incompletos o sin relleno perceptible. | `calligraphic_draw` comprime automáticamente `outline_fraction` y `lag_ratio` cuando `run_time <= 0.11 s` (`<= 0.40`) y `<= 0.05 s` (`<= 0.30`, `lag_ratio = 0.0`), garantizando trazo limpio y restauración exacta de `fill_opacity`/`stroke_width` al terminar. |
| **Síntesis `"harpsichord"` en ráfagas rápidas** (`note_event_audio.py`) | En ráfagas repetidas de `~92 ms` combinadas con acordes de 5 notas, envolventes largas difuminaban las repeticiones o introducían pequeños chasquidos y desvío de continua (DC). | Perfil `"harpsichord"` endurecido para notas cortas (`<= 0.14 s`): ataque rápido (`3.5 ms`), micro-articulación de separación (`4 ms`), liberación en coseno elevado (*anti-click*) y eliminación explícita de offset DC antes de la normalización (`0.94`). |
| **Encuadre de cámara** (`scarlatti_k141_presto_demo.py`) | Al acercar `ScoreCamera` sobre partitura + teclado, el encabezado superior podía rozar el borde superior del fotograma 720p. | Transición coordinada `camera.focus_mobjects_animation([score, keyboard, legend])` + `FadeOut(header_group)` al iniciar el *Presto*, y `camera.reset_animation()` + `FadeIn(header_group)` al cierre. |

---

## 3. Comportamiento a 30 fps vs. 60 fps

Medido con `scripts/inspect_scarlatti_k141.py` sobre los 104 pasos reales de K. 141 (`162 qBPM`, duración musical exacta `10.000 s` a tempo constante) y validado en `extensions/musnim/tests/test_presto_stress.py` hasta `200 qBPM` (`75 ms`/ataque):

| Frecuencia | Fotogramas por semicorchea (`92.6 ms`) | Deriva máxima del reloj | Presupuesto de 1 fotograma | Duración final simulada | Experiencia visual |
|---|---:|---:|---:|---:|---|
| **30 fps** | `2.78` frames | `14.81 ms` (`0.44` fr) | `33.33 ms` | `10.000 s` | Sincronizado sin deriva; 2–3 frames por nota (trazo caligráfico comprimido). |
| **60 fps** | `5.56` frames | `7.41 ms` (`0.44` fr) | `16.67 ms` | `10.000 s` | Fluidez óptima: 5–6 frames por nota permiten leer con nitidez el trazo en vivo, el desplazamiento del cabezal y el pulso alternado de re-articulación en el teclado. |

**Recomendación práctica:** usar **60 fps** (`--fps 60`) para pasajes *Allegro molto* / *Presto* con densidad `>= 8` ataques/s; **30 fps** sigue siendo totalmente seguro y libre de deriva acumulada para borradores rápidos o pasajes moderados.

---

## 4. Validación del piloto 720p60 y QA técnico

- **Escena:** `projects/studies/scarlatti_k141/scenes/scarlatti_k141_presto_demo.py` (`ScarlattiK141PrestoDemo`)
- **Video generado:** `media/videos/scarlatti_k141_presto_demo/720p60/ScarlattiK141PrestoDemo.mp4`
- **Diagnóstico (`scripts/inspect_scarlatti_k141.py`):** 172 notas 1:1 (SVG ↔ JSON), 0 `<text>`, 0 líneas adicionales sin asignar, 3 sistemas `(1, 2, 3)`, 63 pasos de re-ataque (racha máx. = 6).
- **QA técnico (`scripts/qa_scarlatti_k141_video.py`):**
  - Resolución y cadencia: `1280×720 @ 60.042 fps` (H.264 / AAC).
  - Duración: `14.390 s` frente a `14.385 s` esperados (`+5 ms` de diferencia total sobre 158 animaciones).
  - Audio PCM: `peak = 0.6646`, `rms = 0.1078`, `dc = 0.000035`, `clipped = 0.0000 %`.
  - Contraste en terraza barroca (`f` cc. 1–6 vs. `mf` cc. 10–15): `ratio = 1.27x`.
- **Inspección visual de alta densidad:** se extrajeron 9 fotogramas consecutivos cada `0.05 s` durante la ráfaga inicial de `D5 × 6` (c. 1), hoja de contacto completa y fotograma final, confirmando alternancia inequívoca en la tecla `D5` (oro → cobre profundo → marfil luminoso → cobre → marfil), trazos caligráficos limpios bajo las barras de semicorchea, encuadre sin recortes y restauración total al finalizar.
