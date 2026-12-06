"""Visual musical-analysis primitives built on Manim and DrawingScore.

Provides five reusable, composable disclosure primitives:
1. Spotlight / spotlight_animations / restore_spotlight
2. MotifBracket
3. HarmonicLabel & HarmonicRow
4. VoiceLeadingArrow
5. ExtractMotif
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import math
import warnings

import numpy as np
from manim import (
    Create,
    CurvedArrow,
    DOWN,
    FadeIn,
    GOLD_C,
    GREY_B,
    LEFT,
    MathTex,
    RIGHT,
    Text,
    UP,
    VGroup,
    VMobject,
    WHITE,
)

from .engraving import LilyPondError
from .score_drawing_mobject import DrawingScore, SelectionBundle
from .selection import ScoreSelection


# ---------------------------------------------------------------------------
# 1. Spotlight
# ---------------------------------------------------------------------------

def _leaf_set(mobjects: Iterable[VMobject]) -> list[VMobject]:
    seen: set[int] = set()
    leaves: list[VMobject] = []
    for mob in mobjects:
        for leaf in mob.family_members_with_points():
            key = id(leaf)
            if key not in seen:
                seen.add(key)
                leaves.append(leaf)
    return leaves


class Spotlight:
    """Dim the rest of a DrawingScore while highlighting one or more selections."""

    def __init__(
        self,
        score: DrawingScore,
        highlights: Iterable[tuple[ScoreSelection, object]],
        *,
        dim_opacity: float = 0.20,
        dim_color=GREY_B,
        base_color=WHITE,
        include_shared_beams: bool = False,
        include_slurs: bool = True,
        include_dynamics: bool = False,
    ):
        self.score = score
        self.highlights = tuple(highlights)
        self.dim_opacity = float(dim_opacity)
        self.dim_color = dim_color
        self.base_color = base_color
        self.bundles: tuple[tuple[SelectionBundle, object], ...] = tuple(
            (
                score.bundle(
                    sel,
                    include_shared_beams=include_shared_beams,
                    include_slurs=include_slurs,
                    include_dynamics=include_dynamics,
                ),
                color,
            )
            for sel, color in self.highlights
        )

    def apply_animations(self) -> list:
        """Return animations dimming unselected graphics and coloring each selection."""
        highlighted_ids: set[int] = set()
        groups_by_color: list[tuple[list[VMobject], object]] = []

        for bundle, color in self.bundles:
            leaves = _leaf_set(bundle.mobjects)
            for leaf in leaves:
                highlighted_ids.add(id(leaf))
            if leaves:
                groups_by_color.append((leaves, color))

        dimmed = [
            leaf
            for leaf in _leaf_set((self.score,))
            if id(leaf) not in highlighted_ids
        ]

        anims: list = []
        if dimmed:
            dim_group = VGroup(*dimmed)
            anims.append(
                dim_group.animate.set_color(self.dim_color).set_opacity(self.dim_opacity)
            )
        for leaves, color in groups_by_color:
            hi_group = VGroup(*leaves)
            anims.append(hi_group.animate.set_color(color).set_opacity(1.0))
        return anims

    def restore_animations(self, *, base_color=None) -> list:
        """Return animations restoring the entire score to full opacity and base color."""
        target_color = self.base_color if base_color is None else base_color
        return [self.score.animate.set_color(target_color).set_opacity(1.0)]


def spotlight_animations(
    score: DrawingScore,
    highlights: Iterable[tuple[ScoreSelection, object]],
    *,
    dim_opacity: float = 0.20,
    dim_color=GREY_B,
    include_shared_beams: bool = False,
    include_slurs: bool = True,
    include_dynamics: bool = False,
) -> list:
    """Convenience helper returning animations for a multi-palette Spotlight."""
    return Spotlight(
        score,
        highlights,
        dim_opacity=dim_opacity,
        dim_color=dim_color,
        include_shared_beams=include_shared_beams,
        include_slurs=include_slurs,
        include_dynamics=include_dynamics,
    ).apply_animations()


def restore_spotlight(score: DrawingScore, *, base_color=WHITE) -> list:
    """Restore a DrawingScore after a Spotlight back to uniform color and full opacity."""
    return [score.animate.set_color(base_color).set_opacity(1.0)]


# ---------------------------------------------------------------------------
# 2. MotifBracket
# ---------------------------------------------------------------------------

def _make_label_mobject(
    text: str,
    *,
    color,
    font_size: float,
    use_math_tex: bool = False,
) -> VMobject:
    if use_math_tex:
        return MathTex(text, font_size=font_size, color=color)
    return Text(text, font_size=font_size, color=color)


class MotifBracket(VGroup):
    """Horizontal square bracket + label anchored above or below a ScoreSelection."""

    def __init__(
        self,
        score: DrawingScore,
        selection: ScoreSelection,
        label_text: str,
        *,
        side: str = "above",
        color=GOLD_C,
        font_size: float = 20.0,
        use_math_tex: bool = False,
        buff: float = 0.16,
        label_buff: float = 0.12,
        h_pad: float = 0.08,
        tip_length: float = 0.12,
        stroke_width: float = 2.4,
        allow_cross_system: bool = False,
        include_shared_beams: bool = False,
    ):
        super().__init__()
        if not selection:
            raise LilyPondError("MotifBracket requiere una selección no vacía")
        if side not in ("above", "below"):
            raise ValueError(f"side debe ser 'above' o 'below', recibido: {side!r}")

        systems = score.select(selection.events).systems
        if len(systems) > 1:
            msg = (
                f"MotifBracket '{label_text}' cruza múltiples sistemas {systems}; "
                "divide la selección por sistema con .by_system(...)."
            )
            if not allow_cross_system:
                raise LilyPondError(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)
            selection = score.select(selection.events).by_system(systems[0])
            systems = (systems[0],)

        bundle = score.bundle(selection, include_shared_beams=include_shared_beams)
        vg = bundle.as_vgroup()
        x_left = float(vg.get_left()[0]) - h_pad
        x_right = float(vg.get_right()[0]) + h_pad

        # Respect the enclosing staff's top/bottom so the bracket never collides with staff lines.
        y_top = float(vg.get_top()[1])
        y_bottom = float(vg.get_bottom()[1])
        staves = selection.staves
        sys_filter = systems[0] if systems else None
        for st_name in staves or (None,):
            for st_mob in score.layers("staff", staff=st_name, system=sys_filter):
                y_top = max(y_top, float(st_mob.get_top()[1]))
                y_bottom = min(y_bottom, float(st_mob.get_bottom()[1]))

        bracket = VMobject(color=color, stroke_width=stroke_width)
        if side == "above":
            y_bar = y_top + buff + tip_length
            y_tip = y_top + buff
            bracket.set_points_as_corners([
                [x_left, y_tip, 0.0],
                [x_left, y_bar, 0.0],
                [x_right, y_bar, 0.0],
                [x_right, y_tip, 0.0],
            ])
        else:
            y_bar = y_bottom - buff - tip_length
            y_tip = y_bottom - buff
            bracket.set_points_as_corners([
                [x_left, y_tip, 0.0],
                [x_left, y_bar, 0.0],
                [x_right, y_bar, 0.0],
                [x_right, y_tip, 0.0],
            ])

        label = _make_label_mobject(
            label_text, color=color, font_size=font_size, use_math_tex=use_math_tex
        )
        direction = UP if side == "above" else DOWN
        label.next_to(bracket, direction, buff=label_buff)

        self.bracket = bracket
        self.label = label
        self.selection = selection
        self.side = side
        self.add(bracket, label)

    def create_animations(self) -> list:
        return [Create(self.bracket), FadeIn(self.label)]


# ---------------------------------------------------------------------------
# 3. HarmonicLabel & HarmonicRow
# ---------------------------------------------------------------------------

class HarmonicLabel(VGroup):
    """Single Roman numeral / harmonic analysis label anchored at (x, baseline_y)."""

    def __init__(
        self,
        symbol: str,
        *,
        x: float,
        baseline_y: float,
        color=GOLD_C,
        font_size: float = 22.0,
        use_math_tex: bool = False,
        selection: ScoreSelection | None = None,
    ):
        super().__init__()
        self.symbol = symbol
        self.selection = selection
        self.anchor_x = float(x)
        self.baseline_y = float(baseline_y)
        mob = _make_label_mobject(
            symbol, color=color, font_size=font_size, use_math_tex=use_math_tex
        )
        mob.move_to([self.anchor_x, self.baseline_y, 0.0])
        self.label_mob = mob
        self.add(mob)


class HarmonicRow(VGroup):
    """Common-baseline row of HarmonicLabels aligned to chord centers with overlap prevention."""

    def __init__(self, labels: Sequence[HarmonicLabel]):
        super().__init__()
        self.labels: tuple[HarmonicLabel, ...] = tuple(labels)
        for item in self.labels:
            self.add(item)

    @classmethod
    def from_chords(
        cls,
        score: DrawingScore,
        items: Sequence[tuple[ScoreSelection, str]],
        *,
        system: int | None = None,
        side: str = "below",
        buff: float = 0.42,
        color=GOLD_C,
        font_size: float = 22.0,
        use_math_tex: bool = False,
        min_gap: float = 0.12,
        baseline_y: float | None = None,
    ) -> HarmonicRow:
        if not items:
            raise LilyPondError("HarmonicRow requiere al menos un acorde etiquetado")
        if side not in ("below", "above"):
            raise ValueError(f"side debe ser 'below' o 'above', recibido: {side!r}")

        # Compute common horizontal centers and vertical bounds across all chords + system staves.
        centers_x: list[float] = []
        y_lows: list[float] = []
        y_highs: list[float] = []
        detected_systems: set[int] = set()

        for sel, _ in items:
            if not sel:
                raise LilyPondError("HarmonicRow recibió una selección de acorde vacía")
            heads = VGroup(*(score.note(nid) for nid in sel.ids))
            centers_x.append(float(heads.get_center()[0]))
            bundle = score.bundle(sel)
            vg = bundle.as_vgroup()
            y_lows.append(float(vg.get_bottom()[1]))
            y_highs.append(float(vg.get_top()[1]))
            detected_systems.update(score.select(sel.events).systems)

        eff_sys = system if system is not None else (
            next(iter(sorted(detected_systems))) if len(detected_systems) == 1 else None
        )
        if eff_sys is not None:
            for st in score.layers("staff", system=eff_sys):
                y_lows.append(float(st.get_bottom()[1]))
                y_highs.append(float(st.get_top()[1]))

        if baseline_y is None:
            y_base = (min(y_lows) - buff) if side == "below" else (max(y_highs) + buff)
        else:
            y_base = float(baseline_y)

        built = [
            HarmonicLabel(
                symbol,
                x=cx,
                baseline_y=y_base,
                color=color,
                font_size=font_size,
                use_math_tex=use_math_tex,
                selection=sel,
            )
            for (sel, symbol), cx in zip(items, centers_x)
        ]

        # Basic horizontal overlap prevention (left-to-right pass preserving baseline).
        ordered = sorted(built, key=lambda lbl: float(lbl.get_center()[0]))
        for i in range(1, len(ordered)):
            prev_right = float(ordered[i - 1].get_right()[0])
            curr_left = float(ordered[i].get_left()[0])
            overlap = (prev_right + min_gap) - curr_left
            if overlap > 0:
                ordered[i].shift(RIGHT * overlap)

        return cls(built)


# ---------------------------------------------------------------------------
# 4. VoiceLeadingArrow
# ---------------------------------------------------------------------------

def _resolve_single_note_id(note: str | ScoreSelection) -> str:
    if isinstance(note, str):
        return note
    if isinstance(note, ScoreSelection):
        if len(note) != 1:
            raise LilyPondError(
                f"VoiceLeadingArrow requiere exactamente 1 nota; recibidas: {len(note)}"
            )
        return note.ids[0]
    raise TypeError(f"Se esperaba ID de nota o ScoreSelection de 1 nota: {note!r}")


class VoiceLeadingArrow(VGroup):
    """Curved Bezier arrow connecting two noteheads with automatic endpoint clearance."""

    def __init__(
        self,
        score: DrawingScore,
        source: str | ScoreSelection,
        target: str | ScoreSelection,
        *,
        color=GOLD_C,
        angle: float | None = None,
        curve: str = "above",
        clearance_scale: float = 0.85,
        stroke_width: float = 2.6,
        tip_length: float = 0.14,
        label_text: str | None = None,
        label_font_size: float = 17.0,
    ):
        super().__init__()
        src_id = _resolve_single_note_id(source)
        dst_id = _resolve_single_note_id(target)
        if src_id == dst_id:
            raise LilyPondError(f"VoiceLeadingArrow origen y destino idénticos: {src_id}")

        src_mob = score.note(src_id)
        dst_mob = score.note(dst_id)
        p1 = np.array(src_mob.get_center(), dtype=float)
        p2 = np.array(dst_mob.get_center(), dtype=float)
        vec = p2 - p1
        dist = float(np.linalg.norm(vec))
        if dist < 1e-6:
            raise LilyPondError(
                f"VoiceLeadingArrow: notas {src_id} y {dst_id} coinciden en posición"
            )
        unit = vec / dist

        # Keep both ends outside the notehead envelopes so heads remain unobstructed.
        src_rad = max(float(src_mob.width), float(src_mob.height)) * 0.5 * clearance_scale
        dst_rad = max(float(dst_mob.width), float(dst_mob.height)) * 0.5 * clearance_scale
        max_trim = dist * 0.35
        start_pt = p1 + unit * min(src_rad, max_trim)
        end_pt = p2 - unit * min(dst_rad, max_trim)

        if angle is None:
            going_right = p2[0] >= p1[0]
            if curve == "above":
                eff_angle = -0.55 if going_right else 0.55
            elif curve == "below":
                eff_angle = 0.55 if going_right else -0.55
            else:
                eff_angle = -0.45
        else:
            eff_angle = float(angle)

        arrow = CurvedArrow(
            start_pt,
            end_pt,
            angle=eff_angle,
            color=color,
            stroke_width=stroke_width,
            tip_length=tip_length,
        )
        self.arrow = arrow
        self.source_id = src_id
        self.target_id = dst_id
        self.start_point = start_pt
        self.end_point = end_pt
        self.add(arrow)

        self.label: VMobject | None = None
        if label_text:
            lbl = Text(label_text, font_size=label_font_size, color=color)
            mid = arrow.point_from_proportion(0.5)
            offset = UP * 0.22 if eff_angle < 0 else DOWN * 0.22
            lbl.move_to(mid + offset)
            self.label = lbl
            self.add(lbl)


# ---------------------------------------------------------------------------
# 5. ExtractMotif
# ---------------------------------------------------------------------------

@dataclass
class ExtractMotif:
    """Clone a SelectionBundle visually and animate it into a comparison area."""

    score: DrawingScore
    selection: ScoreSelection
    color: object = GOLD_C
    include_shared_beams: bool = False
    include_slurs: bool = True

    def __post_init__(self) -> None:
        if not self.selection:
            raise LilyPondError("ExtractMotif requiere una selección no vacía")
        self.bundle = self.score.bundle(
            self.selection,
            include_shared_beams=self.include_shared_beams,
            include_slurs=self.include_slurs,
        )
        self.clone: VGroup = self.bundle.clone()

    def move_animations(
        self,
        target_point,
        *,
        scale: float = 1.35,
        color=None,
        label_text: str | None = None,
        label_side: str = "left",
        label_buff: float = 0.28,
        label_font_size: float = 20.0,
    ) -> tuple[VGroup, list]:
        """Build a transformed destination clone + optional label without mutating the score."""
        eff_color = self.color if color is None else color
        destination = self.clone.copy()
        destination.scale(scale)
        destination.move_to(target_point)
        destination.set_color(eff_color)
        destination.set_opacity(1.0)

        anims: list = [
            self.clone.animate.scale(scale)
            .move_to(target_point)
            .set_color(eff_color)
            .set_opacity(1.0)
        ]

        group = VGroup(self.clone)
        if label_text:
            side_vec = {"left": LEFT, "right": RIGHT, "above": UP, "below": DOWN}.get(
                label_side, LEFT
            )
            lbl = Text(label_text, font_size=label_font_size, color=eff_color)
            lbl.next_to(destination, side_vec, buff=label_buff)
            anims.append(FadeIn(lbl))
            group.add(lbl)
        return group, anims
