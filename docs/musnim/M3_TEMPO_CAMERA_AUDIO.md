# Expresividad temporal, timbres y cámara analítica (`tempo_map.py`, `note_event_audio.py`, `camera.py`)

`musnim` amplía la reproducción sincronizada (`ScorePlayer`) y la escritura caligráfica (`mode="draw"`) con tres módulos desacoplados:

- **`musnim.tempo_map` (Python puro, sin Manim):** mapeo monótono y analíticamente reversible `beat ↔ seconds` con curvas de tempo constantes, rampas suaves (`ritardando`/`accelerando`), calderones (`fermata`), respiraciones (`caesura`) y anclas externas (`TempoMap.from_anchors`).
- **`musnim.note_event_audio` (NumPy puro):** perfiles de timbre expresivo (`"piano_warm"`, `"harpsichord"`) preservando `"pure"`/`"default"` sin cambios y con protección anti-clipping.
- **`musnim.camera` (`ScoreCamera`, Manim `MovingCameraScene`):** encuadre editorial 16:9 por selección, sistema o rango de compases, con seguimiento automático opt-in en `ScorePlayer` (`follow_systems=True`).

---

## 1. Mapa de tiempos variable (`musnim.tempo_map`)

```python
from musnim import TempoMap

# 1. Tempo constante (retrocompatible)
steady = TempoMap.constant(60.0)

# 2. Curva expresiva: Largo firme, ritardando en c. 4, respiración y eco p en c. 5
expressive = (
    TempoMap.constant(54.0)
    .with_ramp(12.0, 16.0, target_bpm=32.0)   # ritardando analítico en c. 4
    .with_caesura(16.0, pause_seconds=0.40)   # respiración antes del c. 5
    .with_tempo_change(16.0, bpm=46.0)        # eco reposado en p
)

# Reversibilidad exacta: beat -> seconds -> beat
t = expressive.beat_to_seconds(14.5)
assert abs(expressive.seconds_to_beat(t) - 14.5) < 1e-8

# 3. Anclas externas (ej. tiempos de una interpretación o pista autorizada)
anchored = TempoMap.from_anchors([(0, 0.0), (4, 4.35), (8, 9.10), (12, 13.80)])
```

> [!NOTE]
> `ScorePlayer.play(...)` también admite `external_audio_path` y `external_audio_offset` para sincronizar una escena con una pista de audio externa sin incluir grabaciones externas en el repositorio.

---

## 2. Perfiles de timbre en `note_event_audio.py`

| Perfil (`timbre`) | Carácter sonoro | Uso recomendado |
|---|---|---|
| `"pure"` / `"default"` | Sintetizador aditivo didáctico original (4 parciales) | Pruebas FFT, demostraciones acústicas y retrocompatibilidad |
| `"piano_warm"` | Ataque suave de martillo, decaimiento dependiente del registro y parciales agudos sensibles a la dinámica (`ff` más brillante que `p`) | Repertorio pianístico romántico/clásico (ej. Chopin op. 28 nº 20) |
| `"harpsichord"` | Pulsación rápida y brillante con decaimiento vivo | Contrapunto barroco (ej. Bach BWV 772) |

Todos los perfiles respetan cadenas de ligaduras (`Tie`) mediante `resolve_tied_audio_spans` (sin re-ataques falsos) y normalizan por techo anti-clipping (`max(abs(x)) <= 1.0`) conservando el contraste dinámico `ff` → `p`.

---

## 3. Cámara analítica (`musnim.camera.ScoreCamera`)

```python
from manim import MovingCameraScene
from musnim import ScoreCamera, ScorePlayer, TempoMap, write_score_frame

class MiEscenaExpresiva(MovingCameraScene):
    def construct(self):
        camera = ScoreCamera(self, min_width=4.0, default_padding=0.42)
        self.add(score)
        self.play(write_score_frame(score, run_time=1.8))

        # Zoom suave al Sistema 1 (incluyendo su HarmonicRow)
        camera.focus_system(score, 1, include_mobjects=[harmonic_row_1], run_time=0.95)

        player = ScorePlayer(
            self,
            score,
            events,
            dynamics=dynamics,
            tempo_map=expressive,
            timbre="piano_warm",
            sample_rate=44100,
            camera=camera,
        )
        player.play_measures(
            1, 5,
            mode="draw",
            follow_systems=True,
            camera_extra_by_system={1: [harmonic_row_1], 2: [harmonic_row_2]},
        )

        # Retorno elegante al plano general
        camera.reset(run_time=1.0)
```

---

## 4. Piloto expresivo 720p30 de validación

- **Escena:** `projects/studies/chopin_op28_20/scenes/chopin_op28_20_expressive_pilot.py` (`ChopinPrelude20ExpressivePilotDemo`)
- **Renderizado:** `.venv/bin/manim -qm projects/studies/chopin_op28_20/scenes/chopin_op28_20_expressive_pilot.py ChopinPrelude20ExpressivePilotDemo`
- **QA técnico + expresivo (`rit.`, `caesura` y `ff`/`p`):** `.venv/bin/python scripts/qa_chopin_expressive_pilot_video.py`
