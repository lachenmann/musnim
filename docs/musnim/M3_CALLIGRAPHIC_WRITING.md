# Escritura caligráfica musical estilo Manim (`writing_plan.py` + `writing.py` + `mode="draw"`)

`musnim` incorpora un motor de **escritura caligráfica progresiva** (contorno → relleno y trazos direccionales) pensado para construir partituras en vivo al estilo 3Blue1Brown, con sincronización *frame-locked* frente al audio polifónico y las vistas paralelas (`PianoKeyboardView`, `TonnetzView`, `PitchClassCircleView`).

La arquitectura mantiene estrictamente el desacople CI/Manim:

- **`musnim.writing_plan` (Python puro, sin Manim):** planifica de forma determinista y estrictamente deduplicada el armazón estructural (`frame_layers`) y la secuencia musical (`steps`), con soporte para orden `"chronological"`, `"by_voice"` y `"by_measure"`, líneas adicionales ordenadas desde el pentagrama hacia afuera y garantía de cobertura 100 % (`unscheduled_layer_ids == ()`).
- **`musnim.writing` (Manim):** animaciones caligráficas que manejan correctamente los glifos SVG de LilyPond (incluidos aquellos con `stroke_width == 0`), restaurando exactamente su `fill_opacity`, `stroke_width` y `stroke_opacity` originales al terminar (`CalligraphicDraw`, `DirectionalStrokeDraw`, `calligraphic_draw`, `write_score_frame` / `WriteScoreFrame`, `write_score`).
- **`musnim.playback` (`ScorePlayer(..., mode="draw")`):** ejecuta la escritura en vivo en el instante exacto de cada ataque musical sin introducir deriva acumulada (≤ 1 fotograma a 30 fps), conservando `mode="highlight"` como valor por defecto para 100 % de retrocompatibilidad.

---

## 1. Planificador en Python puro (`musnim.writing_plan`)

```python
from musnim import ScoreLayerIndex, build_score_writing_plan
from musnim.semantic_notes import read_note_events, read_rest_events

index = ScoreLayerIndex.from_svg(svg_path)
events = read_note_events(events_json)
rests = read_rest_events(events_json)

plan = build_score_writing_plan(
    index,
    events,
    rests=rests,
    order="chronological",   # "chronological" | "by_voice" | "by_measure"
    beam_trigger="first",    # "first" | "last"
    barlines_in_frame=True,
)
assert plan.unscheduled_layer_ids == ()
assert len(plan.all_scheduled_keys) == len(set(plan.all_scheduled_keys))
```

### Orden caligráfico garantizado
1. **Armazón (`frame_layers`), por sistema:** `staff` → `brace` / `bracket` / `system-bar` → `clef` → `key` → `meter` → `tempo` → `bar-number` → `barline` / `span-bar`.
2. **Paso musical (`steps`):** `rest` / `multi-measure-rest` → `accidental` → `ledger` (desde el pentagrama hacia afuera) → `notehead` → `dots` → `stem` → `flag` → `beam` (deduplicada) → `articulation` → `tie` / `slur` → `hairpin` → `tuplet-bracket` / `tuplet-number` → `text-script` → `dynamic` → `lyric` / `lyric-hyphen`.

---

## 2. Escritura caligráfica en Manim (`musnim.writing`) y `ScorePlayer(mode="draw")`

### Manejo exacto de glifos LilyPond con `stroke_width == 0`
La mayoría de los glifos SVG emitidos por LilyPond (cabezas, claves, alteraciones, dinámicas, texto vectorizado) tienen `fill_opacity = 1.0` y `stroke_width = 0.0`. `CalligraphicDraw` aplica un trazo temporal fino del mismo color durante la fase inicial (`0 → outline_fraction`), rellena suavemente el interior (`outline_fraction → 1.0`) y en `finish()` restaura exactamente el `fill_opacity`, `stroke_width` y `stroke_opacity` originales. Para elementos lineales (`staff`, `ledger`, `stem`, `beam`, `hairpin`, `barline`, `brace`), `DirectionalStrokeDraw` orienta los trazos horizontales de izquierda a derecha y restaura el estilo exacto al finalizar.

### Ejemplo 1 — Escritura didáctica sin audio (`write_score`)

```python
from musnim import write_score

# Construye primero el armazón y luego dibuja la mano derecha completa seguida de la izquierda
self.add(score)
self.play(write_score(score, events, rests=rests, order="by_voice", total_run_time=6.0))
```

### Ejemplo 2 — Armazón + escritura en vivo sincronizada con audio y vistas (`mode="draw"`)

```python
from musnim import PianoKeyboardView, ScorePlayer, TonnetzView, write_score_frame

self.add(score)
self.play(write_score_frame(score, run_time=2.0))

player = ScorePlayer(
    self,
    score,
    events,
    dynamics=dynamics,
    bpm=54.0,
    staff_colors={"rh": "#E6B450", "lh": "#D45668"},
    base_color="#F3EFE6",
    views=[keyboard, tonnetz],
)
player.play_measures(
    1, 5,
    mode="draw",
    max_anim_seconds=0.26,
    show_playhead=True,
    include_dynamics=True,
)
```

---

## 3. Pilotos 720p30 de validación

1. **Chopin op. 28 nº 20 (cc. 1–5, 720p30):**
   - Escena: `projects/studies/chopin_op28_20/scenes/chopin_op28_20_write_pilot.py` (`ChopinPrelude20WritePilotDemo`)
   - Renderizado: `.venv/bin/manim -qm projects/studies/chopin_op28_20/scenes/chopin_op28_20_write_pilot.py ChopinPrelude20WritePilotDemo`
   - QA: `.venv/bin/python scripts/qa_chopin_write_pilot_video.py`
2. **Bach BWV 772 (cc. 1–4, 720p30):**
   - Escena: `projects/studies/bach_bwv772/scenes/bwv772_write_views_demo.py` (`BachInvention1WriteViewsDemo`)
   - Renderizado: `.venv/bin/manim -qm projects/studies/bach_bwv772/scenes/bwv772_write_views_demo.py BachInvention1WriteViewsDemo`
   - QA: `.venv/bin/python scripts/qa_bwv772_write_views_video.py`
