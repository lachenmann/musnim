# Validación y paridad multiplataforma de Musnim (macOS · Windows · Linux)

Este documento consolida la auditoría del CI general en PR #1, el endurecimiento multiplataforma (`svg_text.py`, `engraving.py`, `video_qa.py`, `bootstrap_*`), las instrucciones reproducibles para Windows y Linux, los criterios explícitos de paridad y la línea base medida en macOS (`arm64`).

---

## 1. Auditoría de la falla de CI general en PR #1

### Evidencia
- **Workflow afectado:** `.github/workflows/ci.yml` (`CI`) en PR #1 (`feature/ZAR-001-bootstrap` → `main`).
- **Runs auditados:** `47605345852` (commit `ebc941a6`) y `47597770254` (commit `8508b0de`).
- **Resultado:** los 13 jobs de la matriz (`ubuntu-22.04`, `macos-latest`, `macos-15-intel`, `windows-latest` × Python `3.11`–`3.14`) fallaron en el paso `Run tests` durante la fase de recolección de `pytest`:
  ```text
  ERROR collecting extensions/musnim/tests/test_analysis_and_playback.py
  ... (17 módulos de extensions/musnim/tests/)
  E   ModuleNotFoundError: No module named 'musnim'
  ```

### Causa raíz y veredicto
- **Causa raíz (introducida por la estructura de `extensions/musnim`):** el `pyproject.toml` raíz de Manim CE 0.22.0 no restringe `testpaths`, por lo que `uv run python -m pytest` (en `.github/workflows/ci.yml`) recorre recursivamente el repositorio y descubre `extensions/musnim/tests/test_*.py`. Dado que `uv sync --all-extras --locked` instala únicamente `manim` desde el lockfile raíz (y no `extensions/musnim`), `extensions/musnim/src` no estaba en `sys.path` y `pytest` abortaba en recolección antes de ejecutar siquiera los tests de Manim.
- **Corrección aplicada sin tocar el núcleo de Manim:** se añadió [`extensions/musnim/tests/conftest.py`](../../extensions/musnim/tests/conftest.py), que inserta `extensions/musnim/src` en `sys.path` cuando `pytest` se invoca desde la raíz del repositorio. Verificado localmente simulando el entorno del CI raíz (`pytest extensions/musnim/tests -n auto --dist=loadfile` sin `lilypond` en `PATH`): **100 % de colección limpia y 0 fallos** (solo 4 tests de integración LilyPond marcados como *skipped* cuando falta el binario).
- **Nota sobre el workflow `Dependent Issues` (`startup_failure`, ej. run `47605343801` / `47669430740`):** es un workflow heredado del upstream de Manim CE (`.github/workflows/dependent-issues.yml` sobre `pull_request_target` con `z0al/dependent-issues@v1`) que falla en arranque en forks por permisos/política del repositorio; no proviene de Musnim ni requiere parchear Manim.

---

## 2. Guía paso a paso: Windows (`D:\Proyectos\musnim`, PowerShell)

