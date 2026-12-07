"""Modular, publication-grade Manim parallel views synchronized with ScorePlayer.

Provides three reusable Mobjects driven by pure-Python geometry in ``pitch_space.py``:
- ``PianoKeyboardView``: configurable-range keyboard with voice/staff coloring.
- ``PitchClassCircleView``: 12-node chromatic or fifths circle with live chord polygon.
- ``TonnetzView``: compact triangular Tonnetz highlighting active major/minor triads.

Each view implements ``update_from_state(state: ActivePitchState)`` and ``clear()``,
allowing zero-drift frame-locked synchronization via ``ScorePlayer.play(..., views=[...])``.
"""
from __future__ import annotations

from collections.abc import Mapping

from manim import (
    Circle,
    Line,
    ManimColor,
    ORIGIN,
    Polygon,
    Rectangle,
    RoundedRectangle,
    Text,
    VGroup,
    VMobject,
    interpolate_color,
)
import numpy as np

from .pitch_space import (
    ActivePitchState,
    KeyboardLayout,
    PitchClassCircleLayout,
    TonnetzLayout,
    TonnetzTriangleSpec,
    build_keyboard_layout,
    build_pitch_class_circle,
    build_tonnetz_layout,
)


def _resolve_color(
    voices: tuple[str, ...],
    staves: tuple[str, ...],
    voice_colors: Mapping[str, object],
    staff_colors: Mapping[str, object],
    default_color,
):
    for v in voices:
        if v in voice_colors:
            return voice_colors[v]
    for s in staves:
        if s in staff_colors:
            return staff_colors[s]
    return default_color


