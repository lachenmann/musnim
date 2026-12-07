# Módulo de análisis musical y reproducción reutilizable (`musnim`)

Estado: VALIDADO EN MACOS (05-12-2026).
Rama: `feature/musnim-analysis-primitives`, basada en `feature/ZAR-001-bootstrap`.

## Arquitectura desacoplada

- **Núcleo Python puro (testeable en CI sin Manim ni LilyPond):**
  - `musnim.selection`: `ScoreSelection`, `ScoreLayerIndex`, `parse_pitch_class`, `pitch_class_semitone`.
  - `musnim.timeline`: `ScoreTimeline`, `TimelineStep`, `CursorTrack`, `CursorKeyframe`, `frame_locked_step_budget`, `simulate_frame_locked_clock`.
- **Capa visual Manim:**
  - `musnim.score_drawing_mobject`: `DrawingScore.select(...)`, `DrawingScore.bundle(...)`, `SelectionBundle`.
  - `musnim.playback`: `ScorePlayer`.
  - `musnim.analysis`: `Spotlight` / `spotlight_animations` / `restore_spotlight`, `MotifBracket`, `HarmonicLabel` / `HarmonicRow`, `VoiceLeadingArrow`, `ExtractMotif`.

---

## 1. Selectores semánticos y empaquetado (`selection.py` + `DrawingScore.bundle`)

```python
sel = score.select(events)

# Filtros encadenables + álgebra de conjuntos (|, &, -)
subj = sel.by_staff("rh").window("sujeto-rh-do", 7)
imit = sel.by_staff("lh").window("sujeto-lh-do", 7)
both = subj | imit
leading_tones = sel.by_measures(3, 4).by_pitch_class("F#")  # enharmonic=False por defecto

# Acordes y extremos de altura exacta (pitch_to_ratio)
v7_v = sel.chord_at(3, 3)
soprano = v7_v.by_staff("rh").highest()
bass = v7_v.by_staff("lh").lowest()

# Empaquetado gráfico deduplicado (mobjects originales o clon profundo)
bundle = score.bundle(subj, include_shared_beams=True, include_slurs=True)
clone_vgroup = bundle.clone()
```

Filtros disponibles en `ScoreSelection`: `.by_staff`, `.by_voice`, `.by_measures`, `.by_beat_range`, `.by_alias`, `.by_ids`, `.by_pitch_class(..., enharmonic=...)`, `.by_system`, `.window(start_id, count)`, `.where(fn)`, `.chords(by_voice=...)`, `.chord_at(measure, beat)`, `.highest()`, `.lowest()`.

---

## 2. Reloj sin deriva y `ScorePlayer` (`timeline.py` y `playback.py`)

- `ScoreTimeline.from_events(...)` calcula ataques, liberaciones, silencios y `audio_spans` continuos para notas ligadas (`Tie`) usando fracciones exactas (`Fraction`), tanto sobre la partitura completa como sobre un rango `measure_range=(start, end)`.
- `frame_locked_step_budget(...)` garantiza deriva acumulada **≤ 1 fotograma** a 15, 30 y 60 fps (verificado en CI sobre 64+ semicorcheas).
- `ScorePlayer` elimina el código repetitivo de reproducción:

```python
player = ScorePlayer(
    self, score, events,
    rests=rests, dynamics=dynamics, bpm=60.0,
    selection_colors=[(subj, GOLD_C), (imit, BLUE_C)],
)
player.play_measures(1, 2, show_playhead=True, include_dynamics=True)
```

Soporta reproducción sobre partitura ya visible (`draw_progressively=False`, por defecto) o grabado progresivo (`draw_progressively=True`), cursor vertical por sistema (`playhead`), callback sincronizado `on_step(step, anims)` y preservación del contraste dinámico (`ff` → `p`) entre fragmentos separados mediante `gain_scale`.

---

## 3. Primitivas visuales de análisis (`analysis.py`)

1. **`Spotlight` / `spotlight_animations` / `restore_spotlight`:** atenúa la partitura restante y resalta una o varias `ScoreSelection` con paletas diferenciadas.
2. **`MotifBracket`:** llave horizontal sobre o bajo el bounding box de una `ScoreSelection` con validación de sistema único (lanza `LilyPondError` si cruza sistemas salvo `allow_cross_system=True`) y etiqueta `Text`/`MathTex`.
3. **`HarmonicLabel` y `HarmonicRow`:** fila de grados romanos alineados al centro geométrico de cada acorde sobre una línea base común, con prevención automática de solapamientos horizontales (`min_gap`).
4. **`VoiceLeadingArrow`:** arco Bézier curvo entre dos notas (por ID, alias o selección unitaria) con recorte automático de extremos (`clearance_scale`) para no tapar las cabezas.
5. **`ExtractMotif`:** clona profundamente el `SelectionBundle` sin mutar la partitura original y anima su traslado/escalado a una zona de comparación.

---

## 4. Cápsulas analíticas validadas (05-12-2026)

| Cápsula | Escena | QA técnico | Verificación adicional |
| --- | --- | --- | --- |
| Bach BWV 772 (contrapunto y motivos) | `projects/studies/bach_bwv772/scenes/bwv772_analysis_demo.py` (`BachInvention1AnalysisDemo`) | **20,6 s**, 854×480, 15 fps, H.264/AAC, 0 advertencias SVG | `ScorePlayer` (cc. 1–2 + cursor), `Spotlight`, `MotifBracket` (*Sujeto*, *Imitación*, *Inversión*) y `ExtractMotif` apilando sujeto vs inversión |
| Chopin op. 28 nº 20 (armonía y conducción) | `projects/studies/chopin_op28_20/scenes/chopin_op28_20_analysis_demo.py` (`ChopinPrelude20AnalysisDemo`) | **22,866 s**, 854×480, 15 fps, H.264/AAC, 0 advertencias SVG | `HarmonicRow` (12 grados romanos sincronizados en cc. 1–3), `VoiceLeadingArrow` (`Sol–La♭–Sol–Fa–Mi♭` y `Fa♯→Sol`), contraste audio MP4 **RMS `ff`/`p` = 2,68×** |

### Suite y regresiones

- `pytest`: **109 pruebas aprobadas** (101 previas + 8 nuevas en `test_analysis_and_playback.py`).
- Todos los diagnósticos de regresión (`verify_lilypond.py`, `inspect_semantic_notes.py`, `inspect_score_drawing.py`, `inspect_polyphonic_score.py`, `inspect_bwv772.py`, `inspect_chopin_op28_20.py`) y ambos QA analíticos en **OK**.
