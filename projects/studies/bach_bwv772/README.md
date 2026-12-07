# Estudio de dominio público — J. S. Bach, Invención nº 1 en Do mayor, BWV 772 (cc. 1–4)

- **Obra:** Johann Sebastian Bach (1685–1750), *Inventio 1* en Do mayor, BWV 772, compases 1–4 (manuscrito de 1723 / *Bach-Gesellschaft Ausgabe*, Band 3).
- **Derechos:** dominio público.
- **Audio:** síntesis polifónica original de Musnim generada a partir de razones exactas de entonación justa (`musnim.note_event_audio`).
- **Propósito técnico:** validar la extracción **100 % automática** del manifiesto `*.events.json` desde `musnim.ily` (sin escribir JSON a mano), junto con los grobs vectoriales de **Capa A** (silencios, barrado, alteración, líneas adicionales en ambos pentagramas, dos sistemas y **0 nodos `<text>`**).

## Comandos

    .venv/bin/python scripts/inspect_bwv772.py
    .venv/bin/python -m manim --disable_caching -ql projects/studies/bach_bwv772/scenes/bwv772_study_demo.py BachInvention1StudyDemo
    .venv/bin/python scripts/qa_bwv772_video.py
