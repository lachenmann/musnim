"""Pure-Python command-line interface for Musnim (`musnim new`, `musnim inspect`, `musnim doctor`).

Never imports Manim at module level so CLI commands remain fast and functional
in pure-Python or headless environments on macOS, Windows, and Linux.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib.metadata
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

from .engraving import LilyPondError, LilyPondRenderer, _locate_lilypond
from .ledger_lines import associate_ledgers_from_svg
from .scaffold import AVAILABLE_TEMPLATES, create_project
from .score_layers import read_score_layers
from .semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_mark_events,
    read_rest_events,
)
from .svg_text import count_svg_text_nodes


def _configure_stdio() -> None:
    """Force UTF-8 output safely on Windows PowerShell / piped consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _musnim_version() -> str:
    try:
        from . import __version__

        return str(__version__)
    except Exception:
        return "0.1.0"


@dataclass(frozen=True)
class ScoreInspectionReport:
    """Structured result from ``inspect_score_file``."""

    source_ly: Path
    svg: Path
    events_json: Path | None
    note_count: int
    rest_count: int
    dynamic_count: int
    mark_count: int
    systems: tuple[int, ...]
    assigned_ledgers: int
    unassigned_ledgers: int
    remaining_text_nodes: int
    errors: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def inspect_score_file(
    source_ly: str | Path,
    *,
    output_dir: str | Path | None = None,
    lilypond_executable: str | None = None,
) -> ScoreInspectionReport:
    """Compile ``source_ly`` with LilyPond and validate SVG, events manifest, text, and ledgers."""
    score_path = Path(source_ly).resolve()
    if output_dir is None:
        if score_path.parent.name == "score":
            out = score_path.parent.parent / "_build" / "lilypond"
        else:
            out = Path(tempfile.gettempdir()) / "musnim_inspect" / score_path.stem
    else:
        out = Path(output_dir).resolve()

    renderer = LilyPondRenderer(executable=lilypond_executable)
    artifacts = renderer.render_score(score_path, out)

    errors: list[str] = []
    remaining_text = count_svg_text_nodes(artifacts.svg)
    if remaining_text != 0:
        errors.append(f"Quedaron {remaining_text} nodos <text> sin vectorizar en {artifacts.svg}")

    layers = read_score_layers(artifacts.svg)
    systems = tuple(sorted({g.system for g in layers if g.system is not None}))

    note_count = 0
    rest_count = 0
    dynamic_count = 0
    mark_count = 0
    if artifacts.events_json is None or not artifacts.events_json.is_file():
        errors.append("No se generó el manifiesto automático .events.json (¿falta \\include \"musnim.ily\"?).")
    else:
        try:
            matched = matched_svg_notes(artifacts.svg, artifacts.events_json)
            note_count = len(matched)
            if not systems:
                systems = tuple(sorted({ref.system for _, ref in matched if ref.system is not None}))
            rest_count = len(read_rest_events(artifacts.events_json))
            dynamic_count = len(read_dynamic_events(artifacts.events_json))
            mark_count = len(read_mark_events(artifacts.events_json))
        except LilyPondError as exc:
            errors.append(str(exc))

    assigned_ledgers = 0
    unassigned_ledgers = 0
    try:
        assoc = associate_ledgers_from_svg(artifacts.svg)
        assigned_ledgers = sum(len(segs) for segs in assoc.ledgers_by_note.values())
        unassigned_ledgers = len(assoc.unassigned_segments)
        if unassigned_ledgers != 0:
            errors.append(f"Quedaron {unassigned_ledgers} líneas adicionales sin asignar.")
    except LilyPondError as exc:
        errors.append(str(exc))

    return ScoreInspectionReport(
        source_ly=score_path,
        svg=artifacts.svg,
        events_json=artifacts.events_json,
        note_count=note_count,
        rest_count=rest_count,
        dynamic_count=dynamic_count,
        mark_count=mark_count,
        systems=systems,
        assigned_ledgers=assigned_ledgers,
        unassigned_ledgers=unassigned_ledgers,
        remaining_text_nodes=remaining_text,
        errors=tuple(errors),
    )


