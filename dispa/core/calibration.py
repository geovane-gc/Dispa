import math
from dataclasses import dataclass
from typing import Optional

from .alignment import VisualAlignment
from .models import AlignmentSpec, Display, RelativeEdge, round_half_away


@dataclass(frozen=True)
class Hit:
    kind: str  # "outside", "corner" or "edge"
    spec: Optional[AlignmentSpec] = None


OUTSIDE = Hit("outside")
CORNER = Hit("corner")


class EdgeCalibration:
    """Hit testing in target-local logical points, origin top left.

    The current desktop arrangement is deliberately not an input.
    """

    def __init__(self, width: float, height: float) -> None:
        self.width = width
        self.height = height
        self.reference_anchor = 0.5
        self.pointer: Optional[tuple[float, float]] = None
        self._pressed_at: Optional[tuple[float, float]] = None

    @property
    def band(self) -> float:
        return min(96, min(self.width, self.height) * 0.09)

    @property
    def hit(self) -> Hit:
        p = self.pointer
        if (p is None or not math.isfinite(p[0]) or not math.isfinite(p[1]) or self.width <= 0
                or self.height <= 0 or not 0 <= p[0] <= self.width or not 0 <= p[1] <= self.height):
            return OUTSIDE
        x, y = p
        side = min(x, self.width - x) <= self.band
        end = min(y, self.height - y) <= self.band
        if side and end:
            return CORNER
        if not (side or end):
            return OUTSIDE
        # Clicking the left edge of the target panel means the reference is on the right.
        if side:
            edge = RelativeEdge.RIGHT if x < self.width / 2 else RelativeEdge.LEFT
            target_anchor = y / self.height
        else:
            edge = RelativeEdge.BOTTOM if y < self.height / 2 else RelativeEdge.TOP
            target_anchor = x / self.width
        return Hit("edge", AlignmentSpec(edge, self.reference_anchor, target_anchor))

    def hover(self, position: Optional[tuple[float, float]]) -> None:
        self.pointer = position
        if self._pressed_at is not None:
            down = self._pressed_at
            if (position is None or math.hypot(down[0] - position[0], down[1] - position[1]) > 5
                    or self.hit.kind != "edge"):
                self._pressed_at = None

    def press(self, point: tuple[float, float]) -> None:
        self.hover(point)
        self._pressed_at = point if self.hit.kind == "edge" else None

    def release(self, point: tuple[float, float]) -> bool:
        self.hover(point)
        down, self._pressed_at = self._pressed_at, None
        release = self.hit
        if down is None or release.kind != "edge":
            return False
        # Use the intended down position, not small motion during a click.
        self.pointer = down
        start = self.hit
        if start.kind != "edge" or start.spec.edge is not release.spec.edge:
            self.pointer = point
            return False
        return True

    def move_reference(self, steps: int) -> None:
        self._pressed_at = None
        tick = round_half_away(self.reference_anchor * 20)
        self.reference_anchor = min(19, max(1, tick + min(20, max(-20, steps)))) / 20

    def center_reference(self) -> None:
        self._pressed_at = None
        self.reference_anchor = 0.5

    @staticmethod
    def can_apply(spec: AlignmentSpec, reference: Display, target: Display) -> bool:
        """Fractions are invariant to logical resolution changes. Refuse a layout whose shared edge
        would be too short, because the minimum shared edge would silently move the chosen line."""
        if (reference.name == target.name or (reference.is_primary and target.is_primary)
                or not 0 <= spec.reference_anchor <= 1
                or not 0 <= spec.target_anchor <= 1
                or any(d.width <= 0 or d.height <= 0 for d in (reference, target))):
            return False
        pair = VisualAlignment(reference, target, spec)
        (ref_x, ref_y), (target_x, target_y) = pair.positions
        offset = target_y - ref_y if spec.edge.is_horizontal_arrangement else target_x - ref_x
        return offset == pair.offset