class PianoKeyboardView(VGroup):
    """Modular piano keyboard Mobject with voice/staff highlighting and octave markers."""

    def __init__(
        self,
        *,
        low: str | int = "C2",
        high: str | int = "C6",
        width: float = 6.2,
        height: float = 1.65,
        voice_colors: Mapping[str, object] | None = None,
        staff_colors: Mapping[str, object] | None = None,
        active_color="#E6B450",
        white_key_fill="#F3EFE6",
        white_key_stroke="#263042",
        black_key_fill="#171E2B",
        black_key_stroke="#0C111A",
        bezel_fill="#111827",
        bezel_stroke="#2C3A52",
        felt_color="#7A2434",
        show_octave_labels: bool = True,
        octave_label_color="#5A677D",
        active_label_color="#121824",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.layout: KeyboardLayout = build_keyboard_layout(low, high)
        self.voice_colors = dict(voice_colors or {})
        self.staff_colors = dict(staff_colors or {})
        self.active_color = active_color
        self.white_key_fill = white_key_fill
        self.white_key_stroke = white_key_stroke
        self.black_key_fill = black_key_fill
        self.black_key_stroke = black_key_stroke
        self.octave_label_color = octave_label_color
        self.active_label_color = active_label_color

        scale_x = width / self.layout.total_width
        scale_y = height / self.layout.total_height
        half_w = width / 2.0
        half_h = height / 2.0

        # Editorial outer bezel + subtle piano crimson felt strip along upper key edge
        pad_x = 0.08
        pad_top = 0.11
        pad_bot = 0.07
        bezel = RoundedRectangle(
            corner_radius=0.08,
            width=width + 2 * pad_x,
            height=height + pad_top + pad_bot,
            fill_color=bezel_fill,
            fill_opacity=0.95,
            stroke_color=bezel_stroke,
            stroke_width=1.4,
        )
        bezel.move_to([0.0, (pad_top - pad_bot) / 2.0, 0.0])
        felt = Rectangle(
            width=width,
            height=0.045,
            fill_color=felt_color,
            fill_opacity=0.92,
            stroke_width=0.0,
        )
        felt.move_to([0.0, half_h + 0.022, 0.0])
        self.add(bezel, felt)

        self._key_mobs: dict[int, Rectangle] = {}
        self._key_is_black: dict[int, bool] = {}
        self._octave_labels: dict[int, Text] = {}

        white_gap = min(0.022, scale_x * 0.07)
        key_stroke_w = max(0.7, min(1.3, scale_x * 4.5))

        # 1. White keys (bottom layer)
        for spec in self.layout.white_keys:
            cx = spec.x * scale_x - half_w
            cy = spec.y * scale_y - half_h
            rect = Rectangle(
                width=max(0.02, spec.width * scale_x - white_gap),
                height=spec.height * scale_y,
                fill_color=white_key_fill,
                fill_opacity=1.0,
                stroke_color=white_key_stroke,
                stroke_width=key_stroke_w,
            )
            rect.move_to([cx, cy, 0.0])
            self._key_mobs[spec.midi] = rect
            self._key_is_black[spec.midi] = False
            self.add(rect)

            if show_octave_labels and spec.pitch_class == 0:
                lbl_size = max(8, min(13, int(scale_x * 42)))
                lbl = Text(
                    f"C{spec.octave}",
                    font_size=lbl_size,
                    color=octave_label_color,
                )
                max_lbl_w = rect.width * 0.78
                if lbl.width > max_lbl_w and lbl.width > 0:
                    lbl.scale_to_fit_width(max_lbl_w)
                lbl.move_to([cx, -half_h + min(0.16, height * 0.12), 0.0])
                self._octave_labels[spec.midi] = lbl
                self.add(lbl)

        # 2. Black keys (top layer)
        for spec in self.layout.black_keys:
            cx = spec.x * scale_x - half_w
            cy = spec.y * scale_y - half_h
            rect = Rectangle(
                width=max(0.015, spec.width * scale_x),
                height=spec.height * scale_y,
                fill_color=black_key_fill,
                fill_opacity=1.0,
                stroke_color=black_key_stroke,
                stroke_width=max(0.7, key_stroke_w * 0.85),
            )
            rect.move_to([cx, cy, 0.0])
            self._key_mobs[spec.midi] = rect
            self._key_is_black[spec.midi] = True
            self.add(rect)

        self.current_state: ActivePitchState = ActivePitchState.empty()
        self.active_midis: frozenset[int] = frozenset()
        self.retriggered_midis: frozenset[int] = frozenset()

    def key_mobject(self, pitch_or_midi: str | int) -> Rectangle:
        """Return the Rectangle Mobject for a pitch name or MIDI note inside the range."""
        spec = self.layout.key(pitch_or_midi)
        return self._key_mobs[spec.midi]

    def update_from_state(self, state: ActivePitchState) -> PianoKeyboardView:
        """Instantly highlight active keys with visible re-articulation pulse on repeated notes."""
        self.current_state = state
        active_in_range: set[int] = set()
        retrig_in_range: set[int] = set()
        bright_flash = ManimColor("#FFFDF0")
        deep_accent = ManimColor("#7C320B")

        for midi, rect in self._key_mobs.items():
            is_black = self._key_is_black[midi]
            if midi in state.active_midis:
                active_in_range.add(midi)
                base_color = ManimColor(
                    _resolve_color(
                        state.midi_to_voices.get(midi, ()),
                        state.midi_to_staves.get(midi, ()),
                        self.voice_colors,
                        self.staff_colors,
                        self.active_color,
                    )
                )
                is_attack = midi in state.attack_midis
                is_retrig = midi in state.retriggered_midis
                count = state.retrigger_counts.get(midi, 1)

                if is_retrig:
                    retrig_in_range.add(midi)
                    # Alternate luminous strike vs. deep saturated strike on every consecutive repetition.
                    if count % 2 == 0:
                        color = interpolate_color(base_color, deep_accent, 0.42)
                        stroke_c = "#F5B041"
                        stroke_w = 1.3
                    else:
                        color = interpolate_color(base_color, bright_flash, 0.58)
                        stroke_c = "#FFFFFF"
                        stroke_w = 2.6
                    opacity = 1.0
                elif is_attack:
                    color = interpolate_color(base_color, bright_flash, 0.25)
                    stroke_c = "#FFF8E0" if is_black else "#FFFFFF"
                    stroke_w = 1.6
                    opacity = 0.98
                else:
                    # Sustained / tied note: calmer matte glow distinct from fresh strikes.
                    color = base_color
                    stroke_c = "#FFF6E0" if is_black else self.white_key_stroke
                    stroke_w = 1.1
                    opacity = 0.84

                rect.set_fill(color=color, opacity=opacity)
                rect.set_stroke(color=stroke_c, width=stroke_w, opacity=0.98)
                if midi in self._octave_labels:
                    self._octave_labels[midi].set_color(self.active_label_color)
            else:
                if is_black:
                    rect.set_fill(color=self.black_key_fill, opacity=1.0)
                    rect.set_stroke(color=self.black_key_stroke, width=0.9, opacity=1.0)
                else:
                    rect.set_fill(color=self.white_key_fill, opacity=1.0)
                    rect.set_stroke(color=self.white_key_stroke, width=1.0, opacity=1.0)
                if midi in self._octave_labels:
                    self._octave_labels[midi].set_color(self.octave_label_color)

        self.active_midis = frozenset(active_in_range)
        self.retriggered_midis = frozenset(retrig_in_range)
        return self

    def clear(self) -> PianoKeyboardView:
        """Reset all keys to their resting appearance."""
        return self.update_from_state(ActivePitchState.empty())


class PitchClassCircleView(VGroup):
    """12-node pitch-class circle (chromatic or fifths) with live active-set polygon."""

    def __init__(
        self,
        *,
        mode: str = "chromatic",
        tonic: str | int = "C",
        radius: float = 1.25,
        language: str = "es",
        prefer_flats: bool | None = None,
        voice_colors: Mapping[str, object] | None = None,
        staff_colors: Mapping[str, object] | None = None,
        active_color="#E6B450",
        polygon_color="#E6B450",
        polygon_fill_opacity: float = 0.22,
        ring_color="#30405B",
        node_fill="#162134",
        node_stroke="#4D6182",
        label_color="#DCE3EF",
        active_label_color="#111827",
        tonic_ring_color="#E6B450",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.layout: PitchClassCircleLayout = build_pitch_class_circle(
            mode=mode, radius=radius, tonic=tonic, prefer_flats=prefer_flats
        )
        self.language = language.lower()
        self.voice_colors = dict(voice_colors or {})
        self.staff_colors = dict(staff_colors or {})
        self.active_color = active_color
        self.polygon_color = polygon_color
        self.polygon_fill_opacity = float(polygon_fill_opacity)
        self.node_fill = node_fill
        self.node_stroke = node_stroke
        self.label_color = label_color
        self.active_label_color = active_label_color

        # Reference circle
        self._ring = Circle(
            radius=radius,
            color=ring_color,
            stroke_width=1.6,
            stroke_opacity=0.75,
        )
        self.add(self._ring)

        # Live chord/interval polygon (updated in-place from live node centers)
        self._polygon = VMobject()
        self._polygon.set_points_as_corners([ORIGIN, ORIGIN])
        self._polygon.set_stroke(color=polygon_color, width=2.4, opacity=0.0)
        self._polygon.set_fill(color=polygon_color, opacity=0.0)
        self.add(self._polygon)

        # 12 pitch-class nodes
        node_r = max(0.16, radius * 0.175)
        lbl_font = max(11, int(radius * 13.5))
        self._node_circles: dict[int, Circle] = {}
        self._node_labels: dict[int, Text] = {}

        for spec in self.layout.nodes:
            pos = np.array([spec.x, spec.y, 0.0])
            if spec.pitch_class == self.layout.tonic_pc:
                halo = Circle(
                    radius=node_r * 1.26,
                    color=tonic_ring_color,
                    stroke_width=1.5,
                    stroke_opacity=0.65,
                ).move_to(pos)
                self.add(halo)

            dot = Circle(
                radius=node_r,
                fill_color=node_fill,
                fill_opacity=0.96,
                stroke_color=node_stroke,
                stroke_width=1.4,
            ).move_to(pos)

            text = spec.label_es if self.language == "es" else spec.label_en
            lbl = Text(text, font_size=lbl_font, color=label_color)
            max_w = node_r * 1.55
            if lbl.width > max_w and lbl.width > 0:
                lbl.scale_to_fit_width(max_w)
            lbl.move_to(pos)

            self._node_circles[spec.pitch_class] = dot
            self._node_labels[spec.pitch_class] = lbl
            self.add(dot, lbl)

        self.current_state: ActivePitchState = ActivePitchState.empty()
        self.active_pitch_classes: frozenset[int] = frozenset()

    def update_from_state(self, state: ActivePitchState) -> PitchClassCircleView:
        """Update active nodes and trace the live pitch-class interval or chord polygon."""
        self.current_state = state
        active_pcs = state.active_pitch_classes
        self.active_pitch_classes = active_pcs

        for pc, dot in self._node_circles.items():
            lbl = self._node_labels[pc]
            if pc in active_pcs:
                color = _resolve_color(
                    state.pc_to_voices.get(pc, ()),
                    state.pc_to_staves.get(pc, ()),
                    self.voice_colors,
                    self.staff_colors,
                    self.active_color,
                )
                dot.set_fill(color=color, opacity=0.96)
                dot.set_stroke(color="#FFF7E2", width=2.0, opacity=1.0)
                lbl.set_color(self.active_label_color)
            else:
                dot.set_fill(color=self.node_fill, opacity=0.96)
                dot.set_stroke(color=self.node_stroke, width=1.4, opacity=1.0)
                lbl.set_color(self.label_color)

        ordered = self.layout.ordered_pitch_classes(active_pcs)
        if len(ordered) < 2:
            self._polygon.set_stroke(opacity=0.0)
            self._polygon.set_fill(opacity=0.0)
        elif len(ordered) == 2:
            pts = [self._node_circles[pc].get_center() for pc in ordered]
            self._polygon.set_points_as_corners(pts)
            self._polygon.set_stroke(color=self.polygon_color, width=2.6, opacity=0.92)
            self._polygon.set_fill(color=self.polygon_color, opacity=0.0)
        else:
            pts = [self._node_circles[pc].get_center() for pc in ordered]
            pts.append(pts[0])
            self._polygon.set_points_as_corners(pts)
            self._polygon.set_stroke(color=self.polygon_color, width=2.4, opacity=0.92)
            self._polygon.set_fill(
                color=self.polygon_color, opacity=self.polygon_fill_opacity
            )

        return self

    def clear(self) -> PitchClassCircleView:
        """Reset all nodes and hide the active polygon."""
        return self.update_from_state(ActivePitchState.empty())


class TonnetzView(VGroup):
    """Compact triangular Tonnetz grid highlighting active major and minor triads."""

    def __init__(
        self,
        *,
        tonic: str | int = "C",
        q_range: tuple[int, int] = (-1, 3),
        r_range: tuple[int, int] = (-1, 1),
        spacing: float = 0.94,
        language: str = "es",
        prefer_flats: bool | None = None,
        major_color="#E6B450",
        minor_color="#C94A5A",
        triangle_fill_opacity: float = 0.44,
        voice_colors: Mapping[str, object] | None = None,
        staff_colors: Mapping[str, object] | None = None,
        active_node_color="#F5E1A4",
        edge_color="#31415C",
        active_edge_color="#A9BCD9",
        node_fill="#152033",
        node_stroke="#4D6182",
        label_color="#DCE3EF",
        active_label_color="#111827",
        tonic_ring_color="#E6B450",
        show_triad_labels: bool = True,
        show_legend: bool = True,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.layout: TonnetzLayout = build_tonnetz_layout(
            tonic=tonic,
            q_range=q_range,
            r_range=r_range,
            spacing=spacing,
            prefer_flats=prefer_flats,
        )
        self.language = language.lower()
        self.major_color = major_color
        self.minor_color = minor_color
        self.triangle_fill_opacity = float(triangle_fill_opacity)
        self.voice_colors = dict(voice_colors or {})
        self.staff_colors = dict(staff_colors or {})
        self.active_node_color = active_node_color
        self.edge_color = edge_color
        self.active_edge_color = active_edge_color
        self.node_fill = node_fill
        self.node_stroke = node_stroke
        self.label_color = label_color
        self.active_label_color = active_label_color
        self.show_triad_labels = show_triad_labels

        # 1. Pre-built triad triangles (back layer)
        self._tri_mobs: list[tuple[TonnetzTriangleSpec, Polygon, Text | None]] = []
        tri_label_font = max(10, int(spacing * 13))
        for tri in self.layout.triangles:
            verts = [
                np.array([self.layout.by_coord[c].x, self.layout.by_coord[c].y, 0.0])
                for c in tri.nodes
            ]
            color = major_color if tri.quality == "major" else minor_color
            poly = Polygon(
                *verts,
                fill_color=color,
                fill_opacity=0.0,
                stroke_color=color,
                stroke_width=2.0,
                stroke_opacity=0.0,
            )
            self.add(poly)

            lbl: Text | None = None
            if show_triad_labels:
                txt = tri.label_es if self.language == "es" else tri.label_en
                lbl = Text(txt, font_size=tri_label_font, color="#FFF7E8")
                max_w = spacing * 0.42
                if lbl.width > max_w and lbl.width > 0:
                    lbl.scale_to_fit_width(max_w)
                lbl.move_to([tri.centroid[0], tri.centroid[1], 0.0])
                lbl.set_opacity(0.0)
            self._tri_mobs.append((tri, poly, lbl))

        # 2. Lattice edges
        self._edge_mobs: list[tuple[int, int, Line]] = []
        for a_coord, b_coord in self.layout.edges:
            na = self.layout.by_coord[a_coord]
            nb = self.layout.by_coord[b_coord]
            line = Line(
                [na.x, na.y, 0.0],
                [nb.x, nb.y, 0.0],
                color=edge_color,
                stroke_width=1.4,
                stroke_opacity=0.65,
            )
            self._edge_mobs.append((na.pitch_class, nb.pitch_class, line))
            self.add(line)

        # Add triad labels above edges so they remain crisp
        for _, _, lbl in self._tri_mobs:
            if lbl is not None:
                self.add(lbl)

        # 3. Lattice nodes (top layer)
        node_r = max(0.16, spacing * 0.215)
        node_font = max(11, int(spacing * 14.5))
        self._node_mobs: list[tuple[int, Circle, Text]] = []

        for spec in self.layout.nodes:
            pos = np.array([spec.x, spec.y, 0.0])
            if spec.q == 0 and spec.r == 0:
                halo = Circle(
                    radius=node_r * 1.25,
                    color=tonic_ring_color,
                    stroke_width=1.5,
                    stroke_opacity=0.70,
                ).move_to(pos)
                self.add(halo)

            dot = Circle(
                radius=node_r,
                fill_color=node_fill,
                fill_opacity=0.96,
                stroke_color=node_stroke,
                stroke_width=1.4,
            ).move_to(pos)
            txt = spec.label_es if self.language == "es" else spec.label_en
            lbl = Text(txt, font_size=node_font, color=label_color)
            max_w = node_r * 1.55
            if lbl.width > max_w and lbl.width > 0:
                lbl.scale_to_fit_width(max_w)
            lbl.move_to(pos)

            self._node_mobs.append((spec.pitch_class, dot, lbl))
            self.add(dot, lbl)

        # Optional compact legend below lattice
        if show_legend:
            min_y = min(n.y for n in self.layout.nodes) - node_r - 0.26
            maj_tri = Polygon(
                [0.0, 0.11, 0.0], [-0.075, -0.02, 0.0], [0.075, -0.02, 0.0],
                fill_color=major_color, fill_opacity=0.82,
                stroke_color=major_color, stroke_width=1.0,
            )
            maj_txt = Text(
                "Mayor" if self.language == "es" else "Major",
                font_size=13,
                color="#CBD5E1",
            )
            maj_item = VGroup(maj_tri, maj_txt).arrange(direction=np.array([1.0, 0.0, 0.0]), buff=0.09)

            min_tri = Polygon(
                [0.0, -0.02, 0.0], [-0.075, 0.11, 0.0], [0.075, 0.11, 0.0],
                fill_color=minor_color, fill_opacity=0.82,
                stroke_color=minor_color, stroke_width=1.0,
            )
            min_txt = Text(
                "Menor" if self.language == "es" else "Minor",
                font_size=13,
                color="#CBD5E1",
            )
            min_item = VGroup(min_tri, min_txt).arrange(direction=np.array([1.0, 0.0, 0.0]), buff=0.09)

            legend = VGroup(maj_item, min_item).arrange(direction=np.array([1.0, 0.0, 0.0]), buff=0.42)
            legend.move_to([0.0, min_y, 0.0])
            self.add(legend)

        self.current_state: ActivePitchState = ActivePitchState.empty()
        self.active_triads: tuple[TonnetzTriangleSpec, ...] = ()

    def update_from_state(self, state: ActivePitchState) -> TonnetzView:
        """Highlight active pitch-class nodes, connecting edges, and major/minor triangles."""
        self.current_state = state
        active_pcs = state.active_pitch_classes
        active_tri_set = set(self.layout.active_triangles(active_pcs))
        self.active_triads = tuple(
            tri for tri, _, _ in self._tri_mobs if tri in active_tri_set
        )

        # Triangles
        for tri, poly, lbl in self._tri_mobs:
            if tri in active_tri_set:
                color = self.major_color if tri.quality == "major" else self.minor_color
                poly.set_fill(color=color, opacity=self.triangle_fill_opacity)
                poly.set_stroke(color=color, width=2.4, opacity=0.95)
                if lbl is not None:
                    lbl.set_opacity(0.95)
            else:
                poly.set_fill(opacity=0.0)
                poly.set_stroke(opacity=0.0)
                if lbl is not None:
                    lbl.set_opacity(0.0)

        # Edges
        for pc_a, pc_b, line in self._edge_mobs:
            if pc_a in active_pcs and pc_b in active_pcs:
                line.set_stroke(color=self.active_edge_color, width=2.2, opacity=0.92)
            else:
                line.set_stroke(color=self.edge_color, width=1.4, opacity=0.60)

        # Nodes
        for pc, dot, lbl in self._node_mobs:
            if pc in active_pcs:
                color = _resolve_color(
                    state.pc_to_voices.get(pc, ()),
                    state.pc_to_staves.get(pc, ()),
                    self.voice_colors,
                    self.staff_colors,
                    self.active_node_color,
                )
                dot.set_fill(color=color, opacity=0.96)
                dot.set_stroke(color="#FFF8E6", width=2.0, opacity=1.0)
                lbl.set_color(self.active_label_color)
            else:
                dot.set_fill(color=self.node_fill, opacity=0.96)
                dot.set_stroke(color=self.node_stroke, width=1.4, opacity=1.0)
                lbl.set_color(self.label_color)

        return self

    def clear(self) -> TonnetzView:
        """Reset triangles, edges, and nodes to resting state."""
        return self.update_from_state(ActivePitchState.empty())
