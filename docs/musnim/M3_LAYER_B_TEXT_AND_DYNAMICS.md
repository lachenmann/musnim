# M3.4 — Capa B de notación: tipografía, dinámicas y resolución de `<text>` (issue #4)

Estado: VALIDADO EN MACOS (05-12-2026).
Rama: `feature/M3-layer-b-text-dynamics`, basada en `feature/ZAR-001-bootstrap`.

## 1. Hallazgo de la sonda y solución al issue #4 (`<text>` en Manim)

Manim Community 0.22 ignora nodos SVG `<text>`. La sonda real sobre LilyPond 2.26 comparó tres estrategias:

| Estrategia | `<text>` remanentes | Conserva `data-musnim-*` | Decisión |
| --- | --- | --- | --- |
| LilyPond `-dbackend=cairo -fsvg` | 0 | **No** (elimina todos los `output-attributes`) | Descartada |
| LilyPond `-fsvg -dmusic-strings-to-paths` | 18 (igual que `-fsvg`; ya vectoriza `DynamicText` y `LyricHyphen`, pero deja texto latino como `<text>`) | Sí | Insuficiente sola |
| **LilyPond `-fsvg` + posprocesado determinista en Python con PyCairo (`svg_text.py`)** | **0** | **Sí (100 %)** | **Elegida** |

### Cómo funciona `musnim.svg_text`

- PyCairo es dependencia obligatoria del propio Manim Community en **macOS, Windows y Linux**, sin herramientas externas ni binarios específicos de plataforma.
- Para SVG sin nodos `<text>` (M3.1, M3.2, Bach BWV 772), `outline_svg_text` devuelve el archivo original sin coste y sin importar `cairo`.
- Cuando existen nodos `<text>` (Capa B), cada `<text>`/`<tspan>` se traza in-place a curvas cúbicas Bézier (`<path d="M…C…Z"/>`) usando `cairo.RecordingSurface` a **escala 100×** con `HINT_STYLE_NONE` y `HINT_METRICS_OFF`, conservando intactos todos los wrappers `<g id="…" data-musnim-*>`, estilos (`bold`, `italic`), `text-anchor` y coordenadas.
- `LilyPondRenderer.render_score` (con `outline_text=True` por defecto) incluye la versión del vectorizador (`OUTLINER_VERSION`) en la clave de caché y entrega `<base>.outlined.svg` con **0 nodos `<text>`** y **0 advertencias** en `SVGMobject`.

## 2. Vocabulario de Capa B y API en `DrawingScore`

| Grob LilyPond | `data-musnim-role` | Enlace / metadatos | API en `DrawingScore` |
| --- | --- | --- | --- |
| `DynamicText` (`pp`..`ff`, `sfz`) | `dynamic` | `owner`, `subtype`, `text`, `measure`, `staff`, `voice`, `system` | `dynamics(...)`, `dynamics_for_notes(ids)` |
| `TupletNumber` (`3`, `5`, …) | `tuplet-number` | `owner` (notas del grupo), `subtype`, `text`, `measure` | `tuplet_numbers(...)`, `tuplets_for_notes(ids)` |
| `TupletBracket` | `tuplet-bracket` | `owner` (notas del grupo), `measure` | `tuplet_brackets(...)`, `tuplets_for_notes(ids)` |
| `BarNumber` (opt-in `\musnimBarNumbers`) | `bar-number` | `text`, `measure`, `system` | `bar_numbers(system=..., measure=...)` |
| `MetronomeMark` (`Largo`, negra = 48) | `tempo` | `text`, `measure`, `system` | `tempo_marks(system=..., measure=...)` |
| `TextScript` (`rit.`, `dolce`, …) | `text-script` | `owner`, `text`, `measure`, `staff`, `voice`, `system` | `text_scripts(...)`, `text_scripts_for_notes(ids)` |
| `LyricText` / `LyricHyphen` | `lyric` / `lyric-hyphen` | `owner` (notas de la sílaba), `text`, `measure`, `system` | `lyrics(...)`, `lyrics_for_notes(ids, include_hyphens=...)` |

### Retrocompatibilidad y opt-in

- `\musnimLayout` mantiene `\remove Bar_number_engraver` por defecto para conservar 100 % de compatibilidad con M3.1, M3.2 y BWV 772.
- `\musnimBarNumbers` habilita `Bar_number_engraver` de forma explícita cuando la partitura requiere números de compás.
- El manifiesto `.events.json` (`musnim.note-events.v0.3`) agrega listas opcionales `"dynamics"` y `"marks"`, leídas con `read_dynamic_events` y `read_mark_events`.
- `synthesize_scheduled_notes(..., dynamics=...)` escala suavemente la amplitud según el nivel dinámico activo solo cuando el usuario pasa `dynamics` (opt-in; `None` conserva exactamente el comportamiento previo).

## 3. Estudio de dominio público: F. Chopin, Preludio op. 28 nº 20 (cc. 1–5)

Ubicación: `projects/studies/chopin_op28_20/`.

- Partitura: `projects/studies/chopin_op28_20/score/chopin_op28_20_mm1_5.ly` (manifiesto 100 % auto-generado, sin JSON manual).
- Diagnóstico: `scripts/inspect_chopin_op28_20.py`.
- Escena Manim: `projects/studies/chopin_op28_20/scenes/chopin_op28_20_study_demo.py` (`ChopinPrelude20StudyDemo`).
- QA: `scripts/qa_chopin_op28_20_video.py`.

### Resultados verificados (05-12-2026)

- **Suite de pruebas (`pytest`):** **101 aprobadas** (91 previas + 10 nuevas de Capa B, `svg_text`, contraste dinámico en audio y contrato Chopin).
- **Regresiones ZAR-001 / M3.1 / M3.2 / BWV 772:** todos los diagnósticos en **OK**.
- **Diagnóstico Chopin op. 28 nº 20:** 131 notas emparejadas 1:1 (SVG ↔ JSON), 2 sistemas, 4 armaduras de Do menor (3 bemoles), 15 puntillos, 4 barras (`Beam`), 2 reguladores (`Hairpin`), dinámicas `['ff', 'p']`, 1 tempo (`Largo`), 1 `TextScript` (`rit.`), 4 números de compás (`2, 3, 4, 5`), **128 líneas adicionales asignadas / 0 sin asignar**, y **0 nodos `<text>` restantes**.
- **QA audiovisual:** `ChopinPrelude20StudyDemo.mp4` — **23,996 s**, 854 × 480, 15 fps, H.264/AAC, sin advertencias SVG; contraste dinámico medido en el PCM del MP4: **RMS `ff` / `p` = 2,59×** (~8,3 dB); fotogramas revisados confirmando legibilidad y alineación de `Largo (♩ = 48)`, `ff`, `p`, `rit.`, números de compás `2–5`, armaduras y acordes.
