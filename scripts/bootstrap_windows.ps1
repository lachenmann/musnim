# Bootstrap Windows del fork de Manim + la extensión Musnim (Capas A/B, análisis, vistas y escritura).
#
#   .\scripts\bootstrap_windows.ps1            # entorno + pruebas + verificación de herramientas
#   .\scripts\bootstrap_windows.ps1 -Verify    # además, ejecuta scripts/verify_platform_parity.py
#   .\scripts\bootstrap_windows.ps1 -Render    # además, render 480p15 de ZAR-001
param(
    [switch]$Render,
    [switch]$Verify
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
$root = (Get-Location).Path

if (-not (Test-Path 'manim')) {
    throw 'Se requiere un clon verdadero del fork Manim Community.'
}
if (-not (Test-Path 'extensions/musnim/pyproject.toml')) {
    throw 'No se encontró la extensión Musnim.'
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'Falta uv. Instálalo desde https://docs.astral.sh/uv/getting-started/installation/.'
}

Write-Host '== Musnim (Windows): Python 3.12 con uv ==' -ForegroundColor Cyan
& uv python install 3.12
if ($LASTEXITCODE -ne 0) { throw 'Error al instalar Python 3.12' }
& uv sync --python 3.12
if ($LASTEXITCODE -ne 0) { throw 'Error uv sync en el fork Manim' }

$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "No se encontró $py" }

# --no-deps preserva el Manim editable del fork, en lugar de reemplazarlo
# por el paquete publicado en PyPI.
& uv pip install --python $py --no-deps -e '.\extensions\musnim'
if ($LASTEXITCODE -ne 0) { throw 'Error al instalar Musnim editable' }

Write-Host '== Musnim: verificación de módulos nativos (PyCairo, PyAV, Manim, Musnim) ==' -ForegroundColor Cyan
& $py -c "import cairo, av, manim, musnim; from musnim import PianoKeyboardView, PitchClassCircleView, TonnetzView, write_score_frame; print('cairo:', cairo.version, '| av:', av.__version__, '| manim:', manim.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'Faltan módulos requeridos (cairo, av, manim o musnim)' }

Write-Host '== Musnim: pruebas unitarias ==' -ForegroundColor Cyan
& $py -m pytest -c 'extensions/musnim/pyproject.toml' 'extensions/musnim/tests' -q
if ($LASTEXITCODE -ne 0) { throw 'Las pruebas no aprobaron' }

$missing = @()
foreach ($name in @('ffmpeg', 'ffprobe', 'latex', 'dvisvgm')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host "${name}: OK ($($cmd.Source))"
    } else {
        $missing += $name
        Write-Warning "${name}: pendiente"
    }
}

# Prioridad estricta a MUSNIM_LILYPOND (p. ej. D:\Herramientas\lilypond-2.26.0\bin\lilypond.exe)
# independientemente de instalaciones previas en C:\.
$lilyExe = $null
if ($env:MUSNIM_LILYPOND) {
    $candidate = $env:MUSNIM_LILYPOND.Trim().Trim('"').Trim("'")
    if (Test-Path -Path $candidate -PathType Container) {
        $nested = Join-Path $candidate 'lilypond.exe'
        if (Test-Path -Path $nested -PathType Leaf) { $candidate = $nested }
    }
    if (Test-Path -Path $candidate -PathType Leaf) {
        $lilyExe = $candidate
    } else {
        $missing += 'lilypond'
        Write-Warning "MUSNIM_LILYPOND apunta a una ruta inexistente: $candidate"
    }
} else {
    $cmd = Get-Command 'lilypond' -ErrorAction SilentlyContinue
    if ($cmd) {
        $lilyExe = $cmd.Source
    } else {
        $missing += 'lilypond'
        Write-Warning 'lilypond 2.26.0 pendiente (define MUSNIM_LILYPOND o añade lilypond al PATH)'
    }
}

if ($lilyExe) {
    $lilyVer = (& $lilyExe --version | Select-Object -First 1)
    Write-Host "lilypond: OK ($lilyExe — $lilyVer)"
}

if ($Verify) {
    & $py 'scripts/verify_platform_parity.py'
    if ($LASTEXITCODE -ne 0) { throw 'Error en verify_platform_parity.py' }
}

if ($Render) {
    if ($missing.Count -gt 0) {
        throw "Render pendiente por dependencias: $($missing -join ', ')"
    }
    & $py -m manim -ql 'projects/ZAR-001/scenes/zarathustra_pitagorico.py' ZarathustraPitagorico
    if ($LASTEXITCODE -ne 0) { throw 'Error al renderizar ZAR-001' }
}
Write-Host 'Bootstrap Musnim completado.' -ForegroundColor Green
