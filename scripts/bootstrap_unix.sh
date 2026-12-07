#!/usr/bin/env bash
# Bootstrap macOS/Linux (Debian/Ubuntu/Mint) del fork de Manim + la extensión Musnim.
# Equivalente de scripts/bootstrap_windows.ps1.
#
#   ./scripts/bootstrap_unix.sh            # entorno + pruebas + verificación de herramientas
#   ./scripts/bootstrap_unix.sh --verify   # además, ejecuta verify_platform_parity.py
#   ./scripts/bootstrap_unix.sh --render   # además, render 480p15 de ZAR-001
set -euo pipefail

render=0
verify=0
for arg in "$@"; do
    case "$arg" in
        --render) render=1 ;;
        --verify) verify=1 ;;
        -h|--help)
            echo "Uso: $0 [--verify] [--render]"
            exit 0
            ;;
        *) echo "Opción desconocida: $arg" >&2; exit 2 ;;
    esac
done

cd "$(dirname "$0")/.."
root="$(pwd)"
os_name="$(uname -s)"

[[ -d manim ]] || { echo 'Se requiere un clon verdadero del fork Manim Community.' >&2; exit 1; }
[[ -f extensions/musnim/pyproject.toml ]] || { echo 'No se encontró la extensión Musnim.' >&2; exit 1; }
command -v uv >/dev/null || {
    echo 'Falta uv. Instálalo desde https://docs.astral.sh/uv/getting-started/installation/.' >&2
    exit 1
}

# Verificar dependencias nativas de compilación para pycairo / manimpango en macOS y Linux.
missing_native=()
if ! command -v pkg-config >/dev/null; then
    missing_native+=("pkg-config")
else
    pkg-config --exists cairo || missing_native+=("cairo (libcairo2-dev)")
    pkg-config --exists pango || missing_native+=("pango (libpango1.0-dev)")
fi
if (( ${#missing_native[@]} )); then
    echo "Faltan dependencias nativas de Cairo/Pango: ${missing_native[*]}" >&2
    if [[ "$os_name" == "Darwin" ]]; then
        echo '  macOS (Homebrew): brew install cairo pango pkgconf' >&2
    else
        echo '  Debian/Ubuntu/Mint: sudo apt update && sudo apt install -y libcairo2-dev libpango1.0-dev pkg-config build-essential' >&2
    fi
    exit 1
fi

echo "== Musnim ($os_name): Python 3.12 con uv =="
uv python install 3.12
uv sync --python 3.12

py="$root/.venv/bin/python"
[[ -x "$py" ]] || { echo "No se encontró $py" >&2; exit 1; }

# --no-deps preserva el Manim editable del fork, en lugar de reemplazarlo
# por el paquete publicado en PyPI.
uv pip install --python "$py" --no-deps -e ./extensions/musnim

echo '== Musnim: verificación de módulos nativos (PyCairo, PyAV, Manim, Musnim) =='
"$py" -c "import cairo, av, manim, musnim; print('cairo:', cairo.version, '| av:', av.__version__, '| manim:', manim.__version__)"

echo '== Musnim: pruebas unitarias =='
"$py" -m pytest -c extensions/musnim/pyproject.toml extensions/musnim/tests -q

missing=()
for name in ffmpeg ffprobe latex dvisvgm; do
    if command -v "$name" >/dev/null; then
        echo "$name: OK ($(command -v "$name"))"
    else
        missing+=("$name")
        echo "AVISO: $name pendiente" >&2
    fi
done

lily_bin=""
if [[ -n "${MUSNIM_LILYPOND:-}" ]]; then
    if [[ -x "${MUSNIM_LILYPOND}" ]]; then
        lily_bin="${MUSNIM_LILYPOND}"
    else
        echo "AVISO: MUSNIM_LILYPOND apunta a una ruta inexistente o no ejecutable: ${MUSNIM_LILYPOND}" >&2
        missing+=(lilypond)
    fi
elif command -v lilypond >/dev/null; then
    lily_bin="$(command -v lilypond)"
else
    missing+=(lilypond)
    echo 'AVISO: lilypond 2.26.0 pendiente (instala lilypond o exporta MUSNIM_LILYPOND)' >&2
fi

if [[ -n "$lily_bin" ]]; then
    lily_ver="$("$lily_bin" --version | head -n 1 || true)"
    echo "lilypond: OK ($lily_bin — $lily_ver)"
fi

if (( verify )); then
    "$py" scripts/verify_platform_parity.py
fi

if (( render )); then
    if (( ${#missing[@]} )); then
        echo "Render pendiente por dependencias: ${missing[*]}" >&2
        exit 1
    fi
    "$py" -m manim -ql projects/ZAR-001/scenes/zarathustra_pitagorico.py ZarathustraPitagorico
fi

echo 'Bootstrap Musnim completado.'
