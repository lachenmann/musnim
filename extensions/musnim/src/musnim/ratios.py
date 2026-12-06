"""Exact ideal acoustic ratios; orchestral tuning requires empirical study."""

from fractions import Fraction
from math import log2
import re
from types import MappingProxyType


def cents(ratio: Fraction) -> float:
    """Logarithmic size of a positive frequency ratio in cents."""
    if ratio <= 0:
        raise ValueError("La razón de frecuencias debe ser positiva")
    return 1200 * log2(float(ratio))


def reduce_octave(ratio: Fraction) -> Fraction:
    """Place a positive frequency ratio in [1, 2)."""
    if ratio <= 0:
        raise ValueError("La razón de frecuencias debe ser positiva")
    while ratio < 1:
        ratio *= 2
    while ratio >= 2:
        ratio /= 2
    return ratio


def fifth_chain(steps: int) -> Fraction:
    """Pure fifths, octave reduced. E = 81/64; E flat = 32/27."""
    if not isinstance(steps, int) or isinstance(steps, bool):
        raise TypeError("steps debe ser un entero")
    return reduce_octave(Fraction(3, 2) ** steps)


def monochord_frequency_ratios() -> tuple[Fraction, Fraction, Fraction]:
    """Do–Sol–Do' normalized to its first tone."""
    return (Fraction(1), Fraction(3, 2), Fraction(2))


PYTHAGOREAN = MappingProxyType({
    "fifth": Fraction(3, 2), "octave": Fraction(2),
    "major_third": fifth_chain(4), "minor_third": fifth_chain(-3),
})
JUST = MappingProxyType({
    "fifth": Fraction(3, 2), "octave": Fraction(2),
    "major_third": Fraction(5, 4), "minor_third": Fraction(6, 5),
})


def syntonic_comma() -> Fraction:
    """Pythagorean major third divided by the just major third: 81/80."""
    return PYTHAGOREAN["major_third"] / JUST["major_third"]


_PITCH_PATTERN = re.compile(r"^([A-G])(##|bb|[#b]?)(-?\d+)$")

_JUST_PITCH_CLASSES = MappingProxyType({
    "C": Fraction(1, 1),
    "C#": Fraction(25, 24),
    "Db": Fraction(16, 15),
    "D": Fraction(9, 8),
    "D#": Fraction(75, 64),
    "Eb": Fraction(6, 5),
    "E": Fraction(5, 4),
    "F": Fraction(4, 3),
    "F#": Fraction(45, 32),
    "Gb": Fraction(64, 45),
    "G": Fraction(3, 2),
    "G#": Fraction(25, 16),
    "Ab": Fraction(8, 5),
    "A": Fraction(5, 3),
    "A#": Fraction(225, 128),
    "Bb": Fraction(9, 5),
    "B": Fraction(15, 8),
})

_JUST_CHROMATIC_SEMITONE = Fraction(25, 24)

_PYTHAGOREAN_FIFTH_STEPS = MappingProxyType({
    "F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5,
})


def pitch_to_ratio(pitch: str, *, tuning: str = "just") -> Fraction:
    """Exact frequency ratio relative to C4=1 for scientific pitch notation."""
    if not isinstance(pitch, str):
        raise ValueError(f"Altura inválida: {pitch!r}")
    match = _PITCH_PATTERN.match(pitch.strip())
    if not match:
        raise ValueError(f"Notación de altura inválida: {pitch!r}")
    letter, accidental, octave_text = match.groups()
    octave = int(octave_text)
    key = letter + accidental

    if tuning == "just":
        base = _JUST_PITCH_CLASSES.get(key)
        if base is None:
            natural = _JUST_PITCH_CLASSES[letter]
            if accidental == "#":
                base = natural * _JUST_CHROMATIC_SEMITONE
            elif accidental == "##":
                base = natural * (_JUST_CHROMATIC_SEMITONE ** 2)
            elif accidental == "b":
                base = natural / _JUST_CHROMATIC_SEMITONE
            elif accidental == "bb":
                base = natural / (_JUST_CHROMATIC_SEMITONE ** 2)
            else:
                raise ValueError(f"Altura no soportada en afinación justa: {pitch!r}")
    elif tuning == "pythagorean":
        steps = _PYTHAGOREAN_FIFTH_STEPS[letter]
        if accidental == "#":
            steps += 7
        elif accidental == "##":
            steps += 14
        elif accidental == "b":
            steps -= 7
        elif accidental == "bb":
            steps -= 14
        base = fifth_chain(steps)
    else:
        raise ValueError(f"Sistema de afinación desconocido: {tuning!r}")

    shift = octave - 4
    octave_factor = Fraction(2) ** shift if shift >= 0 else Fraction(1, 2 ** (-shift))
    return base * octave_factor
