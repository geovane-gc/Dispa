import tempfile
import unittest
from pathlib import Path

try:
    import tkinter as tk
except ImportError:
    tk = None
if tk is not None:
    from dispa.tkui.overlay import OverlayController, blend, caption_lines
    from dispa.tkui.window import MainWindow

from dispa.core.models import RelativeEdge
from dispa.model import AppModel

from .support import display
from .test_model import FakeCompositor


class FakeDesktop(FakeCompositor):
    def __init__(self, *displays):
        super().__init__(*displays)
        self.cursor = (0.0, 0.0)

    def cursor_position(self):
        return self.cursor

    def move_cursor(self, x, y):
        self.cursor = (x, y)


def open_root():
    if tk is None:
        return None
    try:
        root = tk.Tk()
    except tk.TclError:
        return None
    root.withdraw()
    return root


@unittest.skipIf(tk is None, "tkinter is not installed")
class CaptionTests(unittest.TestCase):
    def test_blend_is_the_dimmed_backdrop_under_a_translucent_white(self):
        self.assertEqual(blend(0), "#131313")
        self.assertEqual(blend(1), "#ffffff")


class TkTestCase(unittest.TestCase):
    def setUp(self):
        self.root = open_root()
        if self.root is None:
            self.skipTest("no usable Tk display")
        self.addCleanup(self.root.destroy)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # Small displays side by side near the origin, so the overlays stay out of the way.
        self.desktop = FakeDesktop(display("eDP-1", 0, 0, 400, 300, builtin=True, label="Laptop"),
                                   display("DP-1", 400, 0, 500, 320, label="27 4K"))
        self.model = AppModel(self.desktop, Path(directory.name) / "layouts.json")
        self.model.overlay = self.controller = OverlayController(self.root, self.model)
        self.model.refresh()
        self.window = MainWindow(self.root, self.model)
        self.addCleanup(self.controller.close, False)

    def pump(self):
        self.root.update()


class MainWindowTests(TkTestCase):
    def test_it_shows_the_pair_the_saved_slots_and_the_status(self):
        self.assertEqual(self.window.subtitle.cget("text"), "Laptop  ·  27 4K")
        self.assertEqual(self.window.status.cget("text"), "Laptop on the left")
        captions = {edge: self.window.cards[edge][2].cget("text") for edge in self.window.cards}
        self.assertEqual(captions, {RelativeEdge.LEFT: "Click to save", RelativeEdge.BOTTOM: "Not saved",
                                    RelativeEdge.RIGHT: "Not saved"})
        self.assertFalse(self.window.reference_row.winfo_ismapped() and self.model.can_swap)

    def test_clicking_the_active_card_saves_the_layout(self):
        self.window._on_card(RelativeEdge.LEFT)
        self.assertEqual(self.model.memory.layouts.keys(), {RelativeEdge.LEFT})
        self.assertEqual(self.window.cards[RelativeEdge.LEFT][2].cget("text"), "In use")
        self.assertTrue(str(self.window.status.cget("text")).startswith("Saved"))

    def test_undo_is_off_until_something_was_applied_and_ctrl_z_runs_it(self):
        self.assertIn("disabled", self.window.undo_button.state())
        self.model.undo_stack = [{"eDP-1": (0, 0), "DP-1": (400, 40)}]
        self.model.notify()
        self.assertNotIn("disabled", self.window.undo_button.state())
        self.window._undo_if_enabled()
        self.assertEqual(self.desktop.live[1].origin, (400, 40))

    def test_one_display_disables_align(self):
        self.desktop.live = self.desktop.live[:1]
        self.model.refresh()
        self.assertIn("disabled", self.window.align_button.state())
        self.assertEqual(self.window.subtitle.cget("text"), "Connect two displays in extended mode.")


class OverlayTests(TkTestCase):
    def test_align_opens_one_overlay_per_display_on_its_bounds_and_the_pointer_moves_to_the_target(self):
        self.desktop.cursor = (10.0, 20.0)
        self.window.align_button.invoke()
        self.assertEqual(len(self.controller.windows), 2)
        # The geometry asked for, before any window manager gets to move the window.
        self.assertEqual([window.geometry() for window in self.controller.windows],
                         [f"{d.width}x{d.height}+{d.x}+{d.y}" for d in self.desktop.live])
        for window in self.controller.windows:
            self.assertTrue(window.overrideredirect())
        self.pump()
        self.assertEqual(self.desktop.cursor, (650.0, 160.0))
        self.assertIn("disabled", self.window.align_button.state())

    def test_hover_press_and_release_on_the_target_edge_apply_the_alignment_and_close_the_overlays(self):
        self.model.start()
        self.pump()
        canvas = self.controller.windows[1].canvas
        canvas.event_generate("<Motion>", x=10, y=160)
        self.pump()
        texts = [canvas.itemcget(item, "text") for item in canvas.find_withtag("caption")]
        self.assertIn("← Laptop on the left · Click to confirm", texts)
        canvas.event_generate("<ButtonPress-1>", x=10, y=160)
        canvas.event_generate("<ButtonRelease-1>", x=10, y=160)
        self.pump()
        self.assertIsNone(self.model.calibration)
        self.assertEqual(self.controller.windows, [])
        self.assertEqual(self.desktop.live[1].origin, (400, 150 - 160))
        self.assertEqual(self.desktop.cursor, (650.0, 160.0))  # the pointer stays where the click left it

    def test_arrow_keys_and_the_wheel_move_the_crosshair_and_escape_cancels_and_restores_the_pointer(self):
        self.desktop.cursor = (10.0, 20.0)
        self.model.start()
        self.pump()
        target = self.controller.windows[1]
        target.event_generate("<Key>", keysym="Right")
        target.canvas.event_generate("<Button-5>")
        self.pump()
        self.assertEqual(self.model.calibration.reference_anchor, 0.6)
        target.event_generate("<Key>", keysym="space")
        self.pump()
        self.assertEqual(self.model.calibration.reference_anchor, 0.5)
        target.event_generate("<Key>", keysym="Escape")
        self.pump()
        self.assertIsNone(self.model.calibration)
        self.assertEqual(self.desktop.cursor, (10.0, 20.0))

    def test_changed_displays_cancel_the_overlays(self):
        self.model.start()
        self.pump()
        self.desktop.live = [self.desktop.live[0], self.desktop.live[1].moved_to((400, 20))]
        self.model.refresh()
        self.pump()
        self.assertEqual(self.controller.windows, [])
        self.assertEqual(self.model.error, "Displays changed. Start alignment again.")


class CaptionTextTests(unittest.TestCase):
    @unittest.skipIf(tk is None, "tkinter is not installed")
    def test_the_reference_caption_names_the_display_and_the_anchor(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        model = AppModel(FakeDesktop(display("eDP-1", 0, 0, 400, 300, builtin=True, label="Laptop"),
                                     display("DP-1", 400, 0, 500, 320, label="27 4K")),
                         Path(directory.name) / "layouts.json")
        model.refresh()
        lines = caption_lines(model, True, None, "outside", 0.25)
        self.assertEqual(lines[0], ("title", "Laptop  ·  25%"))
        self.assertEqual(lines[-1][0], "hint")


if __name__ == "__main__":
    unittest.main()
