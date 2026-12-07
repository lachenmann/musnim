# Checklist de estado — Musnim `0.1.0`

## Base del fork y paridad multiplataforma
- [x] Fork `lachenmann/musnim` creado desde Manim Community 0.22.0 con rama `feature/ZAR-001-bootstrap`.
- [x] CI multiplataforma en verde en Windows, macOS y Linux (Python 3.11 / 3.12 + integración Linux con LilyPond 2.26.0).
- [x] Verificador unificado `scripts/verify_platform_parity.py` validado en macOS (`arm64`), Windows 11 (`AMD64`) y Linux CI (ver `docs/musnim/CROSS_PLATFORM_VALIDATION.md`).
- [x] Detección de LilyPond 2.26 agnóstica (`MUSNIM_LILYPOND` / `PATH`) y UTF-8 seguro en consola/pipes de Windows.

## Motor de grabado semántico (Capas A y B)
- [x] Extracción 100 % automática de manifiestos `.events.json` vía `musnim.ily` (fracciones exactas, acordes, ligaduras de prolongación, silencios, dinámicas y marcas).
- [x] Capa A vectorial completa: pentagramas, claves, armaduras, compases, barras, plicas compartidas, corchetes, puntillos, alteraciones, articulaciones, ligaduras y reguladores.
- [x] Asociación exacta de líneas adicionales (`ledger_lines.py` + `associate_ledgers_from_svg`): `0` segmentos sin asignar en todos los estudios.
- [x] Capa B tipográfica/textual vectorizada vía PyCairo (`svg_text.py`): `0` nodos `<text>` restantes y cero advertencias SVG de Manim en dinámicas, números de compás, tempo, expresiones y letras.

## Motor de análisis, vistas, caligrafía, audio y cámara
- [x] Selectores encadenables (`ScoreSelection`), reloj *frame-locked* (`ScoreTimeline`) y primitivas divulgativas (`Spotlight`, `MotifBracket`, `HarmonicLabel`, `HarmonicRow`, `VoiceLeadingArrow`, `ExtractMotif`).
- [x] Vistas paralelas sincronizadas (`PianoKeyboardView`, `PitchClassCircleView`, `TonnetzView`) con re-articulación visual en notas repetidas.
- [x] Escritura caligráfica estilo Manim (`write_score_frame`, `write_score`, `calligraphic_draw`, `ScorePlayer(..., mode="draw")`).
- [x] Expresividad temporal (`TempoMap`), 5 timbres (`pure`, `piano_warm`, `harpsichord`, `strings`, `organ`), audio externo opcional y cámara analítica (`ScoreCamera`).
- [x] Prueba de estrés *Presto* en 720p60 sobre Scarlatti K. 141 (`10.8` ataques/s, deriva `< 0.5` fr, `0 %` clipping).
- [x] Generador oficial de proyectos (`scaffold.py`) y CLI (`musnim new`, `musnim inspect`, `musnim doctor`).

## Estudios y pilotos verificados
- [x] `ZAR-001` (*Also sprach Zarathustra*): piloto 720p30 revisado en Windows y macOS (`0 <text>`).
- [x] `bach_bwv772` (cc. 1–4): análisis contrapuntístico, vistas paralelas y escritura caligráfica 720p30.
- [x] `chopin_op28_20` (cc. 1–5): Capa B tipográfica, *ritardando* real con `TempoMap`, `piano_warm` y `ScoreCamera` 720p30.
- [x] `scarlatti_k141` (cc. 1–18): piloto *Presto* 720p60 con `harpsichord` y re-articulación visual verificada cada `0.05 s`.

## Pendiente posterior a `0.1.0` (fuera de alcance del corte actual)
- [ ] Revisión final y fusión de PR #1 (`feature/ZAR-001-bootstrap` → `main`) + etiquetado `v0.1.0` (ver `docs/musnim/RELEASE_0_1_0.md`).
- [ ] Transcripción crítica completa de `ZAR-001` cc. 1–21 y sincronización con grabación orquestal autorizada (hito M4).
- [ ] Render completo end-to-end en máquina Linux local (la integración SVG + LilyPond 2.26.0 ya corre en Ubuntu CI).
