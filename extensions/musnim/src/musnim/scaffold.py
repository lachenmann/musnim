"""Pure-Python project scaffolder for new Musnim studies and video projects.

Zero top-level Manim dependency so scaffolding runs cleanly on macOS, Windows,
and Linux CI without requiring Cairo/Manim to be imported.
"""
from __future__ import annotations

from dataclasses import dataclass
import keyword
from pathlib import Path
import re

AVAILABLE_TEMPLATES: tuple[str, ...] = ("minimal", "pilot", "expressive")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{1,47}$")


@dataclass(frozen=True)
class ScaffoldResult:
    """Paths and metadata created by ``create_project``."""

    project_dir: Path
    slug: str
    class_name: str
    template: str
    score_ly: Path
    scene_py: Path
    qa_py: Path
    readme_md: Path
    created_files: tuple[Path, ...]


def validate_slug(slug: str) -> str:
    """Validate that ``slug`` is a safe cross-platform folder and Python identifier."""
    if not isinstance(slug, str) or not slug:
        raise ValueError("El slug del proyecto no puede estar vacío.")
    cleaned = slug.strip()
    if cleaned != slug or not _SLUG_RE.match(cleaned):
        raise ValueError(
            f"Slug inválido: {slug!r}. Usa solo minúsculas ASCII, dígitos y guiones bajos "
            "(2–48 caracteres, comenzando por letra, ej. 'bach_prelude_1')."
        )
    if keyword.iskeyword(cleaned):
        raise ValueError(
            f"Slug inválido: {slug!r} es una palabra reservada de Python."
        )
    return cleaned


def slug_to_pascal_case(slug: str) -> str:
    """Convert a validated snake_case slug into a PascalCase Python class prefix."""
    valid = validate_slug(slug)
    parts = [part for part in valid.split("_") if part]
    return "".join(part[0].upper() + part[1:] for part in parts)


def _render_score_ly(slug: str, title: str, composer: str) -> str:
    return f"""\\version "2.24.0"

% {composer} — {title}
% Proyecto generado con `musnim new {slug}` (manifiesto .events.json 100 % automático).
% Cambia \\musnimBarNumbers por \\musnimLayout si prefieres omitir los números de compás.

\\include "musnim.ily"

#(set-global-staff-size 19)

\\header {{
  tagline = ##f
}}

\\paper {{
  #(set-paper-size "a4landscape")
  indent = 0\\mm
  short-indent = 0\\mm
  top-margin = 4\\mm
  bottom-margin = 4\\mm
  left-margin = 6\\mm
  right-margin = 6\\mm
  system-system-spacing.basic-distance = #11
  ragged-last = ##f
  ragged-bottom = ##t
  oddHeaderMarkup = ##f
  evenHeaderMarkup = ##f
  oddFooterMarkup = ##f
  evenFooterMarkup = ##f
}}

global = {{
  \\key c \\major
  \\time 4/4
}}

rh = \\relative c' {{
  \\global
  \\tempo "Moderato"
  c4\\mf e8 g c4 b |
  a4 g8 f e2 | \\break
  d4\\f f8 a b4 g |
  c2 c'2 |
  \\bar "|."
}}

lh = \\relative c {{
  \\global
  c2 e2 |
  f2 c2 | \\break
  g2 g,2 |
  c2 c,2 |
  \\bar "|."
}}

\\score {{
  \\new PianoStaff <<
    \\new Staff = "rh" {{ \\clef treble \\new Voice = "right" \\rh }}
    \\new Staff = "lh" {{ \\clef bass \\new Voice = "left" \\lh }}
  >>
  \\layout {{
    \\musnimBarNumbers
    \\context {{
      \\PianoStaff
      \\override StaffGrouper.staff-staff-spacing.basic-distance = #9
    }}
  }}
}}
"""


