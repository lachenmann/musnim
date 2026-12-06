"""Musical representation tools built alongside Manim Community."""

from .ratios import (
    JUST, PYTHAGOREAN, cents, fifth_chain, monochord_frequency_ratios,
    pitch_to_ratio, reduce_octave, syntonic_comma,
)
from .engraving import (
    EngravingArtifacts, LilyPondError, LilyPondRenderer,
    semantic_note_ids, validate_note_coverage,
)
from .svg_text import count_svg_text_nodes, outline_svg_text

__version__ = "0.1.0a0"
__all__ = [
    "JUST", "PYTHAGOREAN", "cents", "fifth_chain",
    "monochord_frequency_ratios", "pitch_to_ratio", "reduce_octave",
    "syntonic_comma", "EngravingArtifacts", "LilyPondError",
    "LilyPondRenderer", "semantic_note_ids", "validate_note_coverage",
    "count_svg_text_nodes", "outline_svg_text",
]
