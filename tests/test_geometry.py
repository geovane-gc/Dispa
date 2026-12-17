import unittest

from dispa.core.geometry import compute_origin, infer_spec
from dispa.core.models import AlignmentSpec, RelativeEdge, round_half_away

from .support import laptop, monitor27


def shared_seam(reference, origin, target, edge):
    """Length of the border the two displays share along the touching axis."""
    if edge.is_horizontal_arrangement:
        return min(reference.y + reference.height, origin[1] + target.height) - max(reference.y, origin[1])
    return min(reference.x + reference.width, origin[0] + target.width) - max(reference.x, origin[0])


class ComputeOriginTests(unittest.TestCase):
    def test_right_edge_center_alignment(self):
        origin = compute_origin(laptop(), monitor27(), AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        # Reference midY is 558.5 and half the target is 720: -161.5 rounds away from zero.
        self.assertEqual(origin, (1728, -162))

    def test_left_edge_bottom_aligned(self):
        origin = compute_origin(laptop(), monitor27(), AlignmentSpec(RelativeEdge.LEFT, 1.0, 1.0))
        self.assertEqual(origin, (-2560, 1117 - 1440))

    def test_top_edge_center_aligned(self):
        origin = compute_origin(laptop(), monitor27(), AlignmentSpec(RelativeEdge.TOP, 0.5, 0.5))
        self.assertEqual(origin, (864 - 1280, -1440))

    def test_bottom_edge_left_aligned(self):
        origin = compute_origin(laptop(), monitor27(), AlignmentSpec(RelativeEdge.BOTTOM, 0.0, 0.0))
        self.assertEqual(origin, (0, 1117))

    def test_extreme_anchor_still_preserves_minimum_shared_border(self):
        # Reference anchor at the very top and target anchor at the very bottom would detach the displays.
        spec = AlignmentSpec(RelativeEdge.RIGHT, 0.0, 1.0)
        origin = compute_origin(laptop(), monitor27(), spec, min_shared_edge_points=64)
        self.assertGreaterEqual(shared_seam(laptop(), origin, monitor27(), RelativeEdge.RIGHT), 63.5)

    def test_origin_follows_a_reference_that_is_not_at_zero(self):
        origin = compute_origin(laptop(100, 50), monitor27(), AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        self.assertEqual(origin, (100 + 1728, -112))


class RoundingTests(unittest.TestCase):
    def test_halves_round_away_from_zero(self):
        self.assertEqual([round_half_away(v) for v in (0.5, 1.5, 2.5, -0.5, -2.5, 2.4, -2.6)],
                         [1, 2, 3, -1, -3, 2, -3])


class AlignmentSpecTests(unittest.TestCase):
    def test_anchors_are_clamped_to_the_unit_range(self):
        spec = AlignmentSpec(RelativeEdge.LEFT, -3.0, 7.0)
        self.assertEqual((spec.reference_anchor, spec.target_anchor), (0.0, 1.0))

    def test_dict_round_trip(self):
        spec = AlignmentSpec(RelativeEdge.TOP, 0.25, 0.75)
        self.assertEqual(AlignmentSpec.from_dict(spec.to_dict()), spec)


class InferSpecTests(unittest.TestCase):
    def test_round_trip(self):
        for edge in RelativeEdge:
            input_spec = AlignmentSpec(edge, 0.4, 0.6)
            origin = compute_origin(laptop(), monitor27(), input_spec)
            placed = monitor27().moved_to(origin)

            inferred = infer_spec(laptop(), placed)
            self.assertEqual(inferred.edge, edge)

            # Re-applying the inferred spec must yield the same origin.
            recomputed = compute_origin(laptop(), monitor27(), inferred)
            self.assertAlmostEqual(recomputed[0], origin[0], delta=1)
            self.assertAlmostEqual(recomputed[1], origin[1], delta=1)


if __name__ == "__main__":
    unittest.main()
