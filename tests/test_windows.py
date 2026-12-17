import ctypes
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

from dispa import windows
from dispa.core.errors import BackendError
from dispa.core.models import AlignmentSpec, RelativeEdge
from dispa.model import AppModel
from dispa.windows import (CDS_NORESET, CDS_UPDATEREGISTRY, DM_POSITION, ERROR_INSUFFICIENT_BUFFER,
                           OUTPUT_DISPLAYPORT_EMBEDDED, OUTPUT_INTERNAL, OUTPUT_LVDS, OUTPUT_UDI_EMBEDDED,
                           Windows)

HDMI, DISPLAYPORT_EXTERNAL, OTHER = 5, 10, 0xFFFFFFFF


@dataclass
class Monitor:
    """One active path, as Windows would report it."""

    device: str
    friendly: str
    path: str
    technology: int
    x: int
    y: int
    width: int
    height: int
    orientation: int = 0
    source: int = 0  # monitors that share a source are mirrored


class FakeUser32:
    """Answers the user32 calls the backend makes, from a list of monitors, and records the writes."""

    def __init__(self, *monitors):
        self.monitors = list(monitors)
        self.writes = []  # (device, flags, fields, x, y) per ChangeDisplaySettingsExW call
        self.staged = {}
        self.cursor = (0, 0)
        self.insufficient_buffer_first = False
        self.dpi_contexts = []
        self.change_results = {}  # device (or None for the commit) -> result code

    def GetDisplayConfigBufferSizes(self, flags, path_count, mode_count):
        path_count._obj.value, mode_count._obj.value = len(self.monitors), 2 * len(self.monitors)
        return 0

    def QueryDisplayConfig(self, flags, path_count, paths, mode_count, modes, topology):
        if self.insufficient_buffer_first:
            self.insufficient_buffer_first = False
            return ERROR_INSUFFICIENT_BUFFER
        for index, monitor in enumerate(self.monitors):
            path = paths[index]
            path.sourceInfo.adapterId.LowPart, path.sourceInfo.id = 7, monitor.source
            path.targetInfo.adapterId.LowPart, path.targetInfo.id = index, index
        path_count._obj.value = len(self.monitors)
        return 0

    def DisplayConfigGetDeviceInfo(self, request):
        info = request._obj
        header = info.header
        if header.type == windows.DEVICE_INFO_GET_SOURCE_NAME:
            monitor = next(m for m in self.monitors if m.source == header.id)
            info.viewGdiDeviceName = monitor.device
        else:
            monitor = self.monitors[header.id]
            assert header.size == ctypes.sizeof(info)
            info.outputTechnology = monitor.technology
            info.monitorFriendlyDeviceName = monitor.friendly
            info.monitorDevicePath = monitor.path
        return 0

    def EnumDisplaySettingsExW(self, device, index, mode_ref, flags):
        assert index == windows.ENUM_CURRENT_SETTINGS
        monitor = next((m for m in self.monitors if m.device == device), None)
        if monitor is None:
            return 0
        mode = mode_ref._obj
        assert mode.dmSize == ctypes.sizeof(mode)
        mode.dmPositionX, mode.dmPositionY = monitor.x, monitor.y
        mode.dmPelsWidth, mode.dmPelsHeight = monitor.width, monitor.height
        mode.dmDisplayOrientation = monitor.orientation
        return 1

    def ChangeDisplaySettingsExW(self, device, mode_ref, hwnd, flags, lparam):
        mode = mode_ref._obj if mode_ref is not None else None
        self.writes.append((device, flags, mode.dmFields if mode else None,
                            mode.dmPositionX if mode else None, mode.dmPositionY if mode else None))
        result = self.change_results.get(device, 0)
        if result == 0 and device is not None:
            self.staged[device] = (mode.dmPositionX, mode.dmPositionY)
        if result == 0 and device is None:  # the commit applies what was staged
            for monitor in self.monitors:
                monitor.x, monitor.y = self.staged.get(monitor.device, (monitor.x, monitor.y))
        return result

    def GetCursorPos(self, point_ref):
        point_ref._obj.x, point_ref._obj.y = self.cursor
        return 1

    def SetCursorPos(self, x, y):
        self.cursor = (x, y)
        return 1

    def SetProcessDpiAwarenessContext(self, context):
        self.dpi_contexts.append(context.value)
        return 1


def laptop(x=0, y=0, device=r"\\.\DISPLAY1"):
    return Monitor(device, "Generic PnP Monitor", r"\\?\DISPLAY#LAPTOP#1", OUTPUT_INTERNAL, x, y, 1728, 1117,
                   source=0)