1. **Ubicar el repositorio y fijar `MUSNIM_LILYPOND` en `D:` (independiente de instalaciones en `C:`):**
   ```powershell
   cd D:\Proyectos\musnim
   git fetch --all
   git checkout feature/cross-platform-hardening   # o feature/ZAR-001-bootstrap tras el merge
   git pull

   # Si aún no está instalado LilyPond 2.26.0 en D:, usa:
   # .\scripts\install_lilypond_windows.ps1 -InstallRoot "D:\Proyectos\.tools\lilypond-2.26.0"

   $env:MUSNIM_LILYPOND = "D:\Proyectos\.tools\lilypond-2.26.0\bin\lilypond.exe"
   ```
   > `_locate_lilypond` y `bootstrap_windows.ps1` priorizan estrictamente `$env:MUSNIM_LILYPOND` (incluso apuntando al directorio `bin` o con comillas) y fallan explícitamente si la ruta no existe, evitando caer silenciosamente en una versión antigua instalada en `C:\`.

2. **Bootstrap y verificación de dependencias + suite unitaria:**
   ```powershell
   .\scripts\bootstrap_windows.ps1
   ```

3. **Ejecutar el verificador unificado de paridad (con renders 480p/720p30):**
   ```powershell
   .\.venv\Scripts\python.exe scripts\verify_platform_parity.py --with-renders
   ```
   Esto genera el par de reportes en `media\parity\windows_amd64_parity_report.json` y `.md`.

---

## 3. Guía paso a paso: Linux (Debian / Ubuntu / Linux Mint)

1. **Instalar dependencias del sistema (Cairo, Pango, compilación, FFmpeg y fuentes serif):**
   ```bash
   sudo apt update
   sudo apt install -y libcairo2-dev libpango1.0-dev pkg-config build-essential \
     ffmpeg fonts-dejavu-core fonts-liberation
   ```

2. **Instalar LilyPond 2.26.0 oficial (Linux x86_64) si la distro trae una versión anterior:**
   ```bash
   mkdir -p "$HOME/.local/opt/lilypond-2.26.0"
   curl -fSL "https://gitlab.com/lilypond/lilypond/-/releases/v2.26.0/downloads/lilypond-2.26.0-linux-x86_64.tar.gz" \
     | tar -xz -C "$HOME/.local/opt/lilypond-2.26.0" --strip-components=1
   export MUSNIM_LILYPOND="$HOME/.local/opt/lilypond-2.26.0/bin/lilypond"
   "$MUSNIM_LILYPOND" --version | head -n 1
   ```

3. **Bootstrap y validación unificada:**
   ```bash
   ./scripts/bootstrap_unix.sh
   .venv/bin/python scripts/verify_platform_parity.py --with-renders
   ```
   Los reportes quedan en `media/parity/linux_<arch>_parity_report.json` y `.md`.

---

## 4. Criterios explícitos de paridad multiplataforma

La paridad entre macOS, Windows y Linux **NO** se evalúa por hash SHA-256 bit a bit de los archivos `.mp4` (que varía legítimamente según versión de `libx264`/FFmpeg y motor tipográfico del sistema: CoreText vs. Win32 GDI vs. Fontconfig). Dos plataformas cumplen paridad cuando verifican todos estos criterios:

| Dimensión | Criterio de aceptación |
|---|---|
| **Pruebas unitarias (`pytest`)** | 100 % en verde en los 3 SO (incluyendo `svg_text.py` con PyCairo). |
| **Geometría SVG (Capa A + Capa B)** | `0` nodos `<text>` restantes y `0` líneas adicionales sin asignar en los 6 diagnósticos; conteo idéntico de notas (`22` / `87` / `131`), sistemas `(1, 2)` y líneas adicionales asignadas (`21` / `11` / `128`). |
| **Texto vectorizado (`svg_text.py`)** | Todos los glifos de Capa B (`Largo`, `rit.`, `2`–`5`, `ff`, `p`) con `width > 0`, `height > 0`, misma posición relativa (tolerancia `±15 %` en ancho/alto por métricas de fuente del SO) y cero colisiones visuales. |
| **Duración y frecuencia de video** | Duración dentro de la tolerancia de cada QA (`±1.5 s` en M3.1/M3.2, `±4.0 s` en pilotos 720p30); FPS exacto (`15.0` en `-ql`, `30.0` en `-qm`) y resolución exacta (`854×480` / `1280×720`), H.264 + AAC. |
| **Audio, ataques y contraste RMS** | Presencia de pista AAC a 44.1 kHz, deriva audiovisual *frame-locked* ≤ 1 fotograma, y contraste dinámico `ff`/`p` en Chopin ≥ `1.8×` (referencia macOS: `2.56×`). |
| **Inspección de fotogramas** | Armazón vacío inicial limpio, escritura caligráfica progresiva sin bordes residuales y estado final nítido sin solapamientos. |

---

## 5. Registro de paridad por plataforma

### Referencia verificada: macOS (`Darwin 27.2.0`, `arm64`)
- **Entorno:** Python `3.12.16`, Manim `0.22.0`, PyCairo `1.29.0 (cairo 1.18.6)`, PyAV `16.1.0`, LilyPond `2.26.0`, FFmpeg `9.1`.
- **Suite `pytest`:** `126 passed in 3.75s`.
- **Diagnósticos SVG:** 6/6 OK — `polyphonic_m3_2` (`0 <text>`, `22` notas, `21/0` ledgers), `bach_bwv772` (`0 <text>`, `87` notas, `11/0` ledgers), `chopin_op28_20` (`0 <text>`, `131` notas, `128/0` ledgers).
- **Bounding boxes Capa B (Chopin, `scale_to_fit_width(11.6)`):** `Largo` `1.4854 × 0.4045`, `rit.` `0.2712 × 0.1705`, `2`–`5` `~0.08 × 0.13`, `ff` `0.3670 × 0.2893`, `p` `0.2191 × 0.1959`.
- **QA de renders:**
  - `M3.1`: `20.032 s` (`854×480 @ 15.0 fps`, H.264/AAC) — **PASS**
  - `M3.2`: `22.067 s` (`854×480 @ 15.0 fps`, H.264/AAC) — **PASS**
  - `BACH_720P30`: `19.78 s` (`1280×720 @ 30.03 fps`, H.264/AAC) — **PASS**
  - `CHOPIN_720P30`: `27.599 s` (`1280×720 @ 30.001 fps`, H.264/AAC, RMS `ff=7029.4` / `p=2745.1` = **2.56×**) — **PASS**

### Referencia verificada: Windows 11 (`AMD64`, `D:\Proyectos\musnim`)
- **Fecha:** `2026-12-06`
- **Entorno:** Python `3.12.14`, Manim `0.22.0`, PyCairo `1.29.0 (cairo 1.18.4)`, PyAV `16.1.0`, LilyPond `2.26.0`, FFmpeg `9.1`.
- **Suite `pytest`:** `126 passed in 7.17s`.
- **Diagnósticos SVG y métricas:** `polyphonic_m3_2` (`0 <text>`, `22` notas, `21/0` ledgers), `bach_bwv772` (`0 <text>`, `87` notas, `11/0` ledgers), `chopin_op28_20` (`0 <text>`, `131` notas, `128/0` ledgers) — **100 % idénticos a macOS y Linux CI**.
- **Bounding boxes Capa B (Chopin, `scale_to_fit_width(11.6)`):** `Largo` `1.6156 × 0.4052`, `rit.` `0.2359 × 0.1777`, números de compás `2`–`5`, `ff` `0.3670 × 0.2893`, `p` `0.2191 × 0.1959` (dinámicas Emmentaler idénticas al 4.º decimal; texto serif dentro de `±13 %` por Times New Roman GDI vs. Times CoreText).
- **QA de renders:**
  - `M3.1`: `20.032 s` (`854×480 @ 15.0 fps`, H.264/AAC) — **PASS**
  - `M3.2`: `22.067 s` (`854×480 @ 15.0 fps`, H.264/AAC) — **PASS**
  - `BACH_720P30`: `19.78 s` (`1280×720 @ 30.03 fps`, H.264/AAC) — **PASS**
  - `CHOPIN_720P30`: `27.599 s` (`1280×720 @ 30.001 fps`, H.264/AAC, RMS `ff=7029.0` / `p=2745.2` = **2.56×**) — **PASS**
- **Nota técnica corregida:** durante esta validación real en Windows se detectó que el subproceso `scripts/verify_lilypond.py` invocado con pipes sin `PYTHONUTF8=1` caía en `cp1252` al imprimir `→`. Corregido forzando `PYTHONUTF8=1` y `PYTHONIOENCODING=utf-8` en `verify_platform_parity.py` y reconfigurando `stdout`/`stderr` a UTF-8 en los 4 scripts heredados (`verify_lilypond.py`, `inspect_semantic_notes.py`, `inspect_score_drawing.py`, `inspect_polyphonic_score.py`).

### Tabla comparativa de paridad entre plataformas

| Plataforma | Fecha | Python / Manim / PyCairo / LilyPond | `pytest` | 6 SVG diag (`<text>` / unassigned) | M3.1 / M3.2 | Bach 720p30 | Chopin 720p30 (RMS `ff`/`p`) | Estado |
|---|---|---|---|---|---|---|---|---|
| **macOS arm64** | 2026-12-06 | 3.12.16 / 0.22.0 / 1.29.0 (cairo 1.18.6) / 2.26.0 | 126 passed (3.75s) | 6/6 OK (`0` / `0`) | 20.032s / 22.067s | 19.78s @ 30.03fps | 27.599s @ 30.001fps (`2.56×`) | **OK** |
| **Windows 11 AMD64 (`D:\Proyectos\musnim`)** | 2026-12-06 | 3.12.14 / 0.22.0 / 1.29.0 (cairo 1.18.4) / 2.26.0 | 126 passed (7.17s) | 6/6 OK (`0` / `0`) | 20.032s / 22.067s | 19.78s @ 30.03fps | 27.599s @ 30.001fps (`2.56×`) | **OK** |
| **Linux CI (`ubuntu-latest`, `x86_64`)** | 2026-12-06 | 3.12.16 / 0.22.0 / 1.29.0 (cairo 1.18.4) / 2.26.0 | 122 passed, 4 skipped (1.61s) | 6/6 OK (`0` / `0`) | _CI sin render_ | _CI sin render_ | _CI sin render_ | **OK (CI)** |
| **Linux local (Ubuntu/Mint)** | _pendiente_ | _completar de `linux_x86_64_parity_report.md`_ | | | | | | _pendiente_ |

---

## 6. Borrador de actualización de estado para issues abiertos

*(Borrador informativo para comentar manualmente en GitHub; no cierra issues automáticamente.)*

- **Issue #2 (`M1 · Integración real LilyPond → SVG → Manim multiplataforma`):**
  > Pipeline LilyPond 2.26.0 → SVG → Manim validado end-to-end en macOS (`arm64`) y automatizado en CI Linux (`ubuntu-latest` con LilyPond 2.26.0 + 6 diagnósticos SVG) más matriz PyCairo en Windows/Ubuntu/macOS. Disponible `scripts/verify_platform_parity.py` para cerrar la verificación local en Windows (`D:`) y Linux de escritorio antes de cerrar el issue.
- **Issue #4 (`M1 · Conservar texto de LilyPond al importar SVG en Manim`):**
  > Resuelto a nivel de código con `musnim.svg_text` (`pycairo-outline-v2`): vectorización determinista de `<text>/<tspan>` a `<path>` preservando `<g data-musnim-*>`, con resolución multiplataforma de familias virtuales de LilyPond y pruebas PyCairo en Windows, Ubuntu y macOS. Pendiente únicamente confirmar métricas visuales en Windows local para cerrar.
- **Issue #5 (`M3 · Animación semántica de notas LilyPond con data-musnim-id`):**
  > Completado en `feature/ZAR-001-bootstrap`: extracción automática `.events.json` desde `musnim.ily`, `ScoreSelection`, `ScoreTimeline`, `ScorePlayer`, vistas paralelas sincronizadas (`PianoKeyboardView`, `PitchClassCircleView`, `TonnetzView`) y validación en Bach BWV 772 y Chopin op. 28 nº 20. Listo para cierre una vez consolidado PR #1.
- **Issue #8 (`M3.1 · Escritura progresiva de pentagramas y símbolos LilyPond con Manim`):**
  > Completado con `writing_plan.py`, `writing.py` (`CalligraphicDraw`, `DirectionalStrokeDraw`, `write_score_frame`, `write_score`) y `ScorePlayer(..., mode="draw")` validados en dos pilotos 720p30 (Chopin op. 28 nº 20 y Bach BWV 772) con deriva ≤ 1 fotograma y 0 glifos residuales. Listo para cierre al consolidar en `main`.
