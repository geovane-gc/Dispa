import tempfile
import unittest
from pathlib import Path

from dispa.core.errors import BackendError
from dispa.core.models import AlignmentSpec, RelativeEdge
from dispa.model import UNDO_LIMIT, AppModel

from .support import display, laptop, monitor27


class FakeCompositor:
    """Keeps monitor origins like Hyprland does. `honest=False` ignores moves (a compositor that disagrees)."""

    name = "Hyprland"

    def __init__(self, *displays):
        self.live = list(displays)
        self.applied = []
        self.honest = True
        self.broken = False

    def displays(self):
        return list(self.live)

    def apply_origins(self, origins):
        if self.broken:
            raise BackendError("hyprctl failed: boom")
        self.applied.append(dict(origins))
        if self.honest:
            self.live = [d.moved_to(origins[d.name]) if d.name in origins else d for d in self.live]


class FakeOverlay:
    def __init__(self, shows=True):
        self.shows, self.closed = shows, []

    def show(self):
        return self.shows

    def close(self, restore_pointer=True):
        self.closed.append(restore_pointer)


class ModelTestCase(unittest.TestCase):
    def build(self, *displays):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.compositor = FakeCompositor(*displays)
        self.model = AppModel(self.compositor, Path(directory.name) / "layouts.json")
        self.model.overlay = self.overlay = FakeOverlay()
        self.model.refresh()
        return self.model


class ReferenceSelectionTests(ModelTestCase):
    def test_the_only_built_in_panel_is_the_reference_and_cannot_be_swapped(self):
        model = self.build(monitor27(), laptop())
        self.assertEqual((model.reference_display.name, model.target_display.name), ("eDP-1", "DP-1"))
        self.assertFalse(model.can_swap)
        model.swap()
        self.assertEqual(model.reference_display.name, "eDP-1")

    def test_without_a_built_in_panel_the_first_is_the_reference_and_swap_flips_it(self):
        model = self.build(display("HDMI-A-1", 0, 0, 1080, 2560), display("DP-1", 1080, 1060, 1920, 1080))
        self.assertEqual((model.reference_display.name, model.target_display.name), ("HDMI-A-1", "DP-1"))
        self.assertTrue(model.can_swap)
        model.swap()
        self.assertEqual((model.reference_display.name, model.target_display.name), ("DP-1", "HDMI-A-1"))

    def test_swap_gives_each_direction_its_own_saved_layouts(self):
        model = self.build(display("HDMI-A-1", 0, 0, 1080, 2560), display("DP-1", 1080, 0, 1920, 1080))
        model.save()
        self.assertEqual(model.memory.layouts.keys(), {RelativeEdge.LEFT})
        model.swap()
        self.assertEqual(model.memory.layouts, {})
        model.swap()
        self.assertEqual(model.memory.layouts.keys(), {RelativeEdge.LEFT})

    def test_wrong_number_of_displays_disables_everything(self):
        model = self.build(laptop())
        self.assertIsNone(model.memory)
        self.assertIsNone(model.current)
        model.start()
        self.assertIsNone(model.calibration)
        self.assertFalse(model.can_swap)


