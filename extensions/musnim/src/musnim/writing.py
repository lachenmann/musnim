"""Manim calligraphic score-writing engine (3Blue1Brown outline -> fill aesthetic).

Handles LilyPond SVG glyphs accurately — including filled paths whose native
``stroke_width == 0`` — by applying a clean temporary drawing stroke during the
outline phase and restoring every leaf's exact resting ``fill_opacity``,
``stroke_width``, and ``stroke_opacity`` upon completion.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from manim import (
    Animation,
    AnimationGroup,
    LaggedStart,
    Succession,
    VMobject,
)
import numpy as np

from .score_drawing_mobject import DrawingScore
from .selection import ScoreLayerIndex
from .semantic_notes import NoteEvent, RestEvent
from .writing_plan import (
    FRAME_ROLE_ORDER,
    PlannedLayer,
    ScoreWritingPlan,
    build_score_writing_plan,
    draw_style_for_role,
)


# ---------------------------------------------------------------------------
# Resting style snapshot & clean hiding/restoring helpers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LeafStyle:
    """Exact resting visual attributes of one Manim VMobject leaf."""

    fill_color: object
    fill_opacity: float
    stroke_color: object
    stroke_width: float
    stroke_opacity: float


def capture_leaf_style(leaf: VMobject) -> LeafStyle:
    return LeafStyle(
        fill_color=leaf.get_fill_color(),
        fill_opacity=float(leaf.get_fill_opacity()),
        stroke_color=leaf.get_stroke_color(),
        stroke_width=float(leaf.get_stroke_width()),
        stroke_opacity=float(leaf.get_stroke_opacity()),
    )


def ensure_score_styles(score: DrawingScore) -> dict[int, LeafStyle]:
    """Capture resting styles for all leaves on ``score`` once (never overwriting hidden zeros)."""
    cache: dict[int, LeafStyle] | None = getattr(score, "_musnim_writing_styles", None)
    if cache is None:
        cache = {}
        setattr(score, "_musnim_writing_styles", cache)
    for leaf in score.family_members_with_points():
        key = id(leaf)
        if key not in cache:
            cache[key] = capture_leaf_style(leaf)
    return cache


def hide_mobjects(
    mobjects: Iterable[VMobject],
    style_cache: dict[int, LeafStyle],
) -> None:
    """Hide mobjects cleanly while preserving their resting styles in ``style_cache``."""
    for mob in mobjects:
        for leaf in mob.family_members_with_points():
            key = id(leaf)
            if key not in style_cache:
                style_cache[key] = capture_leaf_style(leaf)
            leaf.set_fill(opacity=0.0)
            leaf.set_stroke(opacity=0.0)


def restore_mobject_style(
    mob: VMobject,
    style_cache: Mapping[int, LeafStyle] | None = None,
    *,
    color_override=None,
) -> None:
    """Restore a mobject's leaves to their exact resting fill & stroke attributes."""
    for leaf in mob.family_members_with_points():
        orig = style_cache.get(id(leaf)) if style_cache else None
        if orig is None:
            continue
        fill_c = color_override if color_override is not None else orig.fill_color
        stroke_c = color_override if color_override is not None else orig.stroke_color
        leaf.set_fill(color=fill_c, opacity=orig.fill_opacity)
        leaf.set_stroke(
            color=stroke_c,
            width=orig.stroke_width,
            opacity=orig.stroke_opacity,
        )


def _orient_left_to_right(mob: VMobject) -> None:
    """Ensure horizontal stroke paths sweep smoothly left-to-right."""
    pts = mob.points
    if len(pts) >= 2 and float(pts[0][0]) > float(pts[-1][0]) + 1e-6:
        mob.reverse_points()


# ---------------------------------------------------------------------------
# Core calligraphic animations (outline -> fill & directional stroke)
# ---------------------------------------------------------------------------