def external(x=1728, y=0, device=r"\\.\DISPLAY2"):
    return Monitor(device, "DELL U2723QE", r"\\?\DISPLAY#DELA1B2#2", HDMI, x, y, 2560, 1440, source=1)


class ReadDisplaysTests(unittest.TestCase):
    def test_paths_are_joined_to_gdi_positions_sizes_and_monitor_identity(self):
        rotated = external(1728, 0)
        rotated.orientation, rotated.width, rotated.height = 1, 1440, 2560
        panel, screen = Windows(FakeUser32(rotated, laptop())).displays()
        self.assertEqual((panel.name, panel.label, panel.identity, panel.is_builtin, panel.is_primary),
                         (r"\\.\DISPLAY1", "Laptop", r"\\?\DISPLAY#LAPTOP#1", True, True))
        self.assertEqual((panel.x, panel.y, panel.width, panel.height, panel.transform), (0, 0, 1728, 1117, 0))
        self.assertEqual((screen.name, screen.label, screen.identity, screen.is_builtin, screen.is_primary),
                         (r"\\.\DISPLAY2", "DELL U2723QE", r"\\?\DISPLAY#DELA1B2#2", False, False))
        self.assertEqual((screen.x, screen.y, screen.width, screen.height, screen.transform),
                         (1728, 0, 1440, 2560, 1))

    def test_the_primary_comes_first_whatever_the_path_order(self):
        screen = external(0, 0)
        names = [d.name for d in Windows(FakeUser32(laptop(-1728, 323), screen)).displays()]
        self.assertEqual(names, [r"\\.\DISPLAY2", r"\\.\DISPLAY1"])

    def test_every_embedded_output_technology_is_built_in(self):
        for technology, builtin in [(OUTPUT_INTERNAL, True), (OUTPUT_DISPLAYPORT_EMBEDDED, True),
                                    (OUTPUT_UDI_EMBEDDED, True), (OUTPUT_LVDS, True),
                                    (HDMI, False), (DISPLAYPORT_EXTERNAL, False), (OTHER, False)]:
            monitor = external(0, 0)
            monitor.technology = technology
            self.assertEqual(Windows(FakeUser32(monitor)).displays()[0].is_builtin, builtin, technology)

    def test_mirrored_paths_are_skipped(self):
        mirrored = external(0, 0)
        mirrored.source = 0
        self.assertEqual(Windows(FakeUser32(laptop(), mirrored, external(1728, 0, r"\\.\DISPLAY3"))).displays()[0].name,
                         r"\\.\DISPLAY3")
        self.assertEqual(len(Windows(FakeUser32(laptop(), mirrored)).displays()), 0)

    def test_a_monitor_without_a_friendly_name_is_labelled_by_its_device(self):
        monitor = external(0, 0)
        monitor.friendly = ""
        self.assertEqual(Windows(FakeUser32(monitor)).displays()[0].label, r"\\.\DISPLAY2")

    def test_a_topology_that_grows_while_reading_is_read_again(self):
        user32 = FakeUser32(laptop(), external())
        user32.insufficient_buffer_first = True
        self.assertEqual(len(Windows(user32).displays()), 2)

    def test_a_failing_call_is_a_backend_error(self):
        user32 = FakeUser32(laptop())
        user32.GetDisplayConfigBufferSizes = lambda *_: 87
        with self.assertRaisesRegex(BackendError, "error 87"):
            Windows(user32).displays()


