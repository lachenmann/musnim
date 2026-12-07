# Estudio de dominio público — F. Chopin, Preludio op. 28 nº 20 en Do menor (cc. 1–5)

- **Obra:** Frédéric Chopin (1810–1849), *Prélude* en Do menor, op. 28 nº 20, compases 1–5 (1839; reducción coral/acórdica de estudio basada en el texto de dominio público).
- **Derechos:** dominio público.
- **Audio:** síntesis polifónica original de Musnim en entonación justa con contraste dinámico opt-in (`ff` en cc. 1–4 → `p` en c. 5) derivado directamente del manifiesto auto-generado.
- **Propósito técnico:** validar la **Capa B** completa de notación tipográfica y dinámica (issue #4) combinada con Capa A: armadura de Do menor (3 bemoles), acordes densos, ritmos con puntillo, reguladores (`Hairpin`), tempo (`Largo`), indicación textual (`rit.`), números de compás (`BarNumber` mediante `\musnimBarNumbers`) y contraste `ff` → `p`, vectorizados a `<path>` con PyCairo conservando el 100 % de los wrappers `data-musnim-*`.

## Comandos

    .venv/bin/python scripts/inspect_chopin_op28_20.py
    .venv/bin/python -m manim --disable_caching -ql projects/studies/chopin_op28_20/scenes/chopin_op28_20_study_demo.py ChopinPrelude20StudyDemo
    .venv/bin/python scripts/qa_chopin_op28_20_video.py
