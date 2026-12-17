import unittest

from dispa.core.alignment import VisualAlignment
from dispa.core.models import AlignmentSpec, RelativeEdge

from .support import display, laptop, monitor27


def primary_monitor27():
    return display("DP-1", 0, 0, 2560, 1440, label="27 4K", primary=True)


class VisualAlignmentTests(unittest.TestCase):
    def test_offset_and_positions_for_each_edge(self):
        for edge, offset, target in [
            (RelativeEdge.RIGHT, -162, (1728, -162)),
            (RelativeEdge.LEFT, -162, (-2560, -162)),
            (RelativeEdge.BOTTOM, -416, (-416, 1117)),
            (RelativeEdge.TOP, -416, (-416, -1440)),
        ]:
            pair = VisualAlignment(laptop(), monitor27(), AlignmentSpec(edge))
            self.assertEqual((pair.offset, pair.positions), (offset, ((0, 0), target)), edge)

    def test_positions_follow_the_reference_origin_and_never_move_it(self):
        pair = VisualAlignment(laptop(40, 30), monitor27(), AlignmentSpec(RelativeEdge.RIGHT, 0.0, 0.0))
        self.assertEqual(pair.positions, ((40, 30), (40 + 1728, 30)))

    def test_a_primary_target_stays_fixed_and_the_reference_moves_around_it(self):
        for edge in RelativeEdge:
            spec = AlignmentSpec(edge)
            regular = VisualAlignment(laptop(), monitor27(), spec)
            reversed_ = VisualAlignment(laptop(-1728, 323), primary_monitor27(), spec)
            reference, target = reversed_.positions
            self.assertEqual(target, (0, 0), edge)
            self.assertEqual(reference, (-regular.positions[1][0], -regular.positions[1][1]), edge)
            placed = reversed_.reference.moved_to(reference)
            self.assertTrue(VisualAlignment(placed, reversed_.target, spec).matches_layout, edge)

    def test_matches_layout_only_when_target_is_where_the_spec_puts_it(self):
        spec = AlignmentSpec(RelativeEdge.RIGHT)
        placed = monitor27().moved_to((1728, -162))
        self.assertTrue(VisualAlignment(laptop(), placed, spec).matches_layout)
        self.assertFalse(VisualAlignment(laptop(), placed.moved_to((1728, -161)), spec).matches_layout)
        self.assertFalse(VisualAlignment(laptop(1, 0), placed, spec).matches_layout)


if __name__ == "__main__":
    unittest.main()