def _render_scene_minimal(slug: str, class_name: str, title: str, composer: str) -> str:
    return f'''"""Escena mínima generada por Musnim: escritura caligráfica + reproducción sincronizada."""
from __future__ import annotations

from pathlib import Path

from manim import FadeIn, Line, Scene, Text, Write

from musnim import (
    DrawingScore,
    LilyPondRenderer,
    ScorePlayer,
    write_score_frame,
)
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_rest_events,
)

PROJECT = Path(__file__).resolve().parents[1]
SCORE = PROJECT / "score" / "{slug}.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
CARMINE = "#D45668"
RULE_COLOR = "#24324A"


class {class_name}(Scene):
    """Escena minimalista: partitura caligráfica sincronizada con audio."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(SCORE, PROJECT / "_build" / "lilypond")
        events = tuple(e for e, _ in matched_svg_notes(artifacts.svg, artifacts.events_json))
        rests = read_rest_events(artifacts.events_json)
        dynamics = read_dynamic_events(artifacts.events_json)

        heading = Text(
            "{composer} — {title}",
            font_size=24,
            color=IVORY,
        ).move_to([0.0, 3.45, 0.0])
        rule = Line([-6.4, 3.12, 0.0], [6.4, 3.12, 0.0], color=RULE_COLOR, stroke_width=1.2)

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(4.8)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to([0.0, -0.20, 0.0])
        score.set_color(IVORY)
        for mob in score.layers("staff"):
            mob.set_stroke(color=IVORY, width=0.82, opacity=1.0)

        self.play(Write(heading), FadeIn(rule), run_time=0.65)
        self.add(score)
        self.play(write_score_frame(score, run_time=1.35, draw_stroke_width=1.40))

        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            dynamics=dynamics,
            bpm=88.0,
            timbre="piano_warm",
            sample_rate=44100,
            staff_colors={{"rh": GOLD, "lh": CARMINE}},
            base_color=IVORY,
            playhead_color=GOLD,
        )
        player.play(mode="draw", show_playhead=True, play_audio=True)
        self.wait(0.8)
'''


def _render_scene_pilot(slug: str, class_name: str, title: str, composer: str) -> str:
    return f'''"""Escena piloto generada por Musnim: partitura + teclado + Tonnetz sincronizados."""
from __future__ import annotations

from pathlib import Path

from manim import FadeIn, Line, Scene, Text, Write

from musnim import (
    DrawingScore,
    LilyPondRenderer,
    PianoKeyboardView,
    ScorePlayer,
    TonnetzView,
    write_score_frame,
)
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_rest_events,
)

PROJECT = Path(__file__).resolve().parents[1]
SCORE = PROJECT / "score" / "{slug}.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
CARMINE = "#D45668"
RULE_COLOR = "#24324A"


class {class_name}(Scene):
    """Piloto divulgativo: partitura caligráfica arriba, teclado y Tonnetz abajo."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(SCORE, PROJECT / "_build" / "lilypond")
        events = tuple(e for e, _ in matched_svg_notes(artifacts.svg, artifacts.events_json))
        rests = read_rest_events(artifacts.events_json)
        dynamics = read_dynamic_events(artifacts.events_json)

        heading = Text(
            "{composer} — {title}",
            font_size=23,
            color=IVORY,
        ).move_to([0.0, 3.55, 0.0])
        rule = Line([-6.5, 3.22, 0.0], [6.5, 3.22, 0.0], color=RULE_COLOR, stroke_width=1.2)

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(3.65)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to([0.0, 1.15, 0.0])
        score.set_color(IVORY)
        for mob in score.layers("staff"):
            mob.set_stroke(color=IVORY, width=0.80, opacity=1.0)

        keyboard = PianoKeyboardView(
            low="C2",
            high="C6",
            width=7.4,
            height=1.55,
            staff_colors={{"rh": GOLD, "lh": CARMINE}},
            active_color=GOLD,
        ).move_to([-2.45, -2.15, 0.0])

        tonnetz = TonnetzView(
            tonic="C",
            cols=4,
            rows=3,
            spacing=0.72,
            staff_colors={{"rh": GOLD, "lh": CARMINE}},
        ).move_to([3.85, -2.15, 0.0])
        if tonnetz.height > 2.25:
            tonnetz.scale_to_fit_height(2.25)

        self.play(Write(heading), FadeIn(rule), run_time=0.65)
        self.add(score)
        self.play(
            write_score_frame(score, run_time=1.35, draw_stroke_width=1.35),
            FadeIn(keyboard, run_time=0.80),
            FadeIn(tonnetz, run_time=0.80),
        )

        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            dynamics=dynamics,
            bpm=88.0,
            timbre="piano_warm",
            sample_rate=44100,
            staff_colors={{"rh": GOLD, "lh": CARMINE}},
            base_color=IVORY,
            playhead_color=GOLD,
            views=[keyboard, tonnetz],
        )
        player.play(mode="draw", show_playhead=True, play_audio=True)
        self.wait(0.8)
'''