class CalligraphicDraw(Animation):
    """3Blue1Brown-style outline -> fill animation for LilyPond filled SVG glyphs.

    Handles glyphs whose native ``stroke_width == 0`` by drawing a crisp
    temporary outline matching the glyph's color during ``[0, outline_fraction]``,
    smoothly filling the interior during ``[outline_fraction, 1]``, and
    restoring exact original ``fill_opacity``, ``stroke_width``, and
    ``stroke_opacity`` on ``finish()``.
    """

    def __init__(
        self,
        mobject: VMobject,
        *,
        target_color=None,
        draw_stroke_width: float = 1.6,
        outline_fraction: float = 0.52,
        lag_ratio: float = 0.12,
        style_cache: Mapping[int, LeafStyle] | None = None,
        run_time: float = 0.28,
        **kwargs,
    ):
        self.target_color = target_color
        self.draw_stroke_width = float(draw_stroke_width)
        self.outline_fraction = min(max(float(outline_fraction), 0.15), 0.85)
        self.custom_lag_ratio = max(0.0, float(lag_ratio))
        self.style_cache = style_cache
        self._leaf_records: list[tuple[VMobject, VMobject, LeafStyle, object, object]] = []
        super().__init__(mobject, run_time=run_time, **kwargs)

    def begin(self) -> None:
        super().begin()
        live_leaves = list(self.mobject.family_members_with_points())
        start_leaves = list(self.starting_mobject.family_members_with_points())
        paired = list(zip(live_leaves, start_leaves))
        # Multi-glyph groups (KeySignature, ff, Largo, rit.) write left-to-right.
        paired.sort(key=lambda pair: float(pair[1].get_left()[0]))

        self._leaf_records = []
        for live, start in paired:
            orig = (
                self.style_cache.get(id(live))
                if self.style_cache is not None
                else None
            )
            if orig is None:
                orig = capture_leaf_style(start)
            final_fill = self.target_color if self.target_color is not None else orig.fill_color
            final_stroke = self.target_color if self.target_color is not None else orig.stroke_color
            self._leaf_records.append((live, start, orig, final_fill, final_stroke))
            live.set_fill(color=final_fill, opacity=0.0)
            live.set_stroke(color=final_fill, width=self.draw_stroke_width, opacity=0.0)

    def _sub_alpha(self, alpha: float, index: int, total: int) -> float:
        if total <= 1 or self.custom_lag_ratio <= 0.0:
            return alpha
        span = 1.0 + self.custom_lag_ratio * (total - 1)
        start = (index * self.custom_lag_ratio) / span
        width = 1.0 / span
        return float(np.clip((alpha - start) / width, 0.0, 1.0))

    def interpolate_mobject(self, alpha: float) -> None:
        n = len(self._leaf_records)
        cut = self.outline_fraction
        inv_cut = 1.0 / cut
        inv_tail = 1.0 / max(1e-6, 1.0 - cut)

        for idx, (live, start, orig, final_fill, final_stroke) in enumerate(self._leaf_records):
            a = self._sub_alpha(alpha, idx, n)
            if a <= 1e-6:
                live.set_fill(opacity=0.0)
                live.set_stroke(opacity=0.0)
                continue

            if a < cut:
                u = a * inv_cut
                live.pointwise_become_partial(start, 0.0, u)
                live.set_fill(color=final_fill, opacity=0.0)
                live.set_stroke(
                    color=final_fill,
                    width=self.draw_stroke_width,
                    opacity=1.0,
                )
            else:
                v = min(1.0, (a - cut) * inv_tail)
                live.pointwise_become_partial(start, 0.0, 1.0)
                live.set_fill(color=final_fill, opacity=orig.fill_opacity * v)
                cur_w = self.draw_stroke_width + (orig.stroke_width - self.draw_stroke_width) * v
                cur_op = 1.0 + (orig.stroke_opacity - 1.0) * v
                live.set_stroke(
                    color=final_stroke if orig.stroke_width > 0 else final_fill,
                    width=max(0.0, cur_w),
                    opacity=max(0.0, cur_op),
                )

    def finish(self) -> None:
        for live, start, orig, final_fill, final_stroke in self._leaf_records:
            live.points = start.points.copy()
            live.set_fill(color=final_fill, opacity=orig.fill_opacity)
            live.set_stroke(
                color=final_stroke,
                width=orig.stroke_width,
                opacity=orig.stroke_opacity,
            )
        super().finish()


