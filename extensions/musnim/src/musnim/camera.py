"""Reusable analytical camera controller for Manim MovingCameraScene score animations.

Provides smooth editorial framing over a ``DrawingScore``:
- ``focus_selection(score, selection, ...)``
- ``focus_system(score, system_number, ...)``
- ``focus_measure_range(score, events, start_measure, end_measure, ...)``
- ``reset(...)``
- ``follow_systems_hook(...)`` for drift-free opt-in system following in ``ScorePlayer``.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

from manim import Animation
import numpy as np

from .engraving import LilyPondError
from .score_drawing_mobject import DrawingScore
from .score_layers import select_score_layers
from .selection import ScoreSelection
from .semantic_notes import NoteEvent
from .timeline import TimelineStep


def _combined_bounds(mobjects: Iterable[object]) -> tuple[float, float, float, float]:
    xs_min: list[float] = []
    xs_max: list[float] = []
    ys_min: list[float] = []
    ys_max: list[float] = []
    for mob in mobjects:
        if mob is None:
            continue
        if hasattr(mob, "get_all_points") and len(mob.get_all_points()) == 0:
            continue
        xs_min.append(float(mob.get_left()[0]))
        xs_max.append(float(mob.get_right()[0]))
        ys_min.append(float(mob.get_bottom()[1]))
        ys_max.append(float(mob.get_top()[1]))
    if not xs_min:
        raise LilyPondError("ScoreCamera: ningún Mobject con geometría válida para encuadrar")
    return min(xs_min), max(xs_max), min(ys_min), max(ys_max)


class ScoreCamera:
    """Analytical camera controller wrapping ``MovingCameraScene.camera.frame``."""

    def __init__(
        self,
        scene,
        *,
        min_width: float = 3.2,
        max_width: float | None = None,
        default_padding: float = 0.45,
        keep_in_bounds: bool = True,
    ) -> None:
        cam = getattr(scene, "camera", None)
        frame = getattr(cam, "frame", None)
        if frame is None:
            raise LilyPondError(
                "ScoreCamera requiere una escena MovingCameraScene (scene.camera.frame no disponible)"
            )
        self.scene = scene
        self.frame = frame
        self._home_width = float(frame.width)
        self._home_height = float(frame.height)
        self._home_center = np.array(frame.get_center(), dtype=float).copy()
        self.aspect_ratio = self._home_width / max(self._home_height, 1e-6)
        self.min_width = float(min_width)
        self.max_width = float(max_width) if max_width is not None else self._home_width
        self.default_padding = float(default_padding)
        self.keep_in_bounds = bool(keep_in_bounds)

    @property
    def home_width(self) -> float:
        return self._home_width

    @property
    def home_height(self) -> float:
        return self._home_height

    @property
    def home_center(self) -> np.ndarray:
        return self._home_center.copy()

    def compute_target(
        self,
        mobjects: Iterable[object],
        *,
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
    ) -> tuple[np.ndarray, float]:
        """Compute ``(center, width)`` preserving 16:9 aspect ratio and zoom clamps."""
        pad = self.default_padding if padding is None else float(padding)
        x0, x1, y0, y1 = _combined_bounds(mobjects)
        x0 -= pad
        x1 += pad
        y0 -= pad + float(extra_bottom)
        y1 += pad + float(extra_top)

        raw_w = max(x1 - x0, 1e-3)
        raw_h = max(y1 - y0, 1e-3)
        target_w = max(raw_w, raw_h * self.aspect_ratio)
        target_w = min(max(target_w, self.min_width), self.max_width)
        target_h = target_w / self.aspect_ratio

        cx = 0.5 * (x0 + x1)
        cy = 0.5 * (y0 + y1) + float(y_bias)

        clamp_bounds = self.keep_in_bounds if keep_in_bounds is None else bool(keep_in_bounds)
        if clamp_bounds and target_w <= self._home_width + 1e-6:
            max_dx = max(0.0, 0.5 * (self._home_width - target_w))
            max_dy = max(0.0, 0.5 * (self._home_height - target_h))
            hx, hy = float(self._home_center[0]), float(self._home_center[1])
            cx = min(max(cx, hx - max_dx), hx + max_dx)
            cy = min(max(cy, hy - max_dy), hy + max_dy)

        return np.array([cx, cy, float(self._home_center[2])]), float(target_w)

    def _frame_animation(self, center: np.ndarray, width: float, *, run_time: float) -> Animation:
        return (
            self.frame.animate(run_time=float(run_time))
            .set(width=width)
            .move_to(center)
            .build()
        )

    def focus_mobjects_animation(
        self,
        mobjects: Iterable[object],
        *,
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> Animation:
        center, width = self.compute_target(
            mobjects,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
        )
        return self._frame_animation(center, width, run_time=run_time)

    def focus_mobjects(
        self,
        mobjects: Iterable[object],
        *,
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> tuple[np.ndarray, float]:
        center, width = self.compute_target(
            mobjects,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
        )
        self.scene.play(self._frame_animation(center, width, run_time=run_time), run_time=run_time)
        return center, width

    def _selection_mobjects(
        self,
        score: DrawingScore,
        selection: ScoreSelection,
        *,
        include_bundle: bool = True,
        include_mobjects: Iterable[object] = (),
    ) -> list[object]:
        if not selection:
            raise LilyPondError("ScoreCamera.focus_selection recibió una selección vacía")
        if include_bundle:
            bundle = score.bundle(
                selection,
                include_shared_beams=True,
                include_dynamics=True,
                include_hairpins=True,
                include_text_scripts=True,
            )
            mobs = list(bundle.mobjects)
        else:
            mobs = [score.note(nid) for nid in selection.ids]
        mobs.extend(include_mobjects)
        return mobs

    def focus_selection_animation(
        self,
        score: DrawingScore,
        selection: ScoreSelection,
        *,
        include_bundle: bool = True,
        include_mobjects: Iterable[object] = (),
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> Animation:
        mobs = self._selection_mobjects(
            score, selection, include_bundle=include_bundle, include_mobjects=include_mobjects
        )
        return self.focus_mobjects_animation(
            mobs,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
            run_time=run_time,
        )

    def focus_selection(
        self,
        score: DrawingScore,
        selection: ScoreSelection,
        *,
        include_bundle: bool = True,
        include_mobjects: Iterable[object] = (),
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> tuple[np.ndarray, float]:
        mobs = self._selection_mobjects(
            score, selection, include_bundle=include_bundle, include_mobjects=include_mobjects
        )
        return self.focus_mobjects(
            mobs,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
            run_time=run_time,
        )

    def _system_mobjects(
        self,
        score: DrawingScore,
        system_number: int,
        *,
        include_mobjects: Iterable[object] = (),
    ) -> list[object]:
        mobs: list[object] = []
        for ref in select_score_layers(score.score_layers, system=system_number):
            mob = score._try_resolve_graphic(ref)
            if mob is not None:
                mobs.append(mob)
        for musical_id, note_ref in score.note_refs.items():
            if note_ref.system == system_number:
                mobs.append(score.note(musical_id))
        mobs.extend(include_mobjects)
        if not mobs:
            raise LilyPondError(f"ScoreCamera: sistema {system_number} sin elementos visibles")
        return mobs

    def focus_system_animation(
        self,
        score: DrawingScore,
        system_number: int,
        *,
        include_mobjects: Iterable[object] = (),
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> Animation:
        mobs = self._system_mobjects(score, system_number, include_mobjects=include_mobjects)
        return self.focus_mobjects_animation(
            mobs,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
            run_time=run_time,
        )

    def focus_system(
        self,
        score: DrawingScore,
        system_number: int,
        *,
        include_mobjects: Iterable[object] = (),
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> tuple[np.ndarray, float]:
        mobs = self._system_mobjects(score, system_number, include_mobjects=include_mobjects)
        return self.focus_mobjects(
            mobs,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
            run_time=run_time,
        )

    def focus_measure_range_animation(
        self,
        score: DrawingScore,
        events: Iterable[NoteEvent],
        start_measure: int,
        end_measure: int | None = None,
        *,
        include_mobjects: Iterable[object] = (),
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> Animation:
        selection = score.select(events).by_measures(start_measure, end_measure)
        return self.focus_selection_animation(
            score,
            selection,
            include_bundle=True,
            include_mobjects=include_mobjects,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
            run_time=run_time,
        )

    def focus_measure_range(
        self,
        score: DrawingScore,
        events: Iterable[NoteEvent],
        start_measure: int,
        end_measure: int | None = None,
        *,
        include_mobjects: Iterable[object] = (),
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        y_bias: float = 0.0,
        keep_in_bounds: bool | None = None,
        run_time: float = 0.9,
    ) -> tuple[np.ndarray, float]:
        selection = score.select(events).by_measures(start_measure, end_measure)
        return self.focus_selection(
            score,
            selection,
            include_bundle=True,
            include_mobjects=include_mobjects,
            padding=padding,
            extra_top=extra_top,
            extra_bottom=extra_bottom,
            y_bias=y_bias,
            keep_in_bounds=keep_in_bounds,
            run_time=run_time,
        )

    def reset_animation(self, *, run_time: float = 0.9) -> Animation:
        """Return an animation restoring the initial saved full-frame view."""
        return self._frame_animation(self._home_center, self._home_width, run_time=run_time)

    def reset(self, *, run_time: float = 0.9) -> tuple[np.ndarray, float]:
        """Smoothly restore the camera to its initial full-frame view."""
        self.scene.play(self.reset_animation(run_time=run_time), run_time=run_time)
        return self.home_center, self._home_width

    def follow_systems_hook(
        self,
        score: DrawingScore,
        *,
        padding: float | None = None,
        extra_top: float = 0.0,
        extra_bottom: float = 0.0,
        extra_by_system: Mapping[int, Iterable[object]] | None = None,
        initial_system: int | None = None,
    ) -> Callable[[TimelineStep, list], None]:
        """Build an ``on_step`` hook that pans cleanly to each new system during playback."""
        state = {"system": initial_system}

        def _on_step(step: TimelineStep, anims: list) -> None:
            if not step.attacks:
                return
            sys_idx = next(
                (
                    score.note_refs[n.event.id].system
                    for n in step.attacks
                    if n.event.id in score.note_refs
                    and score.note_refs[n.event.id].system is not None
                ),
                None,
            )
            if sys_idx is None or sys_idx == state["system"]:
                return
            state["system"] = sys_idx
            extras = tuple(extra_by_system.get(sys_idx, ())) if extra_by_system else ()
            anims.append(
                self.focus_system_animation(
                    score,
                    sys_idx,
                    include_mobjects=extras,
                    padding=padding,
                    extra_top=extra_top,
                    extra_bottom=extra_bottom,
                )
            )

        return _on_step
