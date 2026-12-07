# ZAR-001 — Reducción analítica (*Particell* en 3 pentagramas, cc. 1–21)

## 1. Fuente primaria y alcance editorial

- **Obra:** Richard Strauss (1864–1949), *Also sprach Zarathustra*, Op. 30 (1896), *Einleitung* (*Sonnenaufgang* / *Amanecer*), compases **1–21**.
- **Edición histórica de referencia:** Joseph Aibl Verlag, Múnich, 1896 (plancha 2859, dominio público; entrada IMSLP `IMSLP19119-PMLP12187`).
- **Compás, armadura y tempo:** `4/4` (`C`), sin armadura (centro tonal de `Do`), indicación *Sehr breit*.
- **Archivo fuente LilyPond:** `projects/ZAR-001/score/zarathustra_particell_mm1_21.ly` (con `\include "musnim.ily"`, extracción 100 % automática de `.events.json`, cero manifiestos escritos a mano).

> **Nota editorial:** Esta partitura es una **reducción analítica funcional (*Particell*)** diseñada para el estudio armónico, motívico y audiovisual en `musnim`. Preserva la cronología exacta de los 21 compases, el esqueleto interválico del *Naturmotiv*, el intercambio modal `Do M ↔ Do m`, el giro a `La menor` en el c. 15, el ascenso secuencial de los cc. 16–20 y el corte orquestal sobre el órgano sostenido en el c. 21, simplificando redobles/trémolos y doblamientos orquestales a bloques legibles en pantalla 16:9. La edición filológica completa por instrumento transpositor continúa rastreada en el Issue #3.

---

## 2. Arquitectura funcional en 3 pentagramas

| Pentagrama | ID `staff` / `voice` | Clave | Instrumentación agrupada | Función analítica en `musnim` |
|---|---|---|---|---|
| **1. *Naturmotiv*** | `trumpets` / `motif` | Sol | 4 trompetas en Do (y voz superior del ascenso en cc. 16–21) | Aísla las tres exposiciones temáticas `Do4–Sol4–Do5` (`0 → 7 → 12` semitonos, razones `2:3:4`) y la línea melódica culminante para aplicar `Spotlight` y `MotifBracket` sin mezclar acordes de relleno. |
| **2. Masa armónica** | `harmony` / `chords` | Sol | Maderas, trompas, trombones y cuerdas medias/agudas | Presenta bloques acordales desnudos sin trémolos pianísticos, haciendo visible el choque modal `Mi♮ ↔ Mi♭` (PC 4 vs. PC 3), el giro sorpresivo a `La menor` (c. 15) y la expansión cadencial (cc. 16–20). |
| **3. Cimiento** | `foundation` / `timpani` + `pedal` | Fa | **Voz 1 (`timpani`):** timbales (`Do3–Sol2`)<br>**Voz 2 (`pedal`):** órgano pedal, contrabajos y contrafagot | Separa los ataques percusivos en corcheas `Do–Sol` de los cc. 8, 12 y 19–21 del pedal sostenido mediante ligaduras de prolongación (`Tie`) continuas, incluido el solo final de órgano en la segunda mitad del c. 21. |

### Decisiones de registro y simplificación rítmica
1. **Pedal grave en `Do2` (`c,`):** el órgano (32'+16') y los contrabajos reales suenan en `Do1`/`Do0` (`32.7` / `16.4 Hz`); en el *Particell* se escribe en `Do2` (`c,`) —y en octava `<c, c>` en los *tutti* `ff`/`fff`— para mantener dos líneas adicionales limpias bajo clave de Fa y buena audibilidad en síntesis doméstica (`piano_warm`).
2. **Trémolos y redobles:** los trémolos de cuerdas y redobles de bombo/timbal se reducen a valores tenidos con ligaduras de prolongación (`Tie`) en `harmony`/`pedal`, reservando el movimiento de corcheas para los golpes reales de timbales (`Do–Sol`) en los cc. 8, 12, 19 y 20.
3. **Articulación lombarda del choque modal:** las entradas `Do M → Do m` (c. 7), `Do m → Do M` (c. 11) y `Mi → La` (c. 15) conservan el gesto característico de semicorchea ligada a figura larga (`16` + `8.~` + `2.`), legible en el grabado y preciso en el reloj *frame-locked*.
4. **Partición en 5 sistemas por frase (`\break`):**
   - **Sistema 1 (cc. 1–4):** Pedal grave de `Do` (*pp* → *cresc.*).
   - **Sistema 2 (cc. 5–8):** Exposición 1 — *Naturmotiv* + `Do M → Do m` + Timbales.
   - **Sistema 3 (cc. 9–12):** Exposición 2 — *Naturmotiv* + `Do m → Do M` + Timbales.
   - **Sistema 4 (cc. 13–16):** Exposición 3 — *Naturmotiv* + giro sorpresivo a `La menor` (c. 15) e inicio del ascenso (c. 16).
   - **Sistema 5 (cc. 17–21):** Ascenso cadencial (*molto cresc.*, cc. 17–20) y llegada *tutti* `Do mayor` (*fff*) con órgano sostenido (c. 21).

---

## 3. Mapa compás por compás (cc. 1–21)

| Compases | Sistema | Evento estructural | Armonía / alturas clave | Dinámica |
|---|---:|---|---|---|
| **1–4** | 1 | Pedal grave de `Do` (Órg. / Cb. / Cfg.) | Pedal `Do2` ligado 4 compases | `pp` → `cresc.` |
| **5–6** | 2 | **Exposición 1:** *Naturmotiv* en trompetas | `Do4` (2 t.) – `Sol4` (2 t.) – `Do5` (4 t.) | `p` → `cresc.` |
| **7** | 2 | Irrupción modal 1 | **Do mayor** (`Mi♮`, PC 4) → **Do menor** (`Mi♭`, PC 3) | `ff` |
| **8** | 2 | Respuesta de timbales | Alternancia `Do3–Sol2` (8 corcheas) sobre pedal `Do2` | `ff` / `p` |
| **9–10** | 3 | **Exposición 2:** *Naturmotiv* en trompetas | `Do4–Sol4–Do5` | `mf` → `cresc.` |
| **11** | 3 | Irrupción modal 2 (inversa) | **Do menor** (`Mi♭`, PC 3) → **Do mayor** (`Mi♮`, PC 4) | `ff` |
| **12** | 3 | Respuesta de timbales | Alternancia `Do3–Sol2` (8 corcheas) sobre pedal `Do2` | `ff` / `p` |
| **13–14** | 4 | **Exposición 3:** *Naturmotiv* en trompetas | `Do4–Sol4–Do5` | `f` → `cresc.` |
| **15** | 4 | Giro sorpresivo submediante | `Mi5` → `La5` sobre **La menor (`vi`)**, bajo `La1/La2` | `ff` |
| **16–17** | 4–5 | Inicio del ascenso secuencial | `IV` (`Fa M`) → `I6` (`Do/Mi`) → `ii7` (`Re m7`) → `V` (`Sol M`) | `ff` |
| **18–20** | 5 | Expansión cadencial (*molto cresc.*) | `I6 – IV – I6/4 – V7` con timbales intensificados | `ff` → *molto cresc.* |
| **21** | 5 | **Clímax *tutti* + órgano solo** | **Do mayor (`I`)** *fff* (t. 1–2) → corte orquestal; órgano sostiene `<Do2 Do3>` (t. 3–4) | `fff` |