class DirectionalStrokeDraw(Animation):
    """Smooth directional stroke animation for staves, ledgers, stems, beams, ties, and slurs.

    Supports both pure stroked lines (``staff``, ``hairpin``) and LilyPond filled
    thin rectangles/curves (``barline``, ``ledger``, ``stem``, ``beam``, ``brace``),
    orienting horizontal strokes left-to-right and restoring exact resting style
    on ``finish()``.
    """

    def __init__(
        self,
        mobject: VMobject,
        *,
        target_color=None,
        draw_stroke_width: float = 1.45,
        lag_ratio: float = 0.14,
        orient_ltr: bool = True,
        style_cache: Mapping[int, LeafStyle] | None = None,
        run_time: float = 0.28,
        **kwargs,
    ):
        self.target_color = target_color
        self.draw_stroke_width = float(draw_stroke_width)
        self.custom_lag_ratio = max(0.0, float(lag_ratio))
        self.orient_ltr = bool(orient_ltr)
        self.style_cache = style_cache
        self._leaf_records: list[tuple[VMobject, VMobject, LeafStyle, object, object, bool]] = []
        super().__init__(mobject, run_time=run_time, **kwargs)

    def begin(self) -> None:
        super().begin()
        live_leaves = list(self.mobject.family_members_with_points())
        start_leaves = list(self.starting_mobject.family_members_with_points())
        paired = list(zip(live_leaves, start_leaves))

        self._leaf_records = []
        for live, start in paired:
            orig = (
                self.style_cache.get(id(live))
                if self.style_cache is not None
                else None
            )
            if orig is None:
                orig = capture_leaf_style(start)
            if self.orient_ltr:
                _orient_left_to_right(start)
            # Detect pure open line/curve (e.g. 4-point staff line or hairpin) vs filled path
            is_open_stroke = (orig.stroke_width > 0.0 and len(start.points) <= 8)
            final_fill = self.target_color if self.target_color is not None else orig.fill_color
            final_stroke = self.target_color if self.target_color is not None else orig.stroke_color
            self._leaf_records.append(
                (live, start, orig, final_fill, final_stroke, is_open_stroke)
            )
            live.set_fill(opacity=0.0)
            live.set_stroke(opacity=0.0)

    def _sub_alpha(self, alpha: float, index: int, total: int) -> float:
        if total <= 1 or self.custom_lag_ratio <= 0.0:
            return alpha
        span = 1.0 + self.custom_lag_ratio * (total - 1)
        start = (index * self.custom_lag_ratio) / span
        width = 1.0 / span
        return float(np.clip((alpha - start) / width, 0.0, 1.0))

    def interpolate_mobject(self, alpha: float) -> None:
        n = len(self._leaf_records)
        for idx, (live, start, orig, final_fill, final_stroke, is_open_stroke) in enumerate(
            self._leaf_records
        ):
            a = self._sub_alpha(alpha, idx, n)
            if a <= 1e-6:
                live.set_fill(opacity=0.0)
                live.set_stroke(opacity=0.0)
                continue

            if is_open_stroke:
                live.pointwise_become_partial(start, 0.0, a)
                w = max(orig.stroke_width, self.draw_stroke_width)
                cur_w = w + (orig.stroke_width - w) * a
                live.set_fill(opacity=0.0)
                live.set_stroke(
                    color=final_stroke,
                    width=max(orig.stroke_width, cur_w),
                    opacity=orig.stroke_opacity,
                )
            else:
                # Filled thin LilyPond geometry (barline, ledger, stem, beam, brace)
                cut = 0.48
                if a < cut:
                    u = a / cut
                    live.pointwise_become_partial(start, 0.0, u)
                    live.set_fill(color=final_fill, opacity=0.0)
                    live.set_stroke(
                        color=final_fill,
                        width=self.draw_stroke_width,
                        opacity=1.0,
                    )
                else:
                    v = min(1.0, (a - cut) / (1.0 - cut))
                    live.pointwise_become_partial(start, 0.0, 1.0)
                    live.set_fill(color=final_fill, opacity=orig.fill_opacity * v)
                    cur_w = self.draw_stroke_width + (orig.stroke_width - self.draw_stroke_width) * v
                    cur_op = 1.0 + (orig.stroke_opacity - 1.0) * v
                    live.set_stroke(
                        color=final_stroke if orig.stroke_width > 0 else final_fill,
                        width=max(0.0, cur_w),
                        opacity=max(0.0, cur_op),
                    )

    def finish(self) -> None:
        for live, start, orig, final_fill, final_stroke, _ in self._leaf_records:
            live.points = start.points.copy()
            live.set_fill(color=final_fill, opacity=orig.fill_opacity)
            live.set_stroke(
                color=final_stroke,
                width=orig.stroke_width,
                opacity=orig.stroke_opacity,
            )
        super().finish()


