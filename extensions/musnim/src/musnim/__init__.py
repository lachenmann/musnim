"""Musical representation, engraving, analysis, and animation tools built alongside Manim Community."""
from __future__ import annotations

import importlib.metadata

from .ratios import (
    JUST,
    PYTHAGOREAN,
    cents,
    fifth_chain,
    monochord_frequency_ratios,
    pitch_to_ratio,
    reduce_octave,
    syntonic_comma,
)
from .engraving import (
    EngravingArtifacts,
    LilyPondError,
    LilyPondRenderer,
    semantic_note_ids,
    validate_note_coverage,
)
from .ledger_lines import (
    associate_ledgers,
    associate_ledgers_from_svg,
)
from .note_event_audio import AVAILABLE_TIMBRES
from .pitch_space import (
    ActiveNoteSnapshot,
    ActivePitchState,
    CircleNodeSpec,
    KeySpec,
    KeyboardLayout,
    PitchClassCircleLayout,
    TonnetzLayout,
    TonnetzNodeSpec,
    TonnetzTriangleSpec,
    active_pitch_state_from_step,
    build_active_pitch_state,
    build_keyboard_layout,
    build_pitch_class_circle,
    build_tonnetz_layout,
    detect_triads,
    format_pitch_name,
    midi_to_pitch_class,
    parse_scientific_pitch,
    pitch_class_name,
    pitch_to_midi,
    pitch_to_pitch_class,
    relative_pitch_ratios,
)
from .scaffold import (
    AVAILABLE_TEMPLATES,
    ScaffoldResult,
    create_project,
    slug_to_pascal_case,
    validate_slug,
)
from .cli import (
    ScoreInspectionReport,
    inspect_score_file,
)
from .selection import ScoreLayerIndex, ScoreSelection
from .svg_text import count_svg_text_nodes, outline_svg_text
from .tempo_map import TempoChange, TempoMap, TempoPause, TempoRamp
from .timeline import (
    CursorKeyframe,
    CursorTrack,
    ScoreTimeline,
    TimelineStep,
    frame_locked_step_budget,
    simulate_frame_locked_clock,
)
from .writing_plan import (
    PlannedLayer,
    ScoreWritingPlan,
    WritingStep,
    build_score_writing_plan,
    draw_style_for_role,
)


def _resolve_version() -> str:
    try:
        return importlib.metadata.version("manim-musnim")
    except importlib.metadata.PackageNotFoundError:
        return "0.1.0"


__version__ = _resolve_version()

# PEP 562 lazy Manim-dependent exports so `import musnim` never imports Manim/Cairo.
_LAZY_MANIM_EXPORTS: dict[str, tuple[str, str]] = {
    "DrawingScore": (".score_drawing_mobject", "DrawingScore"),
    "SelectionBundle": (".score_drawing_mobject", "SelectionBundle"),
    "Spotlight": (".analysis", "Spotlight"),
    "MotifBracket": (".analysis", "MotifBracket"),
    "HarmonicLabel": (".analysis", "HarmonicLabel"),
    "HarmonicRow": (".analysis", "HarmonicRow"),
    "VoiceLeadingArrow": (".analysis", "VoiceLeadingArrow"),
    "ExtractMotif": (".analysis", "ExtractMotif"),
    "spotlight_animations": (".analysis", "spotlight_animations"),
    "restore_spotlight": (".analysis", "restore_spotlight"),
    "PianoKeyboardView": (".views", "PianoKeyboardView"),
    "PitchClassCircleView": (".views", "PitchClassCircleView"),
    "TonnetzView": (".views", "TonnetzView"),
    "ScoreCamera": (".camera", "ScoreCamera"),
    "ScorePlayer": (".playback", "ScorePlayer"),
    "bind_views": (".playback", "bind_views"),
    "CalligraphicDraw": (".writing", "CalligraphicDraw"),
    "DirectionalStrokeDraw": (".writing", "DirectionalStrokeDraw"),
    "WriteScoreFrame": (".writing", "WriteScoreFrame"),
    "build_plan_for_score": (".writing", "build_plan_for_score"),
    "calligraphic_draw": (".writing", "calligraphic_draw"),
    "write_score": (".writing", "write_score"),
    "write_score_frame": (".writing", "write_score_frame"),
}


def __getattr__(name: str):
    if name in _LAZY_MANIM_EXPORTS:
        from importlib import import_module

        mod_name, attr = _LAZY_MANIM_EXPORTS[name]
        module = import_module(mod_name, __name__)
        return getattr(module, attr)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "__version__",
    "AVAILABLE_TEMPLATES",
    "AVAILABLE_TIMBRES",
    "JUST",
    "PYTHAGOREAN",
    "cents",
    "fifth_chain",
    "monochord_frequency_ratios",
    "pitch_to_ratio",
    "reduce_octave",
    "syntonic_comma",
    "EngravingArtifacts",
    "LilyPondError",
    "LilyPondRenderer",
    "semantic_note_ids",
    "validate_note_coverage",
    "associate_ledgers",
    "associate_ledgers_from_svg",
    "count_svg_text_nodes",
    "outline_svg_text",
    "ScaffoldResult",
    "ScoreInspectionReport",
    "create_project",
    "inspect_score_file",
    "slug_to_pascal_case",
    "validate_slug",
    "ScoreLayerIndex",
    "ScoreSelection",
    "TempoChange",
    "TempoMap",
    "TempoPause",
    "TempoRamp",
    "CursorKeyframe",
    "CursorTrack",
    "ScoreTimeline",
    "TimelineStep",
    "frame_locked_step_budget",
    "simulate_frame_locked_clock",
    "ActiveNoteSnapshot",
    "ActivePitchState",
    "CircleNodeSpec",
    "KeySpec",
    "KeyboardLayout",
    "PitchClassCircleLayout",
    "TonnetzLayout",
    "TonnetzNodeSpec",
    "TonnetzTriangleSpec",
    "active_pitch_state_from_step",
    "build_active_pitch_state",
    "build_keyboard_layout",
    "build_pitch_class_circle",
    "build_tonnetz_layout",
    "detect_triads",
    "format_pitch_name",
    "midi_to_pitch_class",
    "parse_scientific_pitch",
    "pitch_class_name",
    "pitch_to_midi",
    "pitch_to_pitch_class",
    "relative_pitch_ratios",
    "PlannedLayer",
    "ScoreWritingPlan",
    "WritingStep",
    "build_score_writing_plan",
    "draw_style_for_role",
    "DrawingScore",
    "SelectionBundle",
    "Spotlight",
    "MotifBracket",
    "HarmonicLabel",
    "HarmonicRow",
    "VoiceLeadingArrow",
    "ExtractMotif",
    "spotlight_animations",
    "restore_spotlight",
    "PianoKeyboardView",
    "PitchClassCircleView",
    "TonnetzView",
    "ScoreCamera",
    "ScorePlayer",
    "bind_views",
    "CalligraphicDraw",
    "DirectionalStrokeDraw",
    "WriteScoreFrame",
    "build_plan_for_score",
    "calligraphic_draw",
    "write_score",
    "write_score_frame",
]
