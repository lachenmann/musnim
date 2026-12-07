"""Deterministic, cross-platform SVG <text> -> <path> outliner for Manim.

Manim Community 0.22 ignores SVG <text> elements (issue #4). LilyPond's
native -fsvg backend preserves all data-musnim-* wrappers while emitting
<text>/<tspan> for typography (TupletNumber, BarNumber, MetronomeMark,
TextScript, LyricText).

This module converts <text> elements in-place into cubic Bezier <path>
outlines inside their original <g data-musnim-*> groups using PyCairo
(a core Manim dependency on macOS, Windows, and Linux), with zero external
binaries, deterministic cross-platform font fallbacks, and zero cost on
SVGs that contain no <text> nodes.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

from .engraving import LilyPondError

SVG_NS = "http://www.w3.org/2000/svg"
OUTLINER_VERSION = "pycairo-outline-v2"
_NUMBER_RE = re.compile(r"^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")

# LilyPond virtual font names that do not exist as OS system font names.
_VIRTUAL_FAMILY_GENERIC: dict[str, str] = {
    "lilypond serif": "serif",
    "lilypond sans serif": "sans-serif",
    "lilypond sans": "sans-serif",
    "lilypond monospace": "monospace",
    "lilypond typewriter": "monospace",
}

_SERIF_ALIASES: frozenset[str] = frozenset({
    "serif",
    "lilypond serif",
    "tex gyre schola",
    "century schoolbook",
    "century schoolbook l",
    "c059",
    "times",
    "times new roman",
    "georgia",
    "dejavu serif",
    "liberation serif",
})

_SANS_ALIASES: frozenset[str] = frozenset({
    "sans",
    "sans-serif",
    "lilypond sans serif",
    "lilypond sans",
    "helvetica",
    "helvetica neue",
    "arial",
    "segoe ui",
    "dejavu sans",
    "liberation sans",
})

_MONO_ALIASES: frozenset[str] = frozenset({
    "mono",
    "monospace",
    "lilypond monospace",
    "lilypond typewriter",
    "courier",
    "courier new",
    "menlo",
    "consolas",
    "dejavu sans mono",
    "liberation mono",
})

_PLATFORM_FALLBACKS: dict[str, dict[str, tuple[str, ...]]] = {
    "win32": {
        "serif": ("serif", "Times New Roman", "Georgia"),
        "sans-serif": ("sans-serif", "Segoe UI", "Arial"),
        "monospace": ("monospace", "Consolas", "Courier New"),
    },
    "darwin": {
        "serif": ("serif", "Times New Roman", "Georgia"),
        "sans-serif": ("sans-serif", "Helvetica Neue", "Arial"),
        "monospace": ("monospace", "Menlo", "Courier New"),
    },
    "linux": {
        "serif": ("serif", "TeX Gyre Schola", "C059", "DejaVu Serif", "Liberation Serif"),
        "sans-serif": ("sans-serif", "DejaVu Sans", "Liberation Sans"),
        "monospace": ("monospace", "DejaVu Sans Mono", "Liberation Mono"),
    },
}


@dataclass(frozen=True)
class TextStyle:
    """Resolved SVG text styling for one <text> or <tspan> run."""

    family: str = "serif"
    font_size: float = 2.0
    weight: str = "normal"
    style: str = "normal"
    anchor: str = "start"
    x: float = 0.0
    y: float = 0.0
    fill: str = "currentColor"


TextToPathFn = Callable[[str, TextStyle], tuple[str, float]]


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_number(raw: str | None, default: float) -> float:
    if raw is None:
        return default
    match = _NUMBER_RE.match(raw)
    if not match:
        return default
    return float(match.group(1))


def _is_bold_weight(weight: str) -> bool:
    token = (weight or "").strip().lower()
    if token in ("bold", "bolder"):
        return True
    if token.isdigit():
        return int(token) >= 600
    return False


def _is_italic_style(style: str) -> bool:
    return (style or "").strip().lower() in ("italic", "oblique")


def _normalize_platform_key(platform_name: str | None = None) -> str:
    plat = (platform_name or sys.platform).lower()
    if plat.startswith("win"):
        return "win32"
    if plat == "darwin" or plat.startswith("mac"):
        return "darwin"
    return "linux"


def resolve_font_candidates(
    family: str,
    *,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """Resolve an SVG CSS ``font-family`` string into deterministic platform fallback candidates.

    Virtual LilyPond family names (e.g. ``'LilyPond Serif'``) are normalized to
    their canonical generic CSS family (``'serif'``) so Cairo on Windows (GDI),
    Linux (Fontconfig), and macOS (CoreText) never degrades serif music text to
    an unrelated sans-serif fallback.
    """
    plat = _normalize_platform_key(platform_name)
    raw_tokens = [
        tok.strip().strip("'\"")
        for tok in (family or "").split(",")
        if tok.strip().strip("'\"")
    ]

    inferred_generic: str | None = None
    candidates: list[str] = []

    def _add(name: str) -> None:
        if name and name not in candidates:
            candidates.append(name)

    for token in raw_tokens:
        low = token.lower()
        if low in _VIRTUAL_FAMILY_GENERIC:
            generic = _VIRTUAL_FAMILY_GENERIC[low]
            inferred_generic = inferred_generic or generic
            _add(generic)
            continue
        if low in _SANS_ALIASES:
            inferred_generic = inferred_generic or "sans-serif"
        elif low in _MONO_ALIASES:
            inferred_generic = inferred_generic or "monospace"
        elif low in _SERIF_ALIASES:
            inferred_generic = inferred_generic or "serif"
        _add(token)

    generic_key = inferred_generic or "serif"
    for fallback in _PLATFORM_FALLBACKS[plat][generic_key]:
        _add(fallback)
    # Guarantee ultimate generic fallback.
    _add(generic_key)
    return tuple(candidates)


def count_svg_text_nodes(svg_path: str | Path) -> int:
    """Count SVG <text> elements in a document."""
    try:
        root = ET.parse(Path(svg_path)).getroot()
    except (ET.ParseError, OSError) as error:
        raise LilyPondError(f"SVG ilegible al contar nodos <text>: {svg_path}") from error
    return sum(1 for el in root.iter() if _local_tag(el.tag) == "text")


def _extract_cairo_path_commands(ctx, scale: float) -> list[str]:
    import cairo

    commands: list[str] = []
    for path_type, points in ctx.copy_path():
        if path_type == cairo.PATH_MOVE_TO:
            commands.append(f"M{points[0] / scale:.4f} {points[1] / scale:.4f}")
        elif path_type == cairo.PATH_LINE_TO:
            commands.append(f"L{points[0] / scale:.4f} {points[1] / scale:.4f}")
        elif path_type == cairo.PATH_CURVE_TO:
            commands.append(
                f"C{points[0] / scale:.4f} {points[1] / scale:.4f} "
                f"{points[2] / scale:.4f} {points[3] / scale:.4f} "
                f"{points[4] / scale:.4f} {points[5] / scale:.4f}"
            )
        elif path_type == cairo.PATH_CLOSE_PATH:
            commands.append("Z")
    return commands


def cairo_text_to_path(text: str, style: TextStyle) -> tuple[str, float]:
    """Outline a text run into an SVG path 'd' string and horizontal advance using PyCairo.

    Renders at 100x scale with hinting disabled so small LilyPond user-unit
    font sizes (e.g. 1.75-2.5) produce crisp, unhinted cubic Bezier outlines
    consistently across macOS, Linux, and Windows.
    """
    try:
        import cairo
    except ImportError as error:
        raise LilyPondError(
            "El SVG contiene nodos <text> de Capa B, pero pycairo no está "
            "disponible en este entorno Python. Instala Manim/pycairo para vectorizarlos."
        ) from error

    scale = 100.0
    slant = (
        cairo.FONT_SLANT_ITALIC
        if _is_italic_style(style.style)
        else cairo.FONT_SLANT_NORMAL
    )
    weight = (
        cairo.FONT_WEIGHT_BOLD
        if _is_bold_weight(style.weight)
        else cairo.FONT_WEIGHT_NORMAL
    )
    font_size = max(style.font_size, 0.01) * scale
    candidates = resolve_font_candidates(style.family)

    surface = cairo.RecordingSurface(cairo.CONTENT_ALPHA, None)
    opts = cairo.FontOptions()
    opts.set_hint_style(cairo.HINT_STYLE_NONE)
    opts.set_hint_metrics(cairo.HINT_METRICS_OFF)

    last_advance = 0.0
    for candidate in candidates:
        ctx = cairo.Context(surface)
        ctx.set_font_options(opts)
        ctx.select_font_face(candidate, slant, weight)
        ctx.set_font_size(font_size)

        extents = ctx.text_extents(text)
        advance = extents.x_advance / scale
        last_advance = advance
        if not text.strip():
            return "", advance

        ox = style.x * scale
        if style.anchor == "middle":
            ox -= extents.x_advance / 2.0
        elif style.anchor == "end":
            ox -= extents.x_advance
        oy = style.y * scale

        ctx.new_path()
        ctx.move_to(ox, oy)
        ctx.text_path(text)
        commands = _extract_cairo_path_commands(ctx, scale)
        if commands:
            return "".join(commands), advance

    return "", last_advance


def _extract_runs(text_el: ET.Element, base: TextStyle) -> list[tuple[str, TextStyle]]:
    """Extract styled text runs from a <text> element and its <tspan> children."""
    runs: list[tuple[str, TextStyle]] = []

    def inherit(el: ET.Element, parent: TextStyle) -> TextStyle:
        return TextStyle(
            family=el.attrib.get("font-family", parent.family),
            font_size=_parse_number(el.attrib.get("font-size"), parent.font_size),
            weight=el.attrib.get("font-weight", parent.weight),
            style=el.attrib.get("font-style", parent.style),
            anchor=el.attrib.get("text-anchor", parent.anchor),
            x=_parse_number(el.attrib.get("x"), parent.x)
            + _parse_number(el.attrib.get("dx"), 0.0),
            y=_parse_number(el.attrib.get("y"), parent.y)
            + _parse_number(el.attrib.get("dy"), 0.0),
            fill=el.attrib.get("fill", parent.fill),
        )

    has_tspans = any(_local_tag(c.tag) == "tspan" for c in text_el)
    if text_el.text and (not has_tspans or text_el.text.strip()):
        runs.append((text_el.text, base))
    for child in text_el:
        if _local_tag(child.tag) == "tspan":
            child_style = inherit(child, base)
            content = "".join(child.itertext())
            if content:
                runs.append((content, child_style))
        if child.tail and (not has_tspans or child.tail.strip()):
            runs.append((child.tail, base))
    return runs


def _build_outlined_node(
    text_el: ET.Element, text_to_path: TextToPathFn
) -> ET.Element | None:
    base = TextStyle(
        family=text_el.attrib.get("font-family", "serif"),
        font_size=_parse_number(text_el.attrib.get("font-size"), 2.0),
        weight=text_el.attrib.get("font-weight", "normal"),
        style=text_el.attrib.get("font-style", "normal"),
        anchor=text_el.attrib.get("text-anchor", "start"),
        x=_parse_number(text_el.attrib.get("x"), 0.0),
        y=_parse_number(text_el.attrib.get("y"), 0.0),
        fill=text_el.attrib.get("fill", "currentColor"),
    )
    runs = _extract_runs(text_el, base)
    if not any(chunk.strip() for chunk, _ in runs):
        return None

    # Single-style common case (LilyPond emits one <tspan> per <text>).
    if len(runs) == 1:
        chunk, run_style = runs[0]
        d, _ = text_to_path(chunk, run_style)
        if not d:
            return None
        path_el = ET.Element(f"{{{SVG_NS}}}path")
        path_el.attrib["d"] = d
        path_el.attrib["fill"] = run_style.fill
        for attr in ("id", "transform", "fill-opacity", "opacity"):
            if attr in text_el.attrib:
                path_el.attrib[attr] = text_el.attrib[attr]
        for k, v in text_el.attrib.items():
            if k.startswith("data-musnim-"):
                path_el.attrib[k] = v
        return path_el

    # Multi-run <text> with several <tspan>s: wrap paths in a <g> preserving attrs.
    group = ET.Element(f"{{{SVG_NS}}}g")
    for attr in ("id", "transform", "opacity"):
        if attr in text_el.attrib:
            group.attrib[attr] = text_el.attrib[attr]
    for k, v in text_el.attrib.items():
        if k.startswith("data-musnim-"):
            group.attrib[k] = v

    cursor_x = base.x
    for idx, (chunk, run_style) in enumerate(runs):
        eff_x = run_style.x if (idx == 0 or run_style.x != base.x) else cursor_x
        eff_style = TextStyle(
            family=run_style.family,
            font_size=run_style.font_size,
            weight=run_style.weight,
            style=run_style.style,
            anchor=run_style.anchor,
            x=eff_x,
            y=run_style.y,
            fill=run_style.fill,
        )
        d, advance = text_to_path(chunk, eff_style)
        cursor_x = eff_x + advance
        if d:
            sub = ET.SubElement(group, f"{{{SVG_NS}}}path")
            sub.attrib["d"] = d
            sub.attrib["fill"] = eff_style.fill
    return group if len(group) else None


def outline_svg_text(
    source: str | Path,
    destination: str | Path | None = None,
    *,
    text_to_path: TextToPathFn | None = None,
) -> tuple[Path, int]:
    """Replace all SVG <text> nodes with vector <path> outlines in-place.

    Preserves every enclosing <g id="..." data-musnim-*> wrapper untouched.
    If the SVG has 0 <text> nodes, returns (Path(source), 0) without writing.
    """
    src = Path(source)
    try:
        ET.register_namespace("", SVG_NS)
        tree = ET.parse(src)
        root = tree.getroot()
    except (ET.ParseError, OSError) as error:
        raise LilyPondError(f"SVG ilegible para vectorización de texto: {src}") from error

    text_count = sum(1 for el in root.iter() if _local_tag(el.tag) == "text")
    if text_count == 0:
        return src, 0

    converter = text_to_path or cairo_text_to_path
    converted = 0
    for parent in root.iter():
        replacements: list[tuple[int, ET.Element | None]] = []
        for idx, child in enumerate(list(parent)):
            if _local_tag(child.tag) != "text":
                continue
            replacements.append((idx, _build_outlined_node(child, converter)))
        for idx, replacement in reversed(replacements):
            if replacement is None:
                del parent[idx]
            else:
                parent[idx] = replacement
                converted += 1

    if destination is None:
        if src.name.endswith(".cropped.svg"):
            dest = src.with_name(src.name[:-len(".cropped.svg")] + ".outlined.svg")
        else:
            dest = src.with_suffix(".outlined.svg")
    else:
        dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tree.write(dest, encoding="utf-8", xml_declaration=True)
    return dest, converted
