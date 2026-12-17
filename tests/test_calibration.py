import unittest
from dataclasses import replace

from dispa.core.alignment import VisualAlignment
from dispa.core.calibration import CORNER, OUTSIDE, EdgeCalibration, Hit
from dispa.core.models import AlignmentSpec, RelativeEdge

from .support import display, laptop, monitor27

WIDTH, HEIGHT = 2560, 1440


def reference_and_target():
    return laptop(), display("DP-1", -2560, 0, 2560, 1440)


class EdgeCalibrationTests(unittest.TestCase):
    def test_each_target_edge_selects_opposite_direction_and_correct_axis(self):
        session = EdgeCalibration(WIDTH, HEIGHT)
        for point, edge in [((40, 360), RelativeEdge.RIGHT), ((2550, 360), RelativeEdge.LEFT),
                            ((640, 10), RelativeEdge.BOTTOM), ((640, 1430), RelativeEdge.TOP)]:
            session.hover(point)
            self.assertEqual(session.hit, Hit("edge", AlignmentSpec(edge, 0.5, 0.25)))

    def test_corners_center_and_out_of_screen_cannot_commit(self):
        session = EdgeCalibration(WIDTH, HEIGHT)
        for x in (0.0, 2559):
            for y in (0.0, 1439):
                session.hover((x, y))
                self.assertEqual(session.hit, CORNER)
        for point in [(1280, 720), (-1, 400), (200, float("nan")), None]:
            session.hover(point)
            self.assertEqual(session.hit, OUTSIDE)

    def test_noncentral_reference_and_scale_independent_restore(self):
        session = EdgeCalibration(WIDTH, HEIGHT)
        session.hover((10, 1080))
        session.move_reference(-5)
        chosen = session.hit.spec
        self.assertEqual(chosen.reference_anchor, 0.25)
        session.move_reference(100)
        self.assertEqual(session.reference_anchor, 0.95)
        session.move_reference(-100)
        self.assertEqual(session.reference_anchor, 0.05)

        saved = AlignmentSpec.from_dict(chosen.to_dict())
        a, b = reference_and_target()
        b = display("DP-1", -2560, 0, 1920, 1080)
        self.assertTrue(EdgeCalibration.can_apply(saved, a, b))
        pair = VisualAlignment(a, b, saved)
        self.assertEqual(pair.positions[1], (1728, -531))
        b = b.moved_to(pair.positions[1])
        self.assertTrue(VisualAlignment(a, b, saved).matches_layout)
        # The chosen points meet using only the integer display origins.
        self.assertAlmostEqual(a.y + saved.reference_anchor * a.height,
                               b.y + saved.target_anchor * b.height, delta=0.5)

    def test_only_valid_click_commits_and_down_position_is_preserved(self):
        session = EdgeCalibration(WIDTH, HEIGHT)
        start = (26, 720)
        self.assertFalse(session.release(start))
        session.press(start)
        self.assertTrue(session.release((27, 722)))
        self.assertEqual(session.hit, Hit("edge", AlignmentSpec(RelativeEdge.RIGHT)))
        self.assertFalse(session.release(start))
        for invalid in (None, (28, 753), (25, 32)):
            session.press(start)
            session.hover(invalid)
            self.assertFalse(session.release(start))
        session.press((95, 97))
        self.assertFalse(session.release((97, 95)))
        session.press(start)
        session.move_reference(2)
        self.assertFalse(session.release(start))
        session.center_reference()
        self.assertEqual(session.reference_anchor, 0.5)

    def test_short_shared_edge_is_refused(self):
        a, b = reference_and_target()
        self.assertTrue(EdgeCalibration.can_apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 1100 / 1440), a, b))
        self.assertFalse(EdgeCalibration.can_apply(AlignmentSpec(RelativeEdge.LEFT, 0.01, 0.99), a, b))

    def test_a_primary_target_does_not_move_and_a_short_seam_is_not_clamped(self):
        a, b = laptop(2560, 0), display("DP-1", 0, 0, 2560, 1440, primary=True)
        chosen = AlignmentSpec(RelativeEdge.RIGHT, 0.5, 1100 / 1440)
        self.assertTrue(EdgeCalibration.can_apply(chosen, a, b))
        pair = VisualAlignment(a, b, chosen)
        self.assertEqual(pair.positions, ((-1728, 542), (0, 0)))
        unsafe = AlignmentSpec(RelativeEdge.LEFT, 0.01, 0.99)
        self.assertFalse(EdgeCalibration.can_apply(unsafe, a, b))

    def test_two_primary_displays_cannot_be_aligned(self):
        a, b = reference_and_target()
        a, b = replace(a, is_primary=True), replace(b, is_primary=True)
        self.assertFalse(EdgeCalibration.can_apply(AlignmentSpec(RelativeEdge.RIGHT), a, b))

    def test_a_display_cannot_be_aligned_with_itself(self):
        a = laptop()
        self.assertFalse(EdgeCalibration.can_apply(AlignmentSpec(RelativeEdge.RIGHT), a, a.moved_to((5, 5))))


if __name__ == "__main__":
    unittest.main()
