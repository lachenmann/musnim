"""LilyPond-to-SVG compilation and semantic score identifiers.

Note-id extraction is independent of Manim's SVG submobject ordering.
Actual LilyPond output and note-by-note selection need integration tests.
"""

from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET


class LilyPondError(RuntimeError):
    """Failed engraving or SVG validation."""


from .svg_text import OUTLINER_VERSION, count_svg_text_nodes, outline_svg_text


def _locate_lilypond(explicit: str | None) -> str:
    if explicit is not None:
        cleaned = str(explicit).strip().strip("'\"")
        candidate = Path(cleaned)
        if candidate.is_dir():
            for exe_name in ("lilypond.exe", "lilypond"):
                nested = candidate / exe_name
                if nested.is_file():
                    return str(nested)
        return cleaned

    env_raw = os.environ.get("MUSNIM_LILYPOND")
    if env_raw:
        cleaned = env_raw.strip().strip("'\"")
        candidate = Path(cleaned)
        if candidate.is_dir():
            for exe_name in ("lilypond.exe", "lilypond"):
                nested = candidate / exe_name
                if nested.is_file():
                    return str(nested)
        if candidate.is_file():
            return str(candidate)
        resolved = shutil.which(cleaned)
        if resolved:
            return resolved
        raise LilyPondError(
            f"MUSNIM_LILYPOND apunta a un ejecutable inexistente: {cleaned!r}. "
            "Verifica la ruta configurada (en Windows ej. D:\\Herramientas\\lilypond-2.26.0\\bin\\lilypond.exe)."
        )

    executable = shutil.which("lilypond")
    if not executable:
        raise LilyPondError(
            "LilyPond no está disponible. Instala LilyPond 2.26 y configura "
            "MUSNIM_LILYPOND, o añade lilypond al PATH."
        )
    return str(executable)


def _lilypond_include_dir() -> Path:
    return Path(__file__).resolve().parent / "lilypond"


@dataclass(frozen=True)
class EngravingArtifacts:
    """Outputs produced by compiling one LilyPond score."""

    svg: Path
    events_json: Path | None = None


@dataclass(frozen=True)
class LilyPondRenderer:
    executable: str | None = None
    timeout_seconds: int = 120
    outline_text: bool = True

    def render_score(
        self, source: str | Path, destination: str | Path
    ) -> EngravingArtifacts:
        score = Path(source).resolve()
        if not score.is_file() or score.suffix != ".ly":
            raise LilyPondError(f"Fuente LilyPond inválida: {score}")
        output_dir = Path(destination).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        executable = _locate_lilypond(self.executable)
        score_bytes = score.read_bytes()
        hasher = hashlib.sha256(score_bytes)
        include_dir = _lilypond_include_dir()
        musnim_ily = include_dir / "musnim.ily"
        uses_musnim_ily = musnim_ily.is_file() and b"musnim.ily" in score_bytes
        if uses_musnim_ily:
            hasher.update(musnim_ily.read_bytes())
        if self.outline_text:
            hasher.update(OUTLINER_VERSION.encode("ascii"))
        checksum = hasher.hexdigest()[:12]
        base = output_dir / f"{score.stem}-{checksum}"
        cropped = base.with_suffix(".cropped.svg")
        expected = base.with_suffix(".svg")
        outlined = base.with_suffix(".outlined.svg")
        events_path = base.with_suffix(".events.json")

        def _finalize_svg(raw_svg: Path) -> Path:
            if not self.outline_text:
                return raw_svg
            if outlined.is_file() and outlined.stat().st_size:
                return outlined
            if count_svg_text_nodes(raw_svg) == 0:
                return raw_svg
            final_svg, _ = outline_svg_text(raw_svg, outlined)
            return final_svg

        def _cached_svg() -> Path | None:
            if self.outline_text and outlined.is_file() and outlined.stat().st_size:
                return outlined
            if cropped.is_file() and cropped.stat().st_size:
                return _finalize_svg(cropped)
            if expected.is_file() and expected.stat().st_size:
                return _finalize_svg(expected)
            return None

        cached = _cached_svg()
        if cached is not None:
            has_events = events_path.is_file() and events_path.stat().st_size > 0
            if not uses_musnim_ily or has_events:
                return EngravingArtifacts(
                    svg=cached,
                    events_json=events_path if has_events else None,
                )

        command = [executable, "-fsvg", "-dcrop", "-dno-point-and-click"]
        if include_dir.is_dir():
            command.extend(["-I", str(include_dir)])
        command.extend(["-o", str(base), str(score)])
        try:
            result = subprocess.run(
                command, capture_output=True, text=True,
                encoding="utf-8", errors="replace",
                timeout=self.timeout_seconds, check=False,
            )
        except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as error:
            raise LilyPondError(f"Fallo al ejecutar LilyPond: {error}") from error
        if result.returncode:
            raise LilyPondError(
                f"LilyPond devolvió {result.returncode}:\n{result.stderr[-4000:]}"
            )
        candidates = [
            cropped, expected,
            *sorted(output_dir.glob(base.name + "-*.svg")),
        ]
        found_svg: Path | None = None
        for candidate in candidates:
            if candidate.is_file() and candidate.stat().st_size:
                found_svg = _finalize_svg(candidate)
                break
        if found_svg is None:
            raise LilyPondError("LilyPond terminó sin generar SVG")
        found_events = (
            events_path
            if events_path.is_file() and events_path.stat().st_size > 0
            else None
        )
        return EngravingArtifacts(svg=found_svg, events_json=found_events)

    def render_svg(self, source: str | Path, destination: str | Path) -> Path:
        return self.render_score(source, destination).svg


def semantic_note_ids(svg_path: str | Path) -> tuple[str, ...]:
    """Read distinct data-musnim-id attributes in an actual SVG document."""
    path = Path(svg_path)
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as error:
        raise LilyPondError(f"SVG ilegible: {path}") from error
    ids = [
        item.attrib["data-musnim-id"]
        for item in root.iter()
        if "data-musnim-id" in item.attrib
    ]
    if len(ids) != len(set(ids)):
        raise LilyPondError("El SVG contiene identificadores semánticos repetidos")
    return tuple(ids)


def validate_note_coverage(
    expected_in_score_order: tuple[str, ...] | list[str],
    observed_in_svg_order: tuple[str, ...] | list[str],
) -> tuple[str, ...]:
    """Validate 1:1 semantic coverage, preserving the independent score order.

    LilyPond may emit SVG groups in graphical rather than musical order.
    Matching IDs establishes coverage, while musical events own chronology.
    """
    expected = tuple(expected_in_score_order)
    observed = tuple(observed_in_svg_order)
    if (
        any(not isinstance(value, str) or not value for value in expected)
        or len(expected) != len(set(expected))
    ):
        raise LilyPondError("La partitura contiene IDs semánticos inválidos o repetidos")
    if (
        any(not isinstance(value, str) or not value for value in observed)
        or len(observed) != len(set(observed))
    ):
        raise LilyPondError("El SVG contiene IDs semánticos inválidos o repetidos")

    missing = sorted(set(expected) - set(observed))
    extra = sorted(set(observed) - set(expected))
    if missing or extra:
        raise LilyPondError(
            f"IDs ausentes en SVG: {missing}; IDs inesperados en SVG: {extra}"
        )
    return expected
