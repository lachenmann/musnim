#!/usr/bin/env bash
# Bootstrap macOS/Linux del fork de Manim + la extensión Musnim.
# Equivalente de scripts/bootstrap_windows.ps1.
#
#   ./scripts/bootstrap_unix.sh            # entorno + pruebas + herramientas
#   ./scripts/bootstrap_unix.sh --render   # además, render 480p15 de ZAR-001
set -euo pipefail

render=0
for arg in "$@"; do
    case "$arg" in
        --render) render=1 ;;
        *) echo "Opción desconocida: $arg" >&2; exit 2 ;;
    esac
done

cd "$(dirname "$0")/.."
root="$(pwd)"

[[ -d manim ]] || { echo 'Se requiere un clon verdadero del fork Manim Community.' >&2; exit 1; }
[[ -f extensions/musnim/pyproject.toml ]] || { echo 'No se encontró la extensión Musnim.' >&2; exit 1; }
command -v uv >/dev/null || {
    echo 'Instala uv desde https://docs.astral.sh/uv/getting-started/installation/.' >&2
    exit 1
}

# En macOS, pycairo no publica wheels: se compila con meson contra la
# cairo del sistema (Homebrew: brew install cairo pango pkgconf).
if ! command -v pkg-config >/dev/null || ! pkg-config --exists cairo pango; then
    echo 'Faltan cairo/pango o pkg-config. macOS: brew install cairo pango pkgconf' >&2
    echo 'Debian/Ubuntu: sudo apt install libcairo2-dev libpango1.0-dev pkg-config' >&2
    exit 1
fi

echo '== Musnim: Python 3.12 =='
uv python install 3.12
uv sync --python 3.12

py="$root/.venv/bin/python"
[[ -x "$py" ]] || { echo "No se encontró $py" >&2; exit 1; }

# --no-deps preserva el Manim editable del fork, en lugar de reemplazarlo
# por el paquete publicado en PyPI.
uv pip install --python "$py" --no-deps -e ./extensions/musnim

echo '== Musnim: pruebas =='
"$py" -m pytest -c extensions/musnim/pyproject.toml extensions/musnim/tests -q

missing=()
for name in latex dvisvgm ffmpeg; do
    if command -v "$name" >/dev/null; then
        echo "$name: OK"
    else
        missing+=("$name")
        echo "AVISO: $name pendiente" >&2
    fi
done
if command -v lilypond >/dev/null || [[ -n "${MUSNIM_LILYPOND:-}" && -x "${MUSNIM_LILYPOND}" ]]; then
    echo 'lilypond: OK'
else
    missing+=(lilypond)
    echo 'AVISO: lilypond pendiente' >&2
fi

if (( render )); then
    if (( ${#missing[@]} )); then
        echo "Render pendiente por dependencias: ${missing[*]}" >&2
        exit 1
    fi
    "$py" -m manim -ql projects/ZAR-001/scenes/zarathustra_pitagorico.py ZarathustraPitagorico
fi
echo 'Bootstrap Musnim completado.'