def _render_scene_expressive(slug: str, class_name: str, title: str, composer: str) -> str:
    return f'''"""Escena expresiva generada por Musnim: ScoreCamera + TempoMap + follow_systems."""
from __future__ import annotations

from pathlib import Path

from manim import FadeIn, Line, MovingCameraScene, Text, Write

from musnim import (
    DrawingScore,
    LilyPondRenderer,
    ScoreCamera,
    ScorePlayer,
    TempoMap,
    write_score_frame,
)
from musnim.semantic_notes import (
    matched_svg_notes,
    read_dynamic_events,
    read_rest_events,
)

PROJECT = Path(__file__).resolve().parents[1]
SCORE = PROJECT / "score" / "{slug}.ly"

BG_COLOR = "#0B111E"
IVORY = "#F3EFE6"
GOLD = "#E6B450"
CARMINE = "#D45668"
RULE_COLOR = "#24324A"

EXPRESSIVE_TEMPO_MAP = (
    TempoMap.constant(88.0)
    .with_ramp(12.0, 16.0, target_bpm=62.0)
)


class {class_name}(MovingCameraScene):
    """Escena expresiva con cámara analítica y ritardando final."""

    def construct(self):
        self.camera.background_color = BG_COLOR

        artifacts = LilyPondRenderer().render_score(SCORE, PROJECT / "_build" / "lilypond")
        events = tuple(e for e, _ in matched_svg_notes(artifacts.svg, artifacts.events_json))
        rests = read_rest_events(artifacts.events_json)
        dynamics = read_dynamic_events(artifacts.events_json)

        heading = Text(
            "{composer} — {title}",
            font_size=23,
            color=IVORY,
        ).move_to([0.0, 3.55, 0.0])
        rule = Line([-6.5, 3.22, 0.0], [6.5, 3.22, 0.0], color=RULE_COLOR, stroke_width=1.2)

        score = DrawingScore(artifacts.svg)
        score.scale_to_fit_height(4.85)
        if score.width > 12.2:
            score.scale_to_fit_width(12.2)
        score.move_to([0.0, -0.10, 0.0])
        score.set_color(IVORY)
        for mob in score.layers("staff"):
            mob.set_stroke(color=IVORY, width=0.82, opacity=1.0)

        camera = ScoreCamera(self, min_width=4.0, default_padding=0.42, keep_in_bounds=True)

        self.play(Write(heading), FadeIn(rule), run_time=0.65)
        self.add(score)
        self.play(write_score_frame(score, run_time=1.35, draw_stroke_width=1.40))
        camera.focus_system(score, 1, padding=0.48, run_time=0.80)

        player = ScorePlayer(
            self,
            score,
            events,
            rests=rests,
            dynamics=dynamics,
            tempo_map=EXPRESSIVE_TEMPO_MAP,
            timbre="piano_warm",
            sample_rate=44100,
            staff_colors={{"rh": GOLD, "lh": CARMINE}},
            base_color=IVORY,
            playhead_color=GOLD,
            camera=camera,
        )
        player.play(
            mode="draw",
            show_playhead=True,
            play_audio=True,
            follow_systems=True,
            camera_padding=0.48,
        )

        camera.reset(run_time=0.75)
        self.wait(0.8)
'''


