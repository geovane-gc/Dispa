import json
import subprocess
import unittest
from pathlib import Path

from dispa.core.errors import BackendError
from dispa.hyprland import Hyprland, parse_monitors

FIXTURE = Path(__file__).parent / "fixtures" / "hyprctl_monitors.json"


def monitors():
    return json.loads(FIXTURE.read_text())


class Recorder:
    """Stands in for subprocess.run and records each command."""

    def __init__(self, stdout="", returncode=0, stderr="", error=None):
        self.calls, self.stdout, self.returncode, self.stderr, self.error = [], stdout, returncode, stderr, error

    def __call__(self, command, **_):
        self.calls.append(list(command))
        if self.error:
            raise self.error
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, self.stderr)


class ParseMonitorsTests(unittest.TestCase):
    def test_rotated_ultrawide_and_regular_monitor_from_a_real_capture(self):
        hdmi, dp = parse_monitors(FIXTURE.read_text())
        # 2560x1080 turned a quarter (transform 1) is 1080 wide and 2560 tall.
        self.assertEqual((hdmi.name, hdmi.x, hdmi.y, hdmi.width, hdmi.height), ("HDMI-A-1", 0, 0, 1080, 2560))
        self.assertEqual((hdmi.label, hdmi.identity, hdmi.transform, hdmi.is_builtin),
                         ("LG ULTRAWIDE", "LG Electronics LG ULTRAWIDE 0x00010196", 1, False))
        self.assertEqual(hdmi.physical_mm, (340, 800))
        self.assertEqual((dp.name, dp.x, dp.y, dp.width, dp.height), ("DP-1", 1080, 1060, 1920, 1080))
        self.assertEqual((dp.label, dp.identity, dp.transform, dp.physical_mm),
                         ("25G64", "Technical Concepts Ltd 25G64 2L519AA007467", 0, (540, 310)))

    def test_built_in_panel_is_a_laptop_and_scaled_to_logical_size(self):
        raw = monitors()
        raw[0].update(name="eDP-1", width=2256, height=1504, scale=1.5, transform=0)
        panel = parse_monitors(json.dumps(raw))[0]
        self.assertEqual((panel.is_builtin, panel.label, panel.width, panel.height), (True, "Laptop", 1504, 1003))

    def test_all_built_in_connector_families_are_recognised(self):
        for name, builtin in [("eDP-2", True), ("LVDS-1", True), ("DSI-1", True), ("DP-3", False), ("HDMI-A-2", False)]:
            raw = monitors()[:1]
            raw[0]["name"] = name
            self.assertEqual(parse_monitors(json.dumps(raw))[0].is_builtin, builtin, name)

    def test_disabled_and_mirrored_monitors_are_skipped(self):
        raw = monitors()
        raw[0]["disabled"] = True
        self.assertEqual([d.name for d in parse_monitors(json.dumps(raw))], ["DP-1"])
        raw[0]["disabled"] = False
        raw[1]["mirrorOf"] = "HDMI-A-1"
        self.assertEqual([d.name for d in parse_monitors(json.dumps(raw))], ["HDMI-A-1"])

    def test_garbage_is_a_backend_error(self):
        with self.assertRaises(BackendError):
            parse_monitors("not json")


class HyprlandCommandTests(unittest.TestCase):
    def test_displays_runs_hyprctl_monitors_json(self):
        run = Recorder(stdout=FIXTURE.read_text())
        self.assertEqual([d.name for d in Hyprland(run).displays()], ["HDMI-A-1", "DP-1"])
        self.assertEqual(run.calls, [["hyprctl", "monitors", "-j"]])

    def test_cursor_position_parses_hyprctl_output(self):
        self.assertEqual(Hyprland(Recorder(stdout="2403, 1828\n")).cursor_position(), (2403, 1828))
        with self.assertRaises(BackendError):
            Hyprland(Recorder(stdout="nope")).cursor_position()

    def test_move_cursor_dispatches_lua(self):
        run = Recorder()
        Hyprland(run).move_cursor(540.0, 1280.5)
        self.assertEqual(run.calls, [["hyprctl", "dispatch", "hl.dsp.cursor.move({ x = 540, y = 1281 })"]])

    def test_apply_uses_the_omarchy_command_when_present(self):
        run = Recorder()
        Hyprland(run, which=lambda name: "/usr/bin/" + name).apply_origins({"DP-1": (1080, -20), "eDP-1": (0, 0)})
        self.assertEqual(run.calls, [["omarchy-hyprland-monitor-layout", "DP-1=1080x-20", "eDP-1=0x0"]])

    def test_apply_falls_back_to_one_hyprctl_eval(self):
        run = Recorder()
        Hyprland(run, which=lambda name: None).apply_origins({"DP-1": (1080, -20), "eDP-1": (0, 0)})
        self.assertEqual(run.calls, [["hyprctl", "eval",
                                      'hl.monitor({ output = "DP-1", position = "1080x-20" }) '
                                      'hl.monitor({ output = "eDP-1", position = "0x0" })']])

    def test_connector_names_that_could_inject_lua_are_refused_before_any_command(self):
        for hostile in ['DP-1"}) os.execute("x") --', "", "DP 1"]:
            for which in (lambda name: "/bin/x", lambda name: None):
                run = Recorder()
                with self.assertRaises(BackendError):
                    Hyprland(run, which=which).apply_origins({hostile: (0, 0)})
                self.assertEqual(run.calls, [])

    def test_failures_become_backend_errors_with_the_reason(self):
        with self.assertRaisesRegex(BackendError, "no such monitor"):
            Hyprland(Recorder(returncode=1, stderr="no such monitor\n"), which=lambda n: "x").apply_origins({"A": (0, 0)})
        with self.assertRaises(BackendError):
            Hyprland(Recorder(error=FileNotFoundError("hyprctl"))).displays()


if __name__ == "__main__":
    unittest.main()