def _probe_binary_version(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
        text = (proc.stdout or proc.stderr or "").strip()
        return text.splitlines()[0] if text else f"exit={proc.returncode}"
    except Exception as exc:
        return f"error ({exc})"


def _probe_package_version(dist_name: str, import_name: str | None = None) -> tuple[bool, str]:
    try:
        ver = importlib.metadata.version(dist_name)
        return True, ver
    except importlib.metadata.PackageNotFoundError:
        pass
    if import_name:
        try:
            mod = __import__(import_name)
            return True, str(getattr(mod, "__version__", "installed"))
        except Exception:
            pass
    return False, "no instalado"


def _cmd_new(args: argparse.Namespace) -> int:
    try:
        result = create_project(
            args.dir,
            args.slug,
            title=args.title,
            composer=args.composer,
            template=args.template,
            overwrite=args.overwrite,
        )
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(f"Proyecto Musnim creado: {result.project_dir}")
    print(f"  Plantilla:  {result.template}")
    print(f"  Escena:     {result.scene_py} ({result.class_name})")
    print(f"  Partitura:  {result.score_ly}")
    print(f"  QA:         {result.qa_py}")
    print("")
    print("Siguientes pasos:")
    print(f"  1. musnim inspect \"{result.score_ly}\"")
    print(f"  2. manim render -qm \"{result.scene_py}\" {result.class_name}")
    print(f"  3. python \"{result.qa_py}\"")
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    try:
        report = inspect_score_file(args.score, output_dir=args.out_dir)
    except LilyPondError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Partitura:          {report.source_ly}")
    print(f"SVG vectorizado:    {report.svg}")
    print(f"Manifiesto JSON:    {report.events_json}")
    print(f"Notas 1:1:          {report.note_count}")
    print(f"Silencios:          {report.rest_count} | Dinámicas: {report.dynamic_count} | Marcas: {report.mark_count}")
    print(f"Sistemas:           {report.systems}")
    print(f"Líneas adicionales: {report.assigned_ledgers} asignadas, {report.unassigned_ledgers} sin asignar")
    print(f"Nodos <text>:       {report.remaining_text_nodes}")

    if not report.ok:
        for err in report.errors:
            print(f"FALLO: {err}", file=sys.stderr)
        return 1

    print("OK: partitura Musnim verificada (1:1 SVG <-> JSON, 0 <text>, 0 líneas adicionales sin asignar).")
    return 0


def _cmd_doctor(_args: argparse.Namespace) -> int:
    print(f"Musnim Doctor — musnim {_musnim_version()}")
    print(f"  Plataforma: {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"  Python:     {sys.version.split()[0]} ({sys.executable})")

    # LilyPond (respects MUSNIM_LILYPOND)
    env_lp = os.environ.get("MUSNIM_LILYPOND")
    try:
        lp_exe = _locate_lilypond(None)
        lp_ver = _probe_binary_version([lp_exe, "--version"])
        lp_status = f"[OK] {lp_ver} ({lp_exe})"
    except LilyPondError as exc:
        lp_status = f"[WARN] {exc}"
    if env_lp:
        print(f"  MUSNIM_LILYPOND: {env_lp}")
    print(f"  LilyPond:   {lp_status}")

    # FFmpeg
    ffmpeg_exe = shutil.which("ffmpeg")
    if ffmpeg_exe:
        ff_ver = _probe_binary_version([ffmpeg_exe, "-version"])
        print(f"  FFmpeg:     [OK] {ff_ver} ({ffmpeg_exe})")
    else:
        print("  FFmpeg:     [WARN] no encontrado en PATH")

    # Python runtime packages (checked via importlib.metadata without importing Manim!)
    for label, dist_name, imp_name in (
        ("PyCairo", "pycairo", "cairo"),
        ("PyAV", "av", None),
        ("Manim", "manim", None),
        ("NumPy", "numpy", "numpy"),
    ):
        found, ver = _probe_package_version(dist_name, imp_name)
        tag = "[OK]" if found else "[WARN]"
        print(f"  {label + ':':11} {tag} {ver}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="musnim",
        description="CLI de Musnim: creación de proyectos, inspección de partituras y diagnóstico del entorno.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"musnim {_musnim_version()}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser(
        "new",
        help="Crear un proyecto nuevo listo para compilar y renderizar.",
    )
    p_new.add_argument("slug", help="Identificador del proyecto (ej. bach_prelude_1).")
    p_new.add_argument(
        "--dir",
        default="projects/studies",
        help="Directorio padre donde crear el proyecto (por defecto: projects/studies).",
    )
    p_new.add_argument("--title", default=None, help="Título legible de la obra o estudio.")
    p_new.add_argument("--composer", default=None, help="Nombre del compositor o autor.")
    p_new.add_argument(
        "--template",
        choices=AVAILABLE_TEMPLATES,
        default="pilot",
        help="Plantilla de escena: minimal, pilot (por defecto) o expressive.",
    )
    p_new.add_argument(
        "--overwrite",
        action="store_true",
        help="Permitir sobrescribir un directorio de proyecto existente.",
    )
    p_new.set_defaults(func=_cmd_new)

    p_inspect = sub.add_parser(
        "inspect",
        help="Compilar un archivo .ly y verificar SVG, manifiesto .events.json, <text> y líneas adicionales.",
    )
    p_inspect.add_argument("score", type=Path, help="Ruta al archivo LilyPond (.ly).")
    p_inspect.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Directorio de salida para el SVG y el manifiesto .events.json.",
    )
    p_inspect.set_defaults(func=_cmd_inspect)

    p_doctor = sub.add_parser(
        "doctor",
        help="Comprobar entorno local (musnim, Python, LilyPond, FFmpeg, PyCairo, PyAV, Manim).",
    )
    p_doctor.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