def _render_qa_script(slug: str, class_name: str) -> str:
    return f'''"""Inspección SVG y QA técnico del proyecto `{slug}`."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

from musnim.cli import inspect_score_file
from musnim.video_qa import VideoQAError, assess_media, inspect_with_ffprobe

PROJECT = Path(__file__).resolve().parent
SCORE = PROJECT / "score" / "{slug}.ly"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="QA SVG y audiovisual de {slug}")
    parser.add_argument(
        "--video",
        type=Path,
        default=None,
        help="Ruta opcional al MP4 renderizado de {class_name} para validar resolución, fps y audio.",
    )
    args = parser.parse_args(argv)

    report = inspect_score_file(SCORE, output_dir=PROJECT / "_build" / "lilypond")
    print(f"SVG:        {{report.svg}}")
    print(f"Manifiesto: {{report.events_json}}")
    print(f"Notas 1:1:  {{report.note_count}} | Silencios: {{report.rest_count}} | Sistemas: {{report.systems}}")
    print(f"Líneas ad.: {{report.assigned_ledgers}} asignadas ({{report.unassigned_ledgers}} sin asignar)")
    print(f"Nodos <text> restantes: {{report.remaining_text_nodes}}")

    if not report.ok:
        raise SystemExit(f"QA SVG fallido: {{'; '.join(report.errors)}}")

    if args.video is not None:
        try:
            media = assess_media(inspect_with_ffprobe(args.video))
        except VideoQAError as error:
            raise SystemExit(f"QA VIDEO fallido: {{error}}") from error
        print(
            f"MP4 OK: {{args.video}} ({{media['width']}}x{{media['height']}}@{{media['fps']}}fps, "
            f"{{media['duration_seconds']:.2f}}s, {{media['video_codec']}}/{{media['audio_codec']}})"
        )

    print("OK: proyecto `{slug}` verificado correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _render_readme(
    slug: str,
    class_name: str,
    title: str,
    composer: str,
    template: str,
) -> str:
    return f"""# {composer} — {title}

Proyecto generado con `musnim new {slug} --template {template}`.

## Estructura

- `score/{slug}.ly`: partitura LilyPond 2.26 con `\\include "musnim.ily"` (manifiesto `.events.json` 100 % automático).
- `scenes/{slug}_demo.py`: escena Manim `{class_name}` (plantilla `{template}`).
- `qa_{slug}.py`: inspección de SVG (`0 <text>`, `0` líneas adicionales sin asignar) y QA técnico opcional del MP4.
- `audio/`: reservado para grabaciones autorizadas externas (opcional).

## Comandos rápidos

1. **Inspeccionar grabado y manifiesto automático:**
   ```bash
   musnim inspect score/{slug}.ly
   ```
   *(o `python qa_{slug}.py`)*

2. **Renderizar en Manim:**
   - Borrador rápido (`480p15`):
     ```bash
     manim render -ql scenes/{slug}_demo.py {class_name}
     ```
   - Piloto HD (`720p30`):
     ```bash
     manim render -qm scenes/{slug}_demo.py {class_name}
     ```
   - Calidad final (`1080p60`):
     ```bash
     manim render -qh scenes/{slug}_demo.py {class_name}
     ```

3. **Validar MP4 renderizado:**
   ```bash
   python qa_{slug}.py --video media/videos/{slug}_demo/720p30/{class_name}.mp4
   ```
"""


def _render_gitignore() -> str:
    return """_build/
media/
__pycache__/
*.pyc
*.wav
*.mp4
*.tmp
"""


def create_project(
    target_dir: str | Path,
    slug: str,
    *,
    title: str | None = None,
    composer: str | None = None,
    template: str = "pilot",
    overwrite: bool = False,
) -> ScaffoldResult:
    """Create a ready-to-compile Musnim project directory from a clean template."""
    valid_slug = validate_slug(slug)
    if template not in AVAILABLE_TEMPLATES:
        raise ValueError(
            f"Plantilla desconocida: {template!r}. Opciones válidas: {', '.join(AVAILABLE_TEMPLATES)}."
        )

    base_dir = Path(target_dir)
    project_dir = base_dir / valid_slug
    if project_dir.exists():
        if project_dir.is_file():
            raise FileExistsError(f"Ya existe un archivo en {project_dir}")
        if not overwrite and any(project_dir.iterdir()):
            raise FileExistsError(
                f"El directorio destino ya existe y no está vacío: {project_dir}. "
                "Usa overwrite=True (o --overwrite) para reemplazarlo."
            )

    pascal = slug_to_pascal_case(valid_slug)
    class_name = f"{pascal}Demo"
    eff_title = title.strip() if title and title.strip() else valid_slug.replace("_", " ").title()
    eff_composer = composer.strip() if composer and composer.strip() else "Estudio Musnim"

    score_dir = project_dir / "score"
    scenes_dir = project_dir / "scenes"
    audio_dir = project_dir / "audio"
    for directory in (score_dir, scenes_dir, audio_dir):
        directory.mkdir(parents=True, exist_ok=True)

    if template == "minimal":
        scene_src = _render_scene_minimal(valid_slug, class_name, eff_title, eff_composer)
    elif template == "pilot":
        scene_src = _render_scene_pilot(valid_slug, class_name, eff_title, eff_composer)
    else:
        scene_src = _render_scene_expressive(valid_slug, class_name, eff_title, eff_composer)

    files_to_write: list[tuple[Path, str]] = [
        (project_dir / "README.md", _render_readme(valid_slug, class_name, eff_title, eff_composer, template)),
        (project_dir / ".gitignore", _render_gitignore()),
        (audio_dir / ".gitkeep", ""),
        (score_dir / f"{valid_slug}.ly", _render_score_ly(valid_slug, eff_title, eff_composer)),
        (scenes_dir / f"{valid_slug}_demo.py", scene_src),
        (project_dir / f"qa_{valid_slug}.py", _render_qa_script(valid_slug, class_name)),
    ]

    created: list[Path] = []
    for path, content in files_to_write:
        path.write_text(content, encoding="utf-8", newline="\n")
        created.append(path)

    return ScaffoldResult(
        project_dir=project_dir,
        slug=valid_slug,
        class_name=class_name,
        template=template,
        score_ly=score_dir / f"{valid_slug}.ly",
        scene_py=scenes_dir / f"{valid_slug}_demo.py",
        qa_py=project_dir / f"qa_{valid_slug}.py",
        readme_md=project_dir / "README.md",
        created_files=tuple(created),
    )