def calligraphic_draw(
    mobject: VMobject,
    *,
    role: str | None = None,
    target_color=None,
    draw_stroke_width: float = 1.55,
    outline_fraction: float = 0.52,
    lag_ratio: float = 0.12,
    style_cache: Mapping[int, LeafStyle] | None = None,
    run_time: float = 0.28,
) -> Animation:
    """Create the appropriate Manim writing animation for a LilyPond score element.

    Automatically compresses ``outline_fraction`` and ``lag_ratio`` on rapid
    Presto budgets (``run_time <= 0.11 s``) so 1-3 frame strokes flash cleanly
    and restore exact original ``fill_opacity`` / ``stroke_width`` on finish.
    """
    eff_rt = max(1e-3, float(run_time))
    eff_outline = float(outline_fraction)
    eff_lag = float(lag_ratio)
    if eff_rt <= 0.05:
        eff_outline = min(eff_outline, 0.30)
        eff_lag = 0.0
    elif eff_rt <= 0.11:
        eff_outline = min(eff_outline, 0.40)
        eff_lag = min(eff_lag, 0.04)

    style = draw_style_for_role(role) if role is not None else "calligraphic"
    if style == "stroke":
        return DirectionalStrokeDraw(
            mobject,
            target_color=target_color,
            draw_stroke_width=draw_stroke_width,
            lag_ratio=eff_lag,
            orient_ltr=(role in {"staff", "ledger", "beam", "hairpin", "tie", "slur"}),
            style_cache=style_cache,
            run_time=eff_rt,
        )
    return CalligraphicDraw(
        mobject,
        target_color=target_color,
        draw_stroke_width=draw_stroke_width,
        outline_fraction=eff_outline,
        lag_ratio=eff_lag,
        style_cache=style_cache,
        run_time=eff_rt,
    )


# ---------------------------------------------------------------------------
# Bridging DrawingScore <-> ScoreWritingPlan
# ---------------------------------------------------------------------------


def build_plan_for_score(
    score: DrawingScore,
    events: Iterable[NoteEvent] = (),
    *,
    rests: Iterable[RestEvent] = (),
    order: str = "chronological",
    beam_trigger: str = "first",
    barlines_in_frame: bool = True,
    measure_range: tuple[int, int] | None = None,
) -> tuple[ScoreWritingPlan, dict[str, VMobject]]:
    """Build a ``ScoreWritingPlan`` for a live ``DrawingScore`` and resolve each key to its VMobject."""
    empty_svg_ids: list[str] = []
    mob_by_svg_id: dict[str, VMobject] = {}

    for ref in score.score_layers:
        mob = score._try_resolve_graphic(ref)
        if mob is None:
            empty_svg_ids.append(ref.svg_id)
        else:
            mob_by_svg_id[ref.svg_id] = mob

    assoc, ledger_mobs = score.ledger_association()
    index = ScoreLayerIndex(layers=score.score_layers, note_refs=score.note_refs)
    plan = build_score_writing_plan(
        index,
        events,
        rests=rests,
        ledger_association=assoc,
        order=order,
        beam_trigger=beam_trigger,
        barlines_in_frame=barlines_in_frame,
        measure_range=measure_range,
        empty_svg_ids=empty_svg_ids,
    )

    mob_by_key: dict[str, VMobject] = {}
    for layer in (*plan.frame_layers, *plan.musical_layers):
        if layer.kind == "notehead" and layer.musical_id is not None:
            mob_by_key[layer.key] = score.note(layer.musical_id)
        elif layer.kind == "ledger_segment" and layer.ledger_index is not None:
            mob = ledger_mobs.get((layer.svg_id, layer.ledger_index))
            if mob is not None:
                mob_by_key[layer.key] = mob
        else:
            mob = mob_by_svg_id.get(layer.svg_id)
            if mob is not None:
                mob_by_key[layer.key] = mob

    return plan, mob_by_key


# ---------------------------------------------------------------------------
# Public high-level primitives: write_score_frame & write_score
# ---------------------------------------------------------------------------


