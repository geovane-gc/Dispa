import json
import tempfile
import unittest
from pathlib import Path

from dispa.core.alignment import VisualAlignment
from dispa.core.calibration import EdgeCalibration
from dispa.core.memory import SLOTS, LayoutMemory, default_path, pair_key
from dispa.core.models import AlignmentSpec, RelativeEdge
from unittest import mock

from .support import display, laptop, monitor27


class LayoutMemoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "dispa" / "layouts.json"

    def test_reconnect_and_replace_one_slot(self):
        memory = LayoutMemory("A", self.path)
        self.assertEqual(SLOTS, (RelativeEdge.LEFT, RelativeEdge.BOTTOM, RelativeEdge.RIGHT))
        for edge in RelativeEdge:
            memory.save(AlignmentSpec(edge, 0.5, 0.4))
        replacement = AlignmentSpec(RelativeEdge.TOP, 0.7, 0.3)
        memory.save(replacement)

        loaded = LayoutMemory("A", self.path).layouts
        self.assertEqual(len(loaded), 3)
        self.assertEqual(loaded[RelativeEdge.BOTTOM], replacement)
        self.assertNotIn(RelativeEdge.TOP, loaded)
        self.assertEqual(LayoutMemory("B", self.path).layouts, {})

        reference = display("eDP-1", 0, 0, 1440, 932, builtin=True)
        target = display("DP-1", 0, 0, 2560, 1440)
        for slot in SLOTS:
            saved = loaded[slot]
            self.assertEqual(saved.edge, slot.opposite)
            self.assertTrue(EdgeCalibration.can_apply(saved, reference, target))
            ref_origin, target_origin = VisualAlignment(reference, target, saved).positions
            expected = (240, -1440) if slot is RelativeEdge.BOTTOM else (1440 if slot is RelativeEdge.LEFT else -2560, -110)
            self.assertEqual((target_origin[0] - ref_origin[0], target_origin[1] - ref_origin[1]), expected)

    def test_saving_one_pair_keeps_the_others(self):
        LayoutMemory("A", self.path).save(AlignmentSpec(RelativeEdge.RIGHT))
        LayoutMemory("B", self.path).save(AlignmentSpec(RelativeEdge.LEFT))
        self.assertIn(RelativeEdge.LEFT, LayoutMemory("A", self.path).layouts)
        self.assertIn(RelativeEdge.RIGHT, LayoutMemory("B", self.path).layouts)

    def test_unreadable_or_foreign_file_content_is_ignored(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("not json")
        memory = LayoutMemory("A", self.path)
        self.assertEqual(memory.layouts, {})
        memory.save(AlignmentSpec(RelativeEdge.RIGHT))
        self.assertEqual(len(LayoutMemory("A", self.path).layouts), 1)
        self.path.write_text(json.dumps({"A": [{"edge": "nowhere"}, 3]}))
        self.assertEqual(LayoutMemory("A", self.path).layouts, {})

    def test_default_path_follows_xdg_config_home(self):
        with mock.patch.dict("os.environ", {"XDG_CONFIG_HOME": "/xdg"}):
            self.assertEqual(default_path(), Path("/xdg/dispa/layouts.json"))

    def test_pair_key_tells_apart_rotation_and_order(self):
        a, b = laptop(), monitor27()
        self.assertEqual(pair_key(a, b), pair_key(a.moved_to((9, 9)), b))
        self.assertNotEqual(pair_key(a, b), pair_key(b, a))
        from dataclasses import replace
        self.assertNotEqual(pair_key(a, b), pair_key(a, replace(b, transform=1)))


if __name__ == "__main__":
    unittest.main()
