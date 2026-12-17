"""Value types shared by the whole app.

Everything is in one desktop coordinate space: top-left origin, +y down.
"""

import math
from dataclasses import dataclass, replace
from enum import Enum


def round_half_away(value: float) -> int:
    """Round halves away from zero, like Swift's `.rounded()` (Python's `round` rounds halves to even)."""
    return int(math.copysign(math.floor(abs(value) + 0.5), value))


class RelativeEdge(Enum):
    """The edge of the target display that touches the reference display."""

    LEFT = "left"
    RIGHT = "right"
    TOP = "top"
    BOTTOM = "bottom"

    @property
    def short_label(self) -> str:
        return {"left": "Left", "right": "Right", "top": "Above", "bottom": "Below"}[self.value]

    @property
    def arrow(self) -> str:
        return {"left": "←", "right": "→", "top": "↑", "bottom": "↓"}[self.value]

    def position_label(self, reference_label: str) -> str:
        """Where the reference display sits relative to the target, e.g. "Laptop on the left"."""
        where = {"left": "on the left", "right": "on the right",
                 "top": "above the display", "bottom": "below the display"}[self.value]
        return f"{reference_label} {where}"

    @property
    def opposite(self) -> "RelativeEdge":
        return {"left": RelativeEdge.RIGHT, "right": RelativeEdge.LEFT,
                "top": RelativeEdge.BOTTOM, "bottom": RelativeEdge.TOP}[self.value]

    @property
    def is_horizontal_arrangement(self) -> bool:
        """True when the displays sit side by side, so alignment shifts along Y."""
        return self in (RelativeEdge.LEFT, RelativeEdge.RIGHT)


def _clamp_unit(value: float) -> float:
    return min(max(value, 0.0), 1.0)


@dataclass(frozen=True)
class AlignmentSpec:
    """Where on the target's touching edge (`target_anchor`) the reference's `reference_anchor` lands.

    Anchors are fractions in [0, 1] along the shared edge: 0 is top (side by side) or left (stacked).
    """

    edge: RelativeEdge
    reference_anchor: float = 0.5
    target_anchor: float = 0.5

    def __post_init__(self) -> None:
        object.__setattr__(self, "reference_anchor", _clamp_unit(self.reference_anchor))
        object.__setattr__(self, "target_anchor", _clamp_unit(self.target_anchor))

    @property
    def reference_position(self) -> RelativeEdge:
        """Geometry records the target's edge. Presets describe where the reference sits."""
        return self.edge.opposite

    def to_dict(self) -> dict:
        return {"edge": self.edge.value, "reference_anchor": self.reference_anchor,
                "target_anchor": self.target_anchor}

    @staticmethod
    def from_dict(data: dict) -> "AlignmentSpec":
        return AlignmentSpec(RelativeEdge(data["edge"]), float(data["reference_anchor"]),
                             float(data["target_anchor"]))


@dataclass(frozen=True)
class Display:
    """One enabled, non-mirrored monitor. `x`, `y`, `width`, `height` are its logical bounds."""

    name: str
    label: str
    identity: str
    is_builtin: bool
    x: int
    y: int
    width: int
    height: int
    physical_mm: tuple[int, int]
    scale: float
    transform: int
    is_primary: bool = False  # the desktop origin is pinned to it, so it cannot be moved

    @property
    def origin(self) -> tuple[int, int]:
        return (self.x, self.y)

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2, self.y + self.height / 2)

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height

    def moved_to(self, origin: tuple[int, int]) -> "Display":
        return replace(self, x=origin[0], y=origin[1])
