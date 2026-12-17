from dataclasses import dataclass

from .geometry import compute_origin
from .models import AlignmentSpec, Display, round_half_away


@dataclass(frozen=True)
class VisualAlignment:
    """One degree of freedom along a shared edge: where the target sits relative to the reference."""

    reference: Display
    target: Display
    spec: AlignmentSpec

    @property
    def offset(self) -> int:
        """How far the target's start along the shared edge sits from the reference's."""
        if self.spec.edge.is_horizontal_arrangement:
            reference_span, target_span = self.reference.height, self.target.height
        else:
            reference_span, target_span = self.reference.width, self.target.width
        return round_half_away(reference_span * self.spec.reference_anchor
                               - target_span * self.spec.target_anchor)

    @property
    def positions(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """Desktop origins `(reference, target)`. The reference stays put, unless the target is the
        primary display, which is pinned: then the reference moves around it."""
        # Round the relative offset once, independently of the reference's own origin.
        local = self.reference.moved_to((0, 0))
        x, y = compute_origin(local, self.target, self.spec)
        if self.target.is_primary:
            return ((self.target.x - x, self.target.y - y), self.target.origin)
        return (self.reference.origin, (self.reference.x + x, self.reference.y + y))

    @property
    def matches_layout(self) -> bool:
        return self.positions == (self.reference.origin, self.target.origin)