class ApplyTests(ModelTestCase):
    def aligned_model(self):
        return self.build(display("HDMI-A-1", 0, 0, 1080, 2560), display("DP-1", 1080, 1060, 1920, 1080))

    def test_applying_moves_only_the_target_and_records_one_undo_step(self):
        model = self.aligned_model()
        spec = AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5)
        model._apply(spec)
        self.assertEqual(self.compositor.applied, [{"DP-1": (1080, 1280 - 540)}])
        self.assertEqual(model.target_display.origin, (1080, 740))
        self.assertEqual(model.reference_display.origin, (0, 0))
        self.assertEqual(model.undo_stack, [{"HDMI-A-1": (0, 0), "DP-1": (1080, 1060)}])
        self.assertEqual(model.status, "Aligned · HDMI-A-1 on the left")
        self.assertIsNone(model.error)

    def test_a_primary_target_stays_put_and_the_reference_moves(self):
        model = self.build(laptop(-1728, 323), display("DP-1", 0, 0, 2560, 1440, primary=True))
        model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        self.assertEqual(self.compositor.applied, [{"eDP-1": (-1728, 721 - 559)}])
        self.assertEqual((model.reference_display.origin, model.target_display.origin), ((-1728, 162), (0, 0)))
        self.assertEqual(model.undo_stack, [{"eDP-1": (-1728, 323), "DP-1": (0, 0)}])
        self.assertEqual(model.status, "Aligned · Laptop on the left")
        self.assertIsNone(model.error)
        model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        self.assertEqual(len(self.compositor.applied), 1)

    def test_a_compositor_that_disagrees_is_reported(self):
        model = self.aligned_model()
        self.compositor.honest = False
        model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        self.assertEqual(model.error, "Hyprland applied a different layout. Try again.")
        self.assertNotEqual(model.status, "Aligned")

    def test_backend_failure_is_shown_and_not_remembered_for_undo(self):
        model = self.aligned_model()
        self.compositor.broken = True
        model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        self.assertEqual(model.error, "hyprctl failed: boom")
        self.assertEqual(model.undo_stack, [])

    def test_too_short_a_shared_edge_is_refused_without_touching_the_desktop(self):
        model = self.aligned_model()
        model._apply(AlignmentSpec(RelativeEdge.LEFT, 0.01, 0.99))
        self.assertEqual(model.error, "Too little overlap. Move the guide and try again.")
        self.assertEqual(self.compositor.applied, [])

    def test_undo_restores_both_origins_and_pops(self):
        model = self.aligned_model()
        model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        model.undo()
        self.assertEqual([d.origin for d in model.displays], [(0, 0), (1080, 1060)])
        self.assertEqual((model.can_undo, model.status), (False, "Previous layout restored."))
        model.undo()
        self.assertEqual(len(self.compositor.applied), 2)

    def test_undo_refuses_when_the_displays_changed(self):
        model = self.aligned_model()
        model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.5))
        model.undo_stack = [{"HDMI-A-1": (0, 0), "DP-9": (1, 1)}]
        model.undo()
        self.assertEqual(model.error, "Displays changed. The previous layout could not be restored.")
        self.assertEqual(len(self.compositor.applied), 1)
        self.assertTrue(model.can_undo)

    def test_undo_history_is_bounded(self):
        model = self.aligned_model()
        for i in range(UNDO_LIMIT + 5):
            model._apply(AlignmentSpec(RelativeEdge.RIGHT, 0.5, 0.4 + (i % 2) * 0.1))
        self.assertEqual(len(model.undo_stack), UNDO_LIMIT)


class SaveRestoreTests(ModelTestCase):
    def test_save_needs_the_displays_to_be_aligned_and_restore_applies_the_saved_layout(self):
        model = self.build(laptop(), monitor27(1728, -162))
        model.save()
        self.assertEqual(model.status, "Saved · Laptop on the left")
        slot = RelativeEdge.LEFT
        self.assertEqual(model.memory.layouts[slot].edge, RelativeEdge.RIGHT)

        self.compositor.live = [laptop(), monitor27(1728, 0)]
        model.refresh()
        model.restore(slot)
        self.assertEqual(model.target_display.origin, (1728, -162))
        self.assertEqual(model.status, "Aligned · Laptop on the left")

    def test_save_refuses_an_arrangement_the_crosshair_did_not_produce(self):
        model = self.build(laptop(), monitor27(1728 + 500, 0))
        model.save()
        self.assertEqual(model.error, "Align the displays with the crosshair first.")
        self.assertEqual(model.memory.layouts, {})

    def test_the_reference_above_the_target_cannot_be_saved(self):
        model = self.build(laptop(), monitor27(0, 1117))
        self.assertEqual(model.current.reference_position, RelativeEdge.TOP)
        model.save()
        self.assertEqual(model.memory.layouts, {})
        self.assertIsNone(model.error)


class OverlayFlowTests(ModelTestCase):
    def test_start_opens_the_overlay_and_a_changed_layout_cancels_it(self):
        model = self.build(laptop(), monitor27())
        model.start()
        self.assertEqual((model.calibration.width, model.calibration.height), (2560, 1440))
        self.compositor.live = [laptop(), monitor27(1728, 10)]
        model.refresh()
        self.assertIsNone(model.calibration)
        self.assertEqual(self.overlay.closed, [True])
        self.assertEqual(model.error, "Displays changed. Start alignment again.")

    def test_overlay_failure_cancels_with_a_message(self):
        model = self.build(laptop(), monitor27())
        self.overlay.shows = False
        model.start()
        self.assertIsNone(model.calibration)
        self.assertEqual(model.error, "Could not start alignment. Check the display connection.")

    def test_confirming_a_click_applies_and_closes_without_restoring_the_pointer(self):
        model = self.build(laptop(), monitor27())
        model.start()
        model.calibration.hover((10, 720))
        model.confirm_and_close_overlay()
        self.assertIsNone(model.calibration)
        self.assertEqual(self.overlay.closed, [False])
        self.assertEqual(model.target_display.origin, (1728, -162))

    def test_confirm_without_an_edge_under_the_pointer_does_nothing(self):
        model = self.build(laptop(), monitor27())
        model.start()
        model.calibration.hover((1280, 720))
        model.confirm_and_close_overlay()
        self.assertIsNotNone(model.calibration)
        self.assertEqual(self.compositor.applied, [])


if __name__ == "__main__":
    unittest.main()
