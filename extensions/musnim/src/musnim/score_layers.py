"""Graphical layers in a LilyPond SVG, independent of the SVG node order.

LilyPond provides SVG groups for musical grobs through output-attributes.
A note uses data-musnim-id; other grobs use data-musnim-role and may
declare one or more owners (comma-separated for shared chord stems),
as well as optional staff, voice, and system identifiers.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import xml.etree.ElementTree as ET

from .engraving import LilyPondError


def _parse_owners(raw: str | None, graphic_id: str) -> str | None:
    if raw is None:
        return None
    parts = [token.strip() for token in raw.split(",")]
    if not parts or any(not token for token in parts):
        raise LilyPondError(f"Propietario musical vacío: {graphic_id}")
    if len(parts) != len(set(parts)):
        raise LilyPondError(f"Propietario musical duplicado en {graphic_id}: {raw}")
    return ",".join(parts)


def _parse_optional_label(raw: str | None, attr: str, graphic_id: str) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        raise LilyPondError(f"Atributo {attr} vacío: {graphic_id}")
    return value


def _parse_optional_positive_int(
    raw: str | None, label: str, graphic_id: str
) -> int | None:
    if raw is None:
        return None
    text = raw.strip()
    if not text.isdigit() or int(text) < 1:
        raise LilyPondError(f"{label} inválido en {graphic_id}: {raw!r}")
    return int(text)


@dataclass(frozen=True)
class ScoreGraphic:
    """A selectable LilyPond engraved element."""

    role: str
    svg_id: str
    owner: str | None = None
    staff: str | None = None
    voice: str | None = None
    system: int | None = None
    subtype: str | None = None
    rest_id: str | None = None
    text: str | None = None
    measure: int | None = None

    @property
    def owners(self) -> tuple[str, ...]:
        """Individual musical event IDs attached to this graphic (1 for solo, N for chords)."""
        if self.owner is None:
            return ()
        return tuple(token.strip() for token in self.owner.split(",") if token.strip())


def read_score_layers(source: str | Path) -> tuple[ScoreGraphic, ...]:
    """Collect grob roles and ids from an SVG document.

    Graphic traversal order is returned for inspection, but the animation
    sequence must choose layers by role and musical-event identifiers.
    """
    try:
        root = ET.parse(source).getroot()
    except (ET.ParseError, OSError) as error:
        raise LilyPondError(f"No se puede leer SVG de capas: {source}") from error

    result: list[ScoreGraphic] = []
    known_ids: set[str] = set()
    for element in root.iter():
        role = element.attrib.get("data-musnim-role")
        if role is None:
            continue
        graphic_id = element.attrib.get("id")
        if not role or not graphic_id:
            raise LilyPondError(
                f"Grob sin id o data-musnim-role: {element.tag}"
            )
        if graphic_id in known_ids:
            raise LilyPondError(f"ID gráfico duplicado: {graphic_id}")
        owner = _parse_owners(element.attrib.get("data-musnim-owner"), graphic_id)
        staff = _parse_optional_label(
            element.attrib.get("data-musnim-staff"), "data-musnim-staff", graphic_id
        )
        voice = _parse_optional_label(
            element.attrib.get("data-musnim-voice"), "data-musnim-voice", graphic_id
        )
        system = _parse_optional_positive_int(
            element.attrib.get("data-musnim-system"), "Sistema", graphic_id
        )
        subtype = _parse_optional_label(
            element.attrib.get("data-musnim-subtype"), "data-musnim-subtype", graphic_id
        )
        rest_id = _parse_optional_label(
            element.attrib.get("data-musnim-rest-id"), "data-musnim-rest-id", graphic_id
        )
        text = _parse_optional_label(
            element.attrib.get("data-musnim-text"), "data-musnim-text", graphic_id
        )
        measure = _parse_optional_positive_int(
            element.attrib.get("data-musnim-measure"), "Compás", graphic_id
        )
        result.append(
            ScoreGraphic(
                role, graphic_id, owner, staff, voice, system, subtype, rest_id,
                text, measure,
            )
        )
        known_ids.add(graphic_id)
    return tuple(result)


def select_score_layers(
    layers: tuple[ScoreGraphic, ...],
    role: str | None = None,
    *,
    owner: str | None = None,
    staff: str | None = None,
    voice: str | None = None,
    system: int | None = None,
    subtype: str | None = None,
    rest_id: str | None = None,
    text: str | None = None,
    measure: int | None = None,
) -> tuple[ScoreGraphic, ...]:
    """Return all layers matching the given semantic metadata filters."""
    return tuple(
        part
        for part in layers
        if (role is None or part.role == role)
        and (owner is None or owner in part.owners)
        and (staff is None or part.staff == staff)
        and (voice is None or part.voice == voice)
        and (system is None or part.system == system)
        and (subtype is None or part.subtype == subtype)
        and (rest_id is None or part.rest_id == rest_id)
        and (text is None or part.text == text)
        and (measure is None or part.measure == measure)
    )


def require_score_layer(
    layers: tuple[ScoreGraphic, ...],
    role: str,
    *,
    owner: str | None = None,
    staff: str | None = None,
    voice: str | None = None,
    system: int | None = None,
    subtype: str | None = None,
    rest_id: str | None = None,
    text: str | None = None,
    measure: int | None = None,
) -> ScoreGraphic:
    """Return exactly one layer matching the semantic role and filters."""
    matches = select_score_layers(
        layers,
        role,
        owner=owner,
        staff=staff,
        voice=voice,
        system=system,
        subtype=subtype,
        rest_id=rest_id,
        text=text,
        measure=measure,
    )
    if len(matches) != 1:
        raise LilyPondError(
            f"Se esperaba exactamente un elemento SVG para "
            f"{role} (owner={owner!r}, staff={staff!r}, voice={voice!r}, "
            f"system={system!r}, subtype={subtype!r}, rest_id={rest_id!r}, "
            f"text={text!r}, measure={measure!r}); "
            f"encontrados: {len(matches)}"
        )
    return matches[0]
