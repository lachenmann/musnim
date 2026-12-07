# Criterios de corte para etiquetar `v0.1.0`

Este documento recoge la lista corta y verificable para ejecutar el corte oficial `v0.1.0` cuando se decida fusionar la rama de integración `feature/ZAR-001-bootstrap` hacia `main`. **(Todavía no se ha creado ningún tag Git ni se ha fusionado PR #1.)**

## Checklist previo al corte

1. **Integración de desarrollo completa en `feature/ZAR-001-bootstrap`:**
   - [x] PR #11–#19 fusionados con historial limpio en `feature/ZAR-001-bootstrap`.
   - [ ] PR #20 (`feature/musnim-0.1.0-prep` → `feature/ZAR-001-bootstrap`) aprobado y fusionado con matriz CI 100 % verde.
2. **Versión y empaquetado coherentes:**
   - [x] `extensions/musnim/pyproject.toml` fijado en `version = "0.1.0"` con `[project.scripts] musnim = "musnim.cli:main"`.
   - [x] `musnim.__version__ == "0.1.0"` y carga perezosa PEP 562 sin import de Manim al hacer `import musnim`.
   - [x] `musnim doctor`, `musnim new` y `musnim inspect` verificados sobre el paquete editable.
3. **Verificación multiplataforma y pruebas:**
   - [x] Suite `pytest` 100 % en verde en Windows, macOS y Linux CI (Python 3.11 / 3.12 + integración Linux con LilyPond 2.26.0).
   - [x] Paridad real documentada en `docs/musnim/CROSS_PLATFORM_VALIDATION.md` (macOS `arm64`, Windows 11 `AMD64`, Linux CI).
   - [x] Pilotos 720p30 (Bach BWV 772, Chopin op. 28 nº 20 expresivo) y 720p60 (Scarlatti K. 141 *Presto*) validados con QA técnico e inspección visual de fotogramas.
4. **Cierre y publicación (acción explícita del mantenedor):**
   - [ ] Revisar y quitar estado borrador a PR #1 (`feature/ZAR-001-bootstrap` → `main`), comprobar todos los workflows de CI en verde y fusionar hacia `main`.
   - [ ] Crear y publicar el tag anotado en `main`:
     ```bash
     git checkout main && git pull origin main
     git tag -a v0.1.0 -m "Musnim v0.1.0"
     git push origin v0.1.0
     ```
   - [ ] Publicar GitHub Release `v0.1.0` adjuntando el resumen de `docs/musnim/CHANGELOG.md`.