class ApplyOriginsTests(unittest.TestCase):
    def test_each_moved_display_is_staged_with_the_registry_flags_then_one_commit(self):
        user32 = FakeUser32(laptop(), external(1728, 0))
        Windows(user32).apply_origins({r"\\.\DISPLAY2": (1728, -162)})
        flags = CDS_UPDATEREGISTRY | CDS_NORESET
        self.assertEqual(user32.writes, [(r"\\.\DISPLAY2", flags, DM_POSITION, 1728, -162), (None, 0, None, None, None)])
        self.assertEqual([(d.x, d.y) for d in Windows(user32).displays()], [(0, 0), (1728, -162)])

    def test_displays_that_do_not_move_are_left_alone_so_an_undo_snapshot_applies_cleanly(self):
        user32 = FakeUser32(laptop(), external(1728, -162))
        Windows(user32).apply_origins({r"\\.\DISPLAY1": (0, 0), r"\\.\DISPLAY2": (1728, 0)})
        self.assertEqual([write[0] for write in user32.writes], [r"\\.\DISPLAY2", None])

    def test_nothing_is_written_when_nothing_moves(self):
        user32 = FakeUser32(laptop(), external())
        Windows(user32).apply_origins({r"\\.\DISPLAY2": (1728, 0)})
        self.assertEqual(user32.writes, [(None, 0, None, None, None)])

    def test_the_primary_display_cannot_leave_the_origin(self):
        user32 = FakeUser32(laptop(), external())
        with self.assertRaisesRegex(BackendError, "primary display at 0,0"):
            Windows(user32).apply_origins({r"\\.\DISPLAY1": (-5, 0), r"\\.\DISPLAY2": (1000, 0)})
        self.assertEqual(user32.writes, [])

    def test_an_unknown_display_is_refused(self):
        user32 = FakeUser32(laptop(), external())
        with self.assertRaisesRegex(BackendError, "Unknown display"):
            Windows(user32).apply_origins({r"\\.\DISPLAY9": (1, 1)})
        self.assertEqual(user32.writes, [])

    def test_a_refused_stage_puts_back_what_was_staged_and_never_commits(self):
        user32 = FakeUser32(laptop(-1728, 323), external(0, 0), external(2560, 0, r"\\.\DISPLAY3"))
        user32.monitors[2].source = 2
        user32.change_results[r"\\.\DISPLAY3"] = -2  # DISP_CHANGE_BADMODE
        with self.assertRaisesRegex(BackendError, "refused to move"):
            Windows(user32).apply_origins({r"\\.\DISPLAY1": (-1728, 400), r"\\.\DISPLAY3": (2560, 100)})
        self.assertEqual([write[0] for write in user32.writes], [r"\\.\DISPLAY1", r"\\.\DISPLAY3", r"\\.\DISPLAY1"])
        self.assertEqual(user32.writes[-1][3:], (-1728, 323))
        self.assertNotIn(None, [write[0] for write in user32.writes])

    def test_a_failed_commit_is_an_error_and_puts_the_staged_position_back(self):
        user32 = FakeUser32(laptop(), external(1728, 0))
        user32.change_results[None] = 1  # DISP_CHANGE_RESTART
        with self.assertRaisesRegex(BackendError, "could not apply"):
            Windows(user32).apply_origins({r"\\.\DISPLAY2": (1728, -162)})
        self.assertEqual(user32.writes[-1][3:], (1728, 0))


class PointerAndDpiTests(unittest.TestCase):
    def test_the_pointer_is_read_and_moved_in_desktop_pixels(self):
        user32 = FakeUser32(laptop())
        backend = Windows(user32)
        backend.move_cursor(-1727.5, 100.4)
        self.assertEqual(user32.cursor, (-1728, 100))
        self.assertEqual(backend.cursor_position(), (-1728.0, 100.0))

    def test_the_process_asks_for_per_monitor_v2_dpi_awareness(self):
        user32 = FakeUser32()
        windows.enable_dpi_awareness(user32)
        self.assertEqual(user32.dpi_contexts, [ctypes.c_void_p(-4).value])  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2

    @unittest.skipIf(sys.platform == "win32", "windll exists on Windows")
    def test_loading_user32_off_windows_is_a_backend_error(self):
        with self.assertRaises(BackendError):
            windows.load_user32()

    @unittest.skipUnless(sys.platform == "win32", "the wide-character layout is the Windows one")
    def test_structures_have_the_sizes_the_api_expects(self):
        sizes = {windows.PathInfo: 72, windows.ModeInfo: 64, windows.SourceDeviceName: 84,
                 windows.TargetDeviceName: 420, windows.DevMode: 220}
        for structure, size in sizes.items():
            self.assertEqual(ctypes.sizeof(structure), size, structure.__name__)


class AlignThroughTheModelTests(unittest.TestCase):
    def test_aligning_a_primary_external_moves_the_laptop_around_it(self):
        user32 = FakeUser32(laptop(-1728, 323), external(0, 0))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        model = AppModel(Windows(user32), Path(directory.name) / "layouts.json")
        model.overlay = mock.Mock(show=mock.Mock(return_value=True))
        model.refresh()
        self.assertEqual((model.reference_display.name, model.target_display.is_primary),
                         (r"\\.\DISPLAY1", True))

        model.start()
        model.calibration.hover((10, 720))  # the target's left edge, mid height: the laptop sits on its left
        model.confirm_and_close_overlay()

        self.assertIsNone(model.error)
        self.assertEqual([write[0] for write in user32.writes], [r"\\.\DISPLAY1", None])
        self.assertEqual({d.name: d.origin for d in model.displays}, {r"\\.\DISPLAY1": (-1728, 162), r"\\.\DISPLAY2": (0, 0)})
        self.assertEqual(model.status, "Aligned · Laptop on the left")


if __name__ == "__main__":
    unittest.main()
