"""Hyprland backend: the only module that talks to the compositor."""

import json
import re
import shutil
import subprocess
from typing import Callable, Mapping

from .core.errors import BackendError
from .core.models import Display, round_half_away

BUILTIN_PREFIXES = ("eDP", "LVDS", "DSI")
LAYOUT_COMMAND = "omarchy-hyprland-monitor-layout"
CONNECTOR = re.compile(r"^[A-Za-z0-9._-]+$")
CURSOR_POSITION = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def parse_monitors(payload: str) -> list[Display]:
    """Parse `hyprctl monitors -j`, skipping disabled and mirrored monitors."""
    try:
        monitors = json.loads(payload)
    except ValueError as error:
        raise BackendError(f"Could not read the display list: {error}") from error
    displays = []
    for m in monitors:
        if m.get("disabled") or m.get("mirrorOf", "none") != "none":
            continue
        name = m["name"]
        scale = m.get("scale") or 1
        transform = m.get("transform", 0)
        width, height = round_half_away(m["width"] / scale), round_half_away(m["height"] / scale)
        physical = (m.get("physicalWidth", 0), m.get("physicalHeight", 0))
        if transform % 2 == 1:
            width, height = height, width
            physical = (physical[1], physical[0])
        is_builtin = name.startswith(BUILTIN_PREFIXES)
        model = m.get("model") or m.get("description") or name
        displays.append(Display(
            name=name,
            label="Laptop" if is_builtin else model,
            identity=" ".join(filter(None, (m.get("make"), m.get("model"), m.get("serial")))) or name,
            is_builtin=is_builtin,
            x=m["x"], y=m["y"], width=width, height=height,
            physical_mm=physical, scale=scale, transform=transform,
        ))
    return displays


class Hyprland:
    name = "Hyprland"

    def __init__(self, run: Callable = subprocess.run, which: Callable = shutil.which) -> None:
        self._run = run
        self._which = which

    def _call(self, *command: str) -> str:
        try:
            result = self._run(command, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as error:
            raise BackendError(f"Could not run {command[0]}: {error}") from error
        if result.returncode != 0:
            raise BackendError(f"{command[0]} failed: {result.stderr.strip() or result.stdout.strip()}")
        return result.stdout

    def displays(self) -> list[Display]:
        return parse_monitors(self._call("hyprctl", "monitors", "-j"))

    def cursor_position(self) -> tuple[float, float]:
        output = self._call("hyprctl", "cursorpos")
        match = CURSOR_POSITION.match(output)
        if not match:
            raise BackendError(f"Unexpected cursor position: {output.strip()!r}")
        return (float(match.group(1)), float(match.group(2)))

    def move_cursor(self, x: float, y: float) -> None:
        self._call("hyprctl", "dispatch",
                   f"hl.dsp.cursor.move({{ x = {round_half_away(x)}, y = {round_half_away(y)} }})")

    def apply_origins(self, origins: Mapping[str, tuple[int, int]]) -> None:
        """Move monitors, all in one step. Omarchy's command also remembers the positions across restarts."""
        for name in origins:
            if not CONNECTOR.match(name):
                raise BackendError(f"Unsupported monitor name: {name!r}")
        positions = {name: f"{int(x)}x{int(y)}" for name, (x, y) in origins.items()}
        if self._which(LAYOUT_COMMAND):
            self._call(LAYOUT_COMMAND, *(f"{name}={position}" for name, position in positions.items()))
        else:
            lua = " ".join(f'hl.monitor({{ output = "{name}", position = "{position}" }})'
                           for name, position in positions.items())
            self._call("hyprctl", "eval", lua)
