# Vistas paralelas sincronizadas (`pitch_space.py` + `views.py`)

`musnim` desacopla la teoría y geometría del espacio de alturas de su representación gráfica en Manim, manteniendo el mismo patrón arquitectónico que `selection.py` y `timeline.py`:

- **`musnim.pitch_space` (Python puro, sin Manim):** conversión exacta de alturas científicas (incluyendo `##` y `bb`) a MIDI y clases de altura, geometría normalizada de teclado, círculo de clases de altura (cromático y de quintas), retícula triangular de Tonnetz con detección de tríadas mayores/menores, adaptador de estado temporal `TimelineStep → ActivePitchState` y puente pedagógico con `ratios.py`.
- **`musnim.views` (Manim):** tres Mobjects modulares (`PianoKeyboardView`, `PitchClassCircleView`, `TonnetzView`) que implementan `update_from_state(state: ActivePitchState)` y `clear()`.
- **`musnim.playback` (`ScorePlayer` + `bind_views`):** enlace directo en 1–2 líneas preservando la sincronización *frame-locked* (deriva ≤ 1 fotograma a 15/30/60 fps) y limpiando las vistas al finalizar la reproducción.

---

## 1. Núcleo teórico-geométrico (`musnim.pitch_space`)

```python
from musnim import (
    build_keyboard_layout,
    build_pitch_class_circle,
    build_tonnetz_layout,
    detect_triads,
    pitch_to_midi,
    relative_pitch_ratios,
)

# MIDI y equivalencias enarmónicas (incluyendo alteraciones dobles)
assert pitch_to_midi("Eb4") == pitch_to_midi("D#4") == 63
assert pitch_to_midi("F##4") == pitch_to_midi("G4") == 67

# Geometría normalizada de teclado
kb_layout = build_keyboard_layout(low="F1", high="C5")
key_c4 = kb_layout.key("C4")

# Círculo cromático o de quintas (vértices ordenados en sentido horario)
fifths = build_pitch_class_circle(mode="fifths", tonic="C", radius=1.2)
ordered_pcs = fifths.ordered_pitch_classes([0, 3, 7])  # (0, 7, 3)

# Red de Tonnetz (eje q = +7 semitonos, eje r = +4 semitonos)
tonnetz = build_tonnetz_layout(tonic="C", q_range=(-1, 3), r_range=(-1, 1))
active_tris = tonnetz.active_triangles([0, 3, 7])  # tríada menor Cm (Do–Mi♭–Sol)
assert (0, "minor") in detect_triads([0, 3, 7])

# Puente opcional pedagógico con ratios.py (modelo teórico exacto)
ratios = relative_pitch_ratios(["C3", "Eb4", "G4"], tuning="just")
# {'C3': Fraction(1, 1), 'Eb4': Fraction(6, 5), 'G4': Fraction(3, 2)}
```

> [!NOTE]
> Las razones `Fraction` expuestas mediante `relative_pitch_ratios` y `ActivePitchState.relative_ratios(...)` constituyen un **modelo teórico pedagógico** (afinación justa o pitagórica sobre `ratios.py`), no una medición empírica de interpretación orquestal.

---

## 2. Vistas paralelas en Manim (`musnim.views`) y enlace con `ScorePlayer`

Acoplar cualquiera de los tres visores a `ScorePlayer` requiere únicamente pasar `views=[...]` (o usar el helper `bind_views(*views, timeline=...)` dentro de `on_step`):

```python
from musnim import (
    PianoKeyboardView,
    PitchClassCircleView,
    ScorePlayer,
    TonnetzView,
)

keyboard = PianoKeyboardView(
    low="F1",
    high="C5",
    width=5.85,
    height=1.80,
    staff_colors={"rh": "#E6B450", "lh": "#D45668"},
)
tonnetz = TonnetzView(
    tonic="C",
    language="es",
    major_color="#E6B450",
    minor_color="#D45668",
)

player = ScorePlayer(
    self,
    score,
    events,
    dynamics=dynamics,
    bpm=54.0,
    staff_colors={"rh": "#E6B450", "lh": "#D45668"},
    views=[keyboard, tonnetz],
)
player.play_measures(1, 5, show_playhead=True, include_dynamics=True)
```

### Detalles de implementación destacados
- **Sin acumulación de deriva:** `update_from_state(state)` actualiza los Mobjects existentes *in-place* en el instante exacto de cada `TimelineStep` (sin crear ni destruir Mobjects ni añadir llamadas extra a `scene.play`), manteniendo el reloj *frame-locked* de `ScorePlayer` dentro de ≤ 1 fotograma a 30 fps.
- **Transformaciones seguras:** `PitchClassCircleView` calcula el polígono en vivo a partir de las posiciones actuales de sus 12 nodos (`get_center()`), por lo que puede escalarse o desplazarse libremente en cualquier composición.
- **Sostenimiento de ligaduras (`Tie`):** `active_pitch_state_from_step` resuelve el estado completo de notas activas desde `ScoreTimeline.active_notes_at(step.time_seconds)`, manteniendo encendidas teclas, nodos y triángulos mientras una nota continúa ligada o superpuesta en otra voz.
- **Limpieza automática:** al concluir `ScorePlayer.play(...)`, todas las vistas enlazadas ejecutan `clear()` automáticamente (`clear_views_on_end=True`).

---

## 3. Escenas de validación

1. **Piloto divulgativo 720p30 (Chopin op. 28 nº 20, cc. 1–5):**
   - Escena: `projects/studies/chopin_op28_20/scenes/chopin_op28_20_pilot.py` (`ChopinPrelude20PilotDemo`)
   - Renderizado: `.venv/bin/manim -qm projects/studies/chopin_op28_20/scenes/chopin_op28_20_pilot.py ChopinPrelude20PilotDemo`
   - QA técnico + contraste dinámico `ff` → `p`: `.venv/bin/python scripts/qa_chopin_pilot_video.py`
2. **Cápsula complementaria (Bach BWV 772, cc. 1–4):**
   - Escena: `projects/studies/bach_bwv772/scenes/bwv772_views_demo.py` (`BachInvention1ViewsDemo`)
   - Renderizado: `.venv/bin/manim -ql projects/studies/bach_bwv772/scenes/bwv772_views_demo.py BachInvention1ViewsDemo`
   - QA técnico: `.venv/bin/python scripts/qa_bwv772_views_video.py`
