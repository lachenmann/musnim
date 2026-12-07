"""Pure-Python pitch-space theory and geometry for synchronized parallel views.

Zero Manim dependency so every pitch/MIDI conversion, keyboard layout,
pitch-class circle polygon, Tonnetz triad detector, and timeline state adapter
is unit-tested across platforms in CI.

Frequency ratios returned via the ``ratios.py`` bridge represent exact
theoretical pedagogical models (just or Pythagorean), not empirical claims
about orchestral intonation.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import cos, pi, sin, sqrt
import re

from .note_event_audio import ScheduledNote
from .ratios import pitch_to_ratio, reduce_octave
from .timeline import ScoreTimeline, TimelineStep


_SCIENTIFIC_PITCH_RE = re.compile(r"^([A-Ga-g])(##|bb|[#b]?)(-?\d+)$")

_LETTER_TO_SEMITONE: dict[str, int] = {
    "C": 0,
    "D": 2,
    "E": 4,
    "F": 5,
    "G": 7,
    "A": 9,
    "B": 11,
}

_ACCIDENTAL_TO_OFFSET: dict[str, int] = {
    "": 0,
    "#": 1,
    "##": 2,
    "b": -1,
    "bb": -2,
}

_PC_NAMES_EN_SHARP = (
    "C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B",
)
_PC_NAMES_EN_FLAT = (
    "C", "D♭", "D", "E♭", "E", "F", "G♭", "G", "A♭", "A", "B♭", "B",
)
_PC_NAMES_ES_SHARP = (
    "Do", "Do♯", "Re", "Re♯", "Mi", "Fa", "Fa♯", "Sol", "Sol♯", "La", "La♯", "Si",
)
_PC_NAMES_ES_FLAT = (
    "Do", "Re♭", "Re", "Mi♭", "Mi", "Fa", "Sol♭", "Sol", "La♭", "La", "Si♭", "Si",
)

_LETTER_ES: dict[str, str] = {
    "C": "Do",
    "D": "Re",
    "E": "Mi",
    "F": "Fa",
    "G": "Sol",
    "A": "La",
    "B": "Si",
}

_ACCIDENTAL_UNICODE: dict[str, str] = {
    "": "",
    "#": "♯",
    "##": "♯♯",
    "b": "♭",
    "bb": "♭♭",
}

_BLACK_PITCH_CLASSES: frozenset[int] = frozenset({1, 3, 6, 8, 10})

# Slight asymmetric black-key offsets mimicking acoustic piano keybeds (in white-key widths).
_BLACK_KEY_OFFSET: dict[int, float] = {
    1: -0.07,   # C# / Db
    3: 0.07,    # D# / Eb
    6: -0.09,   # F# / Gb
    8: 0.0,     # G# / Ab
    10: 0.09,   # A# / Bb
}


# ---------------------------------------------------------------------------
# Pitch parsing, MIDI, pitch classes, and readable naming
# ---------------------------------------------------------------------------


def parse_scientific_pitch(pitch: str) -> tuple[str, str, int]:
    """Parse scientific pitch notation (e.g. ``'Eb4'``, ``'F##4'``) into ``(letter, acc, octave)``."""
    if not isinstance(pitch, str):
        raise ValueError(f"Altura científica inválida: {pitch!r}")
    match = _SCIENTIFIC_PITCH_RE.match(pitch.strip())
    if not match:
        raise ValueError(f"Notación científica de altura inválida: {pitch!r}")
    letter, accidental, octave_text = match.groups()
    return letter.upper(), accidental, int(octave_text)


def pitch_to_midi(pitch: str) -> int:
    """Convert scientific pitch notation to exact MIDI note number (``C4 == 60``)."""
    letter, accidental, octave = parse_scientific_pitch(pitch)
    semitone = _LETTER_TO_SEMITONE[letter] + _ACCIDENTAL_TO_OFFSET[accidental]
    return (octave + 1) * 12 + semitone


def midi_to_pitch_class(midi: int) -> int:
    """Return pitch class ``0..11`` (C=0 .. B=11) for a MIDI note number."""
    if not isinstance(midi, int) or isinstance(midi, bool):
        raise TypeError(f"MIDI debe ser un entero: {midi!r}")
    return midi % 12


def pitch_to_pitch_class(pitch: str) -> int:
    """Return pitch class ``0..11`` (C=0 .. B=11) from scientific pitch or bare pitch class."""
    if not isinstance(pitch, str):
        raise ValueError(f"Altura inválida: {pitch!r}")
    text = pitch.strip()
    if _SCIENTIFIC_PITCH_RE.match(text):
        return pitch_to_midi(text) % 12
    bare = re.match(r"^([A-Ga-g])(##|bb|[#b]?)$", text)
    if bare:
        letter, accidental = bare.groups()
        return (_LETTER_TO_SEMITONE[letter.upper()] + _ACCIDENTAL_TO_OFFSET[accidental]) % 12
    raise ValueError(f"Clase de altura inválida: {pitch!r}")


def _resolve_pitch_class(value: str | int) -> int:
    if isinstance(value, bool):
        raise TypeError(f"Clase de altura inválida: {value!r}")
    if isinstance(value, int):
        return value % 12
    return pitch_to_pitch_class(value)


def _resolve_midi(value: str | int) -> int:
    if isinstance(value, bool):
        raise TypeError(f"MIDI inválido: {value!r}")
    if isinstance(value, int):
        return value
    return pitch_to_midi(value)


def pitch_class_name(
    pc: int,
    *,
    language: str = "en",
    prefer_flats: bool = False,
    ascii_accidentals: bool = False,
) -> str:
    """Format pitch class ``0..11`` in English (``'en'``) or Spanish (``'es'``)."""
    idx = midi_to_pitch_class(pc)
    lang = language.lower()
    if lang == "en":
        table = _PC_NAMES_EN_FLAT if prefer_flats else _PC_NAMES_EN_SHARP
    elif lang == "es":
        table = _PC_NAMES_ES_FLAT if prefer_flats else _PC_NAMES_ES_SHARP
    else:
        raise ValueError(f"Idioma no soportado: {language!r} (usa 'en' o 'es')")
    name = table[idx]
    if ascii_accidentals:
        name = name.replace("♯", "#").replace("♭", "b")
    return name


def format_pitch_name(
    pitch: str,
    *,
    language: str = "es",
    include_octave: bool = False,
    ascii_accidentals: bool = False,
) -> str:
    """Format a scientific pitch preserving its original diatonic spelling."""
    letter, accidental, octave = parse_scientific_pitch(pitch)
    lang = language.lower()
    if lang == "es":
        stem = _LETTER_ES[letter]
    elif lang == "en":
        stem = letter
    else:
        raise ValueError(f"Idioma no soportado: {language!r} (usa 'en' o 'es')")
    acc_txt = accidental if ascii_accidentals else _ACCIDENTAL_UNICODE[accidental]
    return f"{stem}{acc_txt}{octave}" if include_octave else f"{stem}{acc_txt}"


def _fifths_line_name(fifths_pos: int, *, language: str = "en") -> str:
    """Exact diatonic pitch-class spelling from position on the line of fifths (C=0, G=1, F=-1)."""
    # Diatonic cycle ordered by fifths: F(-1), C(0), G(1), D(2), A(3), E(4), B(5)
    cycle_en = ("F", "C", "G", "D", "A", "E", "B")
    shifted = fifths_pos + 1
    acc_count, letter_idx = divmod(shifted, 7)
    letter = cycle_en[letter_idx]
    if acc_count == 0:
        acc = ""
    elif acc_count > 0:
        acc = "♯" * acc_count
    else:
        acc = "♭" * (-acc_count)
    stem = _LETTER_ES[letter] if language.lower() == "es" else letter
    return f"{stem}{acc}"


# ---------------------------------------------------------------------------
# Piano keyboard geometry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class KeySpec:
    """Normalized geometry and musical identity of a single piano key."""

    midi: int
    pitch_class: int
    octave: int
    is_black: bool
    name_en: str
    name_es: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class KeyboardLayout:
    """Normalized keyboard layout covering ``[low_midi, high_midi]``."""

    low_midi: int
    high_midi: int
    keys: tuple[KeySpec, ...]
    by_midi: Mapping[int, KeySpec]
    white_keys: tuple[KeySpec, ...]
    black_keys: tuple[KeySpec, ...]
    total_width: float
    total_height: float = 1.0

    def key(self, pitch_or_midi: str | int) -> KeySpec:
        midi = _resolve_midi(pitch_or_midi)
        if midi not in self.by_midi:
            raise KeyError(
                f"Tecla MIDI {midi} fuera del rango [{self.low_midi}, {self.high_midi}]"
            )
        return self.by_midi[midi]


def build_keyboard_layout(
    low: str | int = "C2",
    high: str | int = "C6",
    *,
    black_width_ratio: float = 0.62,
    black_height_ratio: float = 0.62,
) -> KeyboardLayout:
    """Generate clean normalized key coordinates for any MIDI range ``[low, high]``.

    White keys have unit width ``1.0`` and height ``1.0``, laid out left to right
    from ``x = 0.0`` to ``x = total_width`` with bottom at ``y = 0.0`` and top at
    ``y = 1.0``. Black keys sit along the upper edge between adjacent white keys.
    """
    low_midi = _resolve_midi(low)
    high_midi = _resolve_midi(high)
    if high_midi < low_midi:
        raise ValueError(f"Rango de teclado inválido: {low!r}..{high!r}")

    white_keys: list[KeySpec] = []
    black_keys: list[KeySpec] = []
    white_index = 0

    for midi in range(low_midi, high_midi + 1):
        pc = midi % 12
        octave = (midi // 12) - 1
        is_black = pc in _BLACK_PITCH_CLASSES
        name_en = f"{pitch_class_name(pc, language='en')}{octave}"
        name_es = f"{pitch_class_name(pc, language='es')}{octave}"
        if not is_black:
            spec = KeySpec(
                midi=midi,
                pitch_class=pc,
                octave=octave,
                is_black=False,
                name_en=name_en,
                name_es=name_es,
                x=white_index + 0.5,
                y=0.5,
                width=1.0,
                height=1.0,
            )
            white_keys.append(spec)
            white_index += 1
        else:
            # Boundary between the preceding white key (white_index - 1) and next (white_index).
            center_x = float(white_index) + _BLACK_KEY_OFFSET[pc]
            spec = KeySpec(
                midi=midi,
                pitch_class=pc,
                octave=octave,
                is_black=True,
                name_en=name_en,
                name_es=name_es,
                x=center_x,
                y=1.0 - (black_height_ratio / 2.0),
                width=black_width_ratio,
                height=black_height_ratio,
            )
            black_keys.append(spec)

    # Shift coordinates if the range begins on a black key so min_x >= 0.
    all_keys = white_keys + black_keys
    min_x = min(k.x - k.width / 2.0 for k in all_keys)
    shift_x = -min_x if min_x < 0.0 else 0.0
    if shift_x > 0.0:
        white_keys = [
            KeySpec(
                midi=k.midi, pitch_class=k.pitch_class, octave=k.octave,
                is_black=k.is_black, name_en=k.name_en, name_es=k.name_es,
                x=k.x + shift_x, y=k.y, width=k.width, height=k.height,
            )
            for k in white_keys
        ]
        black_keys = [
            KeySpec(
                midi=k.midi, pitch_class=k.pitch_class, octave=k.octave,
                is_black=k.is_black, name_en=k.name_en, name_es=k.name_es,
                x=k.x + shift_x, y=k.y, width=k.width, height=k.height,
            )
            for k in black_keys
        ]

    ordered = tuple(sorted(white_keys + black_keys, key=lambda k: k.midi))
    total_width = max(k.x + k.width / 2.0 for k in ordered)
    by_midi = {k.midi: k for k in ordered}
    return KeyboardLayout(
        low_midi=low_midi,
        high_midi=high_midi,
        keys=ordered,
        by_midi=by_midi,
        white_keys=tuple(white_keys),
        black_keys=tuple(black_keys),
        total_width=total_width,
        total_height=1.0,
    )


# ---------------------------------------------------------------------------
# Pitch-class circle geometry (chromatic & circle of fifths)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CircleNodeSpec:
    """Position and label of one pitch class around a 12-node circle."""

    pitch_class: int
    position_index: int  # 0..11 clockwise from 12 o'clock
    angle_rad: float
    x: float
    y: float
    label_en: str
    label_es: str


@dataclass(frozen=True)
class PitchClassCircleLayout:
    """12-pitch-class circular geometry in chromatic or fifths order."""

    mode: str
    radius: float
    tonic_pc: int
    nodes: tuple[CircleNodeSpec, ...]
    by_pc: Mapping[int, CircleNodeSpec]

    def ordered_pitch_classes(self, active_pcs: Iterable[int]) -> tuple[int, ...]:
        """Sort unique pitch classes clockwise around the circle to avoid self-crossing polygons."""
        unique = {midi_to_pitch_class(pc) for pc in active_pcs}
        return tuple(sorted(unique, key=lambda pc: self.by_pc[pc].position_index))

    def polygon_vertices(self, active_pcs: Iterable[int]) -> tuple[tuple[float, float], ...]:
        """Return clockwise ``(x, y)`` coordinates for the active pitch-class set."""
        ordered = self.ordered_pitch_classes(active_pcs)
        return tuple((self.by_pc[pc].x, self.by_pc[pc].y) for pc in ordered)

    def polygon_edges(self, active_pcs: Iterable[int]) -> tuple[tuple[int, int, int], ...]:
        """Return ``(pc_a, pc_b, semitone_interval)`` edges around the ordered active set.

        - 0 or 1 active pitch class: ``()``
        - 2 active pitch classes: single undirected interval edge
        - >= 3 active pitch classes: closed polygon cycle
        """
        ordered = self.ordered_pitch_classes(active_pcs)
        n = len(ordered)
        if n < 2:
            return ()
        if n == 2:
            a, b = ordered
            return ((a, b, (b - a) % 12),)
        edges: list[tuple[int, int, int]] = []
        for idx in range(n):
            a = ordered[idx]
            b = ordered[(idx + 1) % n]
            edges.append((a, b, (b - a) % 12))
        return tuple(edges)


def build_pitch_class_circle(
    mode: str = "chromatic",
    *,
    radius: float = 1.0,
    tonic: str | int = "C",
    prefer_flats: bool | None = None,
) -> PitchClassCircleLayout:
    """Build a 12-node pitch-class circle starting at 12 o'clock clockwise.

    - ``mode='chromatic'``: clockwise by +1 semitone (C, C♯, D, ..., B).
    - ``mode='fifths'``: clockwise by +7 semitones (C, G, D, A, E, B, F♯/G♭, D♭, A♭, E♭, B♭, F).
    """
    mode_norm = mode.lower().strip()
    if mode_norm not in {"chromatic", "fifths"}:
        raise ValueError(f"Modo de círculo inválido: {mode!r} (usa 'chromatic' o 'fifths')")
    if radius <= 0:
        raise ValueError(f"Radio inválido: {radius!r}")

    tonic_pc = _resolve_pitch_class(tonic)
    step = 1 if mode_norm == "chromatic" else 7
    nodes: list[CircleNodeSpec] = []

    for pos in range(12):
        pc = (tonic_pc + pos * step) % 12
        angle = (pi / 2.0) - pos * (2.0 * pi / 12.0)
        x = radius * cos(angle)
        y = radius * sin(angle)
        if prefer_flats is None:
            use_flats = (mode_norm == "fifths" and pos >= 7)
        else:
            use_flats = prefer_flats
        nodes.append(
            CircleNodeSpec(
                pitch_class=pc,
                position_index=pos,
                angle_rad=angle,
                x=x,
                y=y,
                label_en=pitch_class_name(pc, language="en", prefer_flats=use_flats),
                label_es=pitch_class_name(pc, language="es", prefer_flats=use_flats),
            )
        )

    by_pc = {node.pitch_class: node for node in nodes}
    return PitchClassCircleLayout(
        mode=mode_norm,
        radius=float(radius),
        tonic_pc=tonic_pc,
        nodes=tuple(nodes),
        by_pc=by_pc,
    )


# ---------------------------------------------------------------------------
# Tonnetz triangular lattice geometry & triad detection
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TonnetzNodeSpec:
    """One node on the triangular Tonnetz lattice."""

    q: int  # fifths axis (+7 semitones)
    r: int  # major-third axis (+4 semitones)
    pitch_class: int
    x: float
    y: float
    label_en: str
    label_es: str


@dataclass(frozen=True)
class TonnetzTriangleSpec:
    """One major (upward) or minor (downward) triad triangle on the Tonnetz."""

    nodes: tuple[tuple[int, int], tuple[int, int], tuple[int, int]]
    pitch_classes: frozenset[int]
    root_pc: int
    quality: str  # "major" | "minor"
    centroid: tuple[float, float]
    label_en: str
    label_es: str


@dataclass(frozen=True)
class TonnetzLayout:
    """Compact triangular Tonnetz window centered visually around ``(0, 0)``."""

    tonic_pc: int
    q_range: tuple[int, int]
    r_range: tuple[int, int]
    nodes: tuple[TonnetzNodeSpec, ...]
    by_coord: Mapping[tuple[int, int], TonnetzNodeSpec]
    coords_by_pc: Mapping[int, tuple[tuple[int, int], ...]]
    edges: tuple[tuple[tuple[int, int], tuple[int, int]], ...]
    triangles: tuple[TonnetzTriangleSpec, ...]

    def active_triangles(self, active_pcs: Iterable[int]) -> tuple[TonnetzTriangleSpec, ...]:
        """Return every Tonnetz triad triangle whose 3 pitch classes are currently active."""
        pcs = frozenset(midi_to_pitch_class(pc) for pc in active_pcs)
        if len(pcs) < 3:
            return ()
        return tuple(tri for tri in self.triangles if tri.pitch_classes <= pcs)


def detect_triads(active_pcs: Iterable[int]) -> tuple[tuple[int, str], ...]:
    """Return unique ``(root_pc, quality)`` pairs for all major/minor triads inside ``active_pcs``."""
    pcs = frozenset(midi_to_pitch_class(pc) for pc in active_pcs)
    if len(pcs) < 3:
        return ()
    found: list[tuple[int, str]] = []
    for root in range(12):
        if {root, (root + 4) % 12, (root + 7) % 12} <= pcs:
            found.append((root, "major"))
        if {root, (root + 3) % 12, (root + 7) % 12} <= pcs:
            found.append((root, "minor"))
    return tuple(found)


def _tonic_fifths_offset(tonic_pc: int) -> int:
    """Map a tonic pitch class to its canonical position on the line of fifths."""
    # Prefer standard tonal centers (C=0, G=1, D=2, A=3, E=4, B=5, F#=6, F=-1, Bb=-2, Eb=-3, Ab=-4, Db=-5)
    mapping = {
        0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6,
        5: -1, 10: -2, 3: -3, 8: -4, 1: -5,
    }
    return mapping[tonic_pc % 12]


def build_tonnetz_layout(
    *,
    tonic: str | int = "C",
    q_range: tuple[int, int] = (-1, 3),
    r_range: tuple[int, int] = (-1, 1),
    spacing: float = 1.0,
    prefer_flats: bool | None = None,
) -> TonnetzLayout:
    """Build a compact triangular Tonnetz grid centered visually at ``(0, 0)``.

    Axes:
    - ``q -> q + 1``: perfect fifth (+7 semitones), horizontal ``+spacing``.
    - ``r -> r + 1``: major third (+4 semitones), up-right ``(+0.5, +sqrt(3)/2) * spacing``.
    - ``(q, r) -> (q + 1, r - 1)``: minor third (+3 semitones), down-right.

    Triangles:
    - Upward ``{(q, r), (q + 1, r), (q, r + 1)}``: major triad on ``(q, r)``.
    - Downward ``{(q, r), (q + 1, r), (q + 1, r - 1)}``: minor triad on ``(q, r)``.
    """
    q_min, q_max = q_range
    r_min, r_max = r_range
    if q_max <= q_min or r_max <= r_min:
        raise ValueError(f"Rango de Tonnetz inválido: q={q_range}, r={r_range}")
    if spacing <= 0:
        raise ValueError(f"Espaciado de Tonnetz inválido: {spacing!r}")

    tonic_pc = _resolve_pitch_class(tonic)
    tonic_fifths = _tonic_fifths_offset(tonic_pc)
    dy = spacing * (sqrt(3.0) / 2.0)

    raw_nodes: list[tuple[int, int, int, float, float, str, str]] = []
    for r in range(r_min, r_max + 1):
        for q in range(q_min, q_max + 1):
            pc = (tonic_pc + 7 * q + 4 * r) % 12
            x = (q + 0.5 * r) * spacing
            y = r * dy
            if prefer_flats is None:
                fifths_pos = tonic_fifths + q + 4 * r
                label_en = _fifths_line_name(fifths_pos, language="en")
                label_es = _fifths_line_name(fifths_pos, language="es")
            else:
                label_en = pitch_class_name(pc, language="en", prefer_flats=prefer_flats)
                label_es = pitch_class_name(pc, language="es", prefer_flats=prefer_flats)
            raw_nodes.append((q, r, pc, x, y, label_en, label_es))

    # Visually center bounding box at (0, 0).
    min_x = min(n[3] for n in raw_nodes)
    max_x = max(n[3] for n in raw_nodes)
    min_y = min(n[4] for n in raw_nodes)
    max_y = max(n[4] for n in raw_nodes)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    nodes = tuple(
        TonnetzNodeSpec(
            q=q, r=r, pitch_class=pc, x=x - cx, y=y - cy,
            label_en=label_en, label_es=label_es,
        )
        for q, r, pc, x, y, label_en, label_es in raw_nodes
    )
    by_coord = {(n.q, n.r): n for n in nodes}
    coords_by_pc_mut: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for n in nodes:
        coords_by_pc_mut[n.pitch_class].append((n.q, n.r))
    coords_by_pc = {pc: tuple(coords) for pc, coords in coords_by_pc_mut.items()}

    # Unique lattice edges: fifth (+1, 0), major third (0, +1), minor third (+1, -1).
    edge_set: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    for coord in by_coord:
        q, r = coord
        for dq, dr in ((1, 0), (0, 1), (1, -1)):
            nbr = (q + dq, r + dr)
            if nbr in by_coord:
                a, b = (coord, nbr) if coord < nbr else (nbr, coord)
                edge_set.add((a, b))
    edges = tuple(sorted(edge_set))

    # Closed triangles: upward = major triad, downward = minor triad.
    triangles: list[TonnetzTriangleSpec] = []
    for n in nodes:
        q, r = n.q, n.r
        # Upward major triad: (q, r), (q+1, r), (q, r+1)
        maj_coords = ((q, r), (q + 1, r), (q, r + 1))
        if all(c in by_coord for c in maj_coords):
            v0, v1, v2 = (by_coord[c] for c in maj_coords)
            triangles.append(
                TonnetzTriangleSpec(
                    nodes=maj_coords,
                    pitch_classes=frozenset({v0.pitch_class, v1.pitch_class, v2.pitch_class}),
                    root_pc=v0.pitch_class,
                    quality="major",
                    centroid=((v0.x + v1.x + v2.x) / 3.0, (v0.y + v1.y + v2.y) / 3.0),
                    label_en=v0.label_en,
                    label_es=v0.label_es,
                )
            )
        # Downward minor triad: (q, r), (q+1, r), (q+1, r-1)
        min_coords = ((q, r), (q + 1, r), (q + 1, r - 1))
        if all(c in by_coord for c in min_coords):
            v0, v1, v2 = (by_coord[c] for c in min_coords)
            triangles.append(
                TonnetzTriangleSpec(
                    nodes=min_coords,
                    pitch_classes=frozenset({v0.pitch_class, v1.pitch_class, v2.pitch_class}),
                    root_pc=v0.pitch_class,
                    quality="minor",
                    centroid=((v0.x + v1.x + v2.x) / 3.0, (v0.y + v1.y + v2.y) / 3.0),
                    label_en=f"{v0.label_en}m",
                    label_es=f"{v0.label_es}m",
                )
            )

    return TonnetzLayout(
        tonic_pc=tonic_pc,
        q_range=q_range,
        r_range=r_range,
        nodes=nodes,
        by_coord=by_coord,
        coords_by_pc=coords_by_pc,
        edges=edges,
        triangles=tuple(triangles),
    )


# ---------------------------------------------------------------------------
# Bridge with ratios.py (theoretical pedagogical frequency ratios)
# ---------------------------------------------------------------------------


def relative_pitch_ratios(
    pitches: Iterable[str],
    *,
    reference: str | None = None,
    tuning: str = "just",
    reduce_to_octave: bool = True,
) -> dict[str, Fraction]:
    """Compute exact theoretical frequency ratios relative to ``reference`` (or lowest pitch).

    This helper provides a pedagogical acoustic model built on ``ratios.py``
    (just or Pythagorean intonation) and does not describe empirical orchestral tuning.
    """
    unique_pitches = tuple(dict.fromkeys(pitches))
    if not unique_pitches:
        return {}
    ref_pitch = (
        reference
        if reference is not None
        else min(unique_pitches, key=pitch_to_midi)
    )
    ref_ratio = pitch_to_ratio(ref_pitch, tuning=tuning)
    out: dict[str, Fraction] = {}
    for pitch in unique_pitches:
        ratio = pitch_to_ratio(pitch, tuning=tuning) / ref_ratio
        if reduce_to_octave:
            ratio = reduce_octave(ratio)
        out[pitch] = ratio
    return out


# ---------------------------------------------------------------------------
# Temporal state adapter: TimelineStep -> ActivePitchState
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ActiveNoteSnapshot:
    """Immutable snapshot of one sounding note at a point in a musical timeline."""

    note_id: str
    pitch: str
    midi: int
    pitch_class: int
    staff: str | None = None
    voice: str | None = None
    measure: int | None = None
    is_sustained: bool = False


@dataclass(frozen=True)
class ActivePitchState:
    """Immutable visual state feeding any parallel view without duplicating timing logic."""

    beat: Fraction | None
    time_seconds: float
    notes: tuple[ActiveNoteSnapshot, ...]
    active_midis: frozenset[int]
    active_pitch_classes: frozenset[int]
    midi_to_voices: Mapping[int, tuple[str, ...]]
    midi_to_staves: Mapping[int, tuple[str, ...]]
    pc_to_voices: Mapping[int, tuple[str, ...]]
    pc_to_staves: Mapping[int, tuple[str, ...]]
    bass_pitch: str | None = None
    bass_midi: int | None = None
    attack_midis: frozenset[int] = frozenset()
    sustained_midis: frozenset[int] = frozenset()
    retriggered_midis: frozenset[int] = frozenset()
    retrigger_counts: Mapping[int, int] = ()  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if not isinstance(self.retrigger_counts, dict):
            object.__setattr__(self, "retrigger_counts", dict(self.retrigger_counts))

    @classmethod
    def empty(cls, time_seconds: float = 0.0, beat: Fraction | None = None) -> ActivePitchState:
        return cls(
            beat=beat,
            time_seconds=float(time_seconds),
            notes=(),
            active_midis=frozenset(),
            active_pitch_classes=frozenset(),
            midi_to_voices={},
            midi_to_staves={},
            pc_to_voices={},
            pc_to_staves={},
            bass_pitch=None,
            bass_midi=None,
            attack_midis=frozenset(),
            sustained_midis=frozenset(),
            retriggered_midis=frozenset(),
            retrigger_counts={},
        )

    @property
    def is_empty(self) -> bool:
        return len(self.notes) == 0

    def relative_ratios(
        self,
        *,
        reference: str | None = None,
        tuning: str = "just",
        reduce_to_octave: bool = True,
    ) -> dict[str, Fraction]:
        """Theoretical exact ``Fraction`` ratios of active notes against bass or ``reference``."""
        if not self.notes:
            return {}
        ref = reference if reference is not None else self.bass_pitch
        return relative_pitch_ratios(
            (n.pitch for n in self.notes),
            reference=ref,
            tuning=tuning,
            reduce_to_octave=reduce_to_octave,
        )


def build_active_pitch_state(
    snapshots: Iterable[ActiveNoteSnapshot],
    *,
    beat: Fraction | None = None,
    time_seconds: float = 0.0,
    previous_midis: Iterable[int] = (),
    previous_retrigger_counts: Mapping[int, int] | None = None,
) -> ActivePitchState:
    """Assemble an immutable ``ActivePitchState`` from sounding note snapshots.

    Explicitly separates freshly attacked keys (``attack_midis``), sustained/tied
    keys (``sustained_midis``), and consecutive repeated-note re-articulations
    (``retriggered_midis`` + ``retrigger_counts``).
    """
    ordered = tuple(sorted(snapshots, key=lambda s: (s.midi, s.note_id)))
    if not ordered:
        return ActivePitchState.empty(time_seconds=time_seconds, beat=beat)

    midi_voices: dict[int, list[str]] = defaultdict(list)
    midi_staves: dict[int, list[str]] = defaultdict(list)
    pc_voices: dict[int, list[str]] = defaultdict(list)
    pc_staves: dict[int, list[str]] = defaultdict(list)
    attack_set: set[int] = set()
    all_midis_set: set[int] = set()

    for snap in ordered:
        all_midis_set.add(snap.midi)
        if not snap.is_sustained:
            attack_set.add(snap.midi)
        if snap.voice and snap.voice not in midi_voices[snap.midi]:
            midi_voices[snap.midi].append(snap.voice)
        if snap.staff and snap.staff not in midi_staves[snap.midi]:
            midi_staves[snap.midi].append(snap.staff)
        if snap.voice and snap.voice not in pc_voices[snap.pitch_class]:
            pc_voices[snap.pitch_class].append(snap.voice)
        if snap.staff and snap.staff not in pc_staves[snap.pitch_class]:
            pc_staves[snap.pitch_class].append(snap.staff)

    prev_set = frozenset(previous_midis)
    prev_counts = previous_retrigger_counts or {}
    attack_midis = frozenset(attack_set)
    sustained_midis = frozenset(all_midis_set - attack_set)
    retriggered_midis = attack_midis & prev_set

    retrigger_counts: dict[int, int] = {}
    for midi in all_midis_set:
        if midi in retriggered_midis:
            retrigger_counts[midi] = prev_counts.get(midi, 1) + 1
        elif midi in attack_midis:
            retrigger_counts[midi] = 1
        elif midi in prev_counts:
            retrigger_counts[midi] = prev_counts[midi]

    bass = ordered[0]
    return ActivePitchState(
        beat=beat,
        time_seconds=float(time_seconds),
        notes=ordered,
        active_midis=frozenset(all_midis_set),
        active_pitch_classes=frozenset(s.pitch_class for s in ordered),
        midi_to_voices={k: tuple(v) for k, v in midi_voices.items()},
        midi_to_staves={k: tuple(v) for k, v in midi_staves.items()},
        pc_to_voices={k: tuple(v) for k, v in pc_voices.items()},
        pc_to_staves={k: tuple(v) for k, v in pc_staves.items()},
        bass_pitch=bass.pitch,
        bass_midi=bass.midi,
        attack_midis=attack_midis,
        sustained_midis=sustained_midis,
        retriggered_midis=retriggered_midis,
        retrigger_counts=retrigger_counts,
    )


def active_pitch_state_from_step(
    step: TimelineStep,
    *,
    timeline: ScoreTimeline | None = None,
    previously_active: Mapping[str, ScheduledNote] | None = None,
    previous_midis: Iterable[int] = (),
    previous_retrigger_counts: Mapping[int, int] | None = None,
    active_ties_out: Iterable[str] = (),
) -> ActivePitchState:
    """Convert a ``TimelineStep`` into an ``ActivePitchState`` respecting ties, overlaps, and re-attacks."""
    attack_ids = {item.event.id for item in step.attacks}
    # If caller didn't pass previous_midis explicitly, infer from step.releases for repeated notes.
    inferred_prev: set[int] = set(previous_midis)
    if not inferred_prev and step.releases:
        for rel in step.releases:
            inferred_prev.add(pitch_to_midi(rel.event.pitch))

    if timeline is not None:
        sounding = timeline.active_notes_at(step.time_seconds)
        snapshots = [
            ActiveNoteSnapshot(
                note_id=item.event.id,
                pitch=item.event.pitch,
                midi=pitch_to_midi(item.event.pitch),
                pitch_class=pitch_to_pitch_class(item.event.pitch),
                staff=item.event.staff,
                voice=item.event.voice,
                measure=item.event.measure,
                is_sustained=(
                    item.event.is_tied_continuation
                    or (item.event.id not in attack_ids)
                ),
            )
            for item in sounding
        ]
        return build_active_pitch_state(
            snapshots,
            beat=step.beat,
            time_seconds=step.time_seconds,
            previous_midis=inferred_prev,
            previous_retrigger_counts=previous_retrigger_counts,
        )

    ties_out = set(active_ties_out)
    current: dict[str, ScheduledNote] = dict(previously_active or {})
    if previously_active:
        for item in previously_active.values():
            inferred_prev.add(pitch_to_midi(item.event.pitch))
    for rel in step.releases:
        if rel.event.id not in ties_out:
            current.pop(rel.event.id, None)
    for atk in step.attacks:
        if atk.event.is_tied_continuation and atk.event.tie_from:
            current.pop(atk.event.tie_from, None)
        current[atk.event.id] = atk

    snapshots = [
        ActiveNoteSnapshot(
            note_id=item.event.id,
            pitch=item.event.pitch,
            midi=pitch_to_midi(item.event.pitch),
            pitch_class=pitch_to_pitch_class(item.event.pitch),
            staff=item.event.staff,
            voice=item.event.voice,
            measure=item.event.measure,
            is_sustained=(
                item.event.is_tied_continuation
                or (item.event.id not in attack_ids)
            ),
        )
        for item in current.values()
    ]
    return build_active_pitch_state(
        snapshots,
        beat=step.beat,
        time_seconds=step.time_seconds,
        previous_midis=inferred_prev,
        previous_retrigger_counts=previous_retrigger_counts,
    )