def write_score_frame(
    score: DrawingScore,
    *,
    barlines_in_frame: bool = True,
    run_time: float = 1.8,
    system_lag: float = 0.25,
    draw_stroke_width: float = 1.5,
) -> Animation:
    """Animate construction of the empty score frame (staves, braces, clefs, keys, meters, barlines).

    Hides all musical content (notes, stems, beams, ledgers, dynamics, rests, etc.)
    while preserving their exact resting styles on ``score`` so subsequent
    ``ScorePlayer(..., mode='draw')`` or ``write_score(...)`` draws them cleanly.
    """
    style_cache = ensure_score_styles(score)
    plan, mob_by_key = build_plan_for_score(
        score,
        events=(),
        barlines_in_frame=barlines_in_frame,
    )

    # Identify every frame leaf so all non-frame leaves (notes, rests, dynamics, etc.) stay hidden.
    frame_mobs: list[VMobject] = []
    frame_leaf_ids: set[int] = set()
    for layer in plan.frame_layers:
        mob = mob_by_key.get(layer.key)
        if mob is not None:
            frame_mobs.append(mob)
            for leaf in mob.family_members_with_points():
                frame_leaf_ids.add(id(leaf))

    # Hide every non-frame leaf cleanly (keeping resting style in style_cache).
    for leaf in score.family_members_with_points():
        if id(leaf) not in frame_leaf_ids:
            leaf.set_fill(opacity=0.0)
            leaf.set_stroke(opacity=0.0)

    # Hide frame mobjects before animating them in.
    hide_mobjects(frame_mobs, style_cache)

    by_sys = plan.frame_by_system()
    sys_groups: list[Animation] = []
    for sys_idx in sorted(by_sys):
        sys_layers = by_sys[sys_idx]
        # Group by logical calligraphy stage inside each system:
        # 0: staff lines -> 1-2: braces/brackets/system-bar -> 3: clefs -> 4: keys ->
        # 5: meters -> 6-7: tempo & bar numbers -> 8: barlines/span-bars.
        buckets: dict[int, list[PlannedLayer]] = {}
        for layer in sys_layers:
            prio = FRAME_ROLE_ORDER.get(layer.role, 8)
            stage = 1 if prio in (1, 2) else (6 if prio in (6, 7) else prio)
            buckets.setdefault(stage, []).append(layer)

        stage_anims: list[Animation] = []
        for stage_key in sorted(buckets):
            layer_anims = [
                calligraphic_draw(
                    mob_by_key[layer.key],
                    role=layer.role,
                    draw_stroke_width=draw_stroke_width,
                    style_cache=style_cache,
                    run_time=0.45 if stage_key == 0 else 0.30,
                )
                for layer in buckets[stage_key]
                if layer.key in mob_by_key
            ]
            if layer_anims:
                stage_anims.append(
                    AnimationGroup(*layer_anims, lag_ratio=0.14)
                )
        if stage_anims:
            sys_groups.append(LaggedStart(*stage_anims, lag_ratio=0.32))

    if not sys_groups:
        return AnimationGroup(run_time=run_time)
    return LaggedStart(*sys_groups, lag_ratio=system_lag, run_time=run_time)


WriteScoreFrame = write_score_frame


def write_score(
    score: DrawingScore,
    events: Iterable[NoteEvent],
    *,
    rests: Iterable[RestEvent] = (),
    order: str = "chronological",
    include_frame: bool = True,
    beam_trigger: str = "first",
    barlines_in_frame: bool = True,
    frame_run_time: float = 1.4,
    step_run_time: float = 0.24,
    lag_ratio: float = 0.38,
    total_run_time: float | None = None,
    draw_stroke_width: float = 1.5,
) -> Animation:
    """Didactic Manim ``Write(MathTex)`` equivalent for musical scores (without audio).

    Supports ``order='chronological'``, ``order='by_voice'`` (e.g. draw RH first,
    then LH counterpoint), and ``order='by_measure'``.
    """
    style_cache = ensure_score_styles(score)
    plan, mob_by_key = build_plan_for_score(
        score,
        events,
        rests=rests,
        order=order,
        beam_trigger=beam_trigger,
        barlines_in_frame=barlines_in_frame,
    )

    # Hide all musical layers before writing.
    musical_mobs = [
        mob_by_key[layer.key]
        for layer in plan.musical_layers
        if layer.key in mob_by_key
    ]
    hide_mobjects(musical_mobs, style_cache)

    step_anims: list[Animation] = []
    for step in plan.steps:
        layer_anims = [
            calligraphic_draw(
                mob_by_key[layer.key],
                role=layer.role,
                draw_stroke_width=draw_stroke_width,
                style_cache=style_cache,
                run_time=step_run_time,
            )
            for layer in step.layers
            if layer.key in mob_by_key
        ]
        if layer_anims:
            step_anims.append(
                LaggedStart(*layer_anims, lag_ratio=0.10, run_time=step_run_time)
            )

    content_anim = (
        LaggedStart(*step_anims, lag_ratio=lag_ratio)
        if step_anims
        else AnimationGroup(run_time=0.01)
    )

    if include_frame:
        frame_anim = write_score_frame(
            score,
            barlines_in_frame=barlines_in_frame,
            run_time=frame_run_time,
            draw_stroke_width=draw_stroke_width,
        )
        combined: Animation = Succession(frame_anim, content_anim)
    else:
        combined = content_anim

    if total_run_time is not None:
        combined.run_time = float(total_run_time)
    return combined
