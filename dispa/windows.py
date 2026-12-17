"""Windows backend: the only module that talks to user32.

Structures use fixed-width integers, so their layout is the Windows one on any platform (strings aside).
Every coordinate is in physical desktop pixels, which needs `enable_dpi_awareness` before any window exists.
The module imports on any platform. `ctypes.windll` is only touched by `load_user32`.
"""

import ctypes
from collections import Counter
from ctypes import byref, sizeof
from typing import Mapping

from .core.errors import BackendError
from .core.models import Display, round_half_away

QDC_ONLY_ACTIVE_PATHS = 0x2
ERROR_INSUFFICIENT_BUFFER = 122
DEVICE_INFO_GET_SOURCE_NAME = 1
DEVICE_INFO_GET_TARGET_NAME = 2

# DISPLAYCONFIG_VIDEO_OUTPUT_TECHNOLOGY values of panels that are part of the machine.
OUTPUT_LVDS = 6
OUTPUT_DISPLAYPORT_EMBEDDED = 11
OUTPUT_UDI_EMBEDDED = 13
OUTPUT_INTERNAL = 0x80000000
BUILT_IN_OUTPUTS = (OUTPUT_INTERNAL, OUTPUT_DISPLAYPORT_EMBEDDED, OUTPUT_UDI_EMBEDDED, OUTPUT_LVDS)

ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
DM_POSITION = 0x20
CDS_UPDATEREGISTRY = 0x1
CDS_NORESET = 0x10000000
DISP_CHANGE_SUCCESSFUL = 0

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class PathSourceInfo(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32),
                ("statusFlags", ctypes.c_uint32)]


class PathTargetInfo(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32),
                ("outputTechnology", ctypes.c_uint32), ("rotation", ctypes.c_uint32),
                ("scaling", ctypes.c_uint32), ("refreshRateNumerator", ctypes.c_uint32),
                ("refreshRateDenominator", ctypes.c_uint32), ("scanLineOrdering", ctypes.c_uint32),
                ("targetAvailable", ctypes.c_int32), ("statusFlags", ctypes.c_uint32)]


class PathInfo(ctypes.Structure):
    """DISPLAYCONFIG_PATH_INFO."""

    _fields_ = [("sourceInfo", PathSourceInfo), ("targetInfo", PathTargetInfo), ("flags", ctypes.c_uint32)]


class ModeInfo(ctypes.Structure):
    """DISPLAYCONFIG_MODE_INFO. Only its size matters: positions and sizes come from the GDI settings."""

    _fields_ = [("infoType", ctypes.c_uint32), ("id", ctypes.c_uint32), ("adapterId", LUID),
                ("union", ctypes.c_ubyte * 48)]


class DeviceInfoHeader(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("size", ctypes.c_uint32), ("adapterId", LUID),
                ("id", ctypes.c_uint32)]


class SourceDeviceName(ctypes.Structure):
    _fields_ = [("header", DeviceInfoHeader), ("viewGdiDeviceName", ctypes.c_wchar * 32)]


class TargetDeviceName(ctypes.Structure):
    _fields_ = [("header", DeviceInfoHeader), ("flags", ctypes.c_uint32),
                ("outputTechnology", ctypes.c_uint32), ("edidManufactureId", ctypes.c_uint16),
                ("edidProductCodeId", ctypes.c_uint16), ("connectorInstance", ctypes.c_uint32),
                ("monitorFriendlyDeviceName", ctypes.c_wchar * 64), ("monitorDevicePath", ctypes.c_wchar * 128)]


class DevMode(ctypes.Structure):
    """DEVMODEW, with the display variant of its printer/display union."""

    _fields_ = [("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", ctypes.c_uint16),
                ("dmDriverVersion", ctypes.c_uint16), ("dmSize", ctypes.c_uint16),
                ("dmDriverExtra", ctypes.c_uint16), ("dmFields", ctypes.c_uint32),
                ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32),
                ("dmDisplayOrientation", ctypes.c_uint32), ("dmDisplayFixedOutput", ctypes.c_uint32),
                ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
                ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short),
                ("dmFormName", ctypes.c_wchar * 32), ("dmLogPixels", ctypes.c_uint16),
                ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32),
                ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
                ("dmDisplayFrequency", ctypes.c_uint32), ("dmICMMethod", ctypes.c_uint32),
                ("dmICMIntent", ctypes.c_uint32), ("dmMediaType", ctypes.c_uint32),
                ("dmDitherType", ctypes.c_uint32), ("dmReserved1", ctypes.c_uint32),
                ("dmReserved2", ctypes.c_uint32), ("dmPanningWidth", ctypes.c_uint32),
                ("dmPanningHeight", ctypes.c_uint32)]


def load_user32():
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        raise BackendError("The Windows backend only runs on Windows.")
    return windll.user32


def enable_dpi_awareness(user32) -> None:
    """Report physical pixels everywhere. It fails harmlessly when the process already chose a mode."""
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))


def _check(result: int, action: str) -> None:
    if result != 0:
        raise BackendError(f"{action} failed (error {result}).")


def _source_key(path: PathInfo) -> tuple[int, int, int]:
    source = path.sourceInfo
    return (source.adapterId.LowPart, source.adapterId.HighPart, source.id)


class Windows:
    name = "Windows"

    def __init__(self, user32=None) -> None:
        self._user32 = user32 if user32 is not None else load_user32()

    def _active_paths(self) -> list[PathInfo]:
        user32 = self._user32
        for _ in range(3):  # the topology can change between sizing the buffers and filling them
            path_count, mode_count = ctypes.c_uint32(), ctypes.c_uint32()
            _check(user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, byref(path_count), byref(mode_count)),
                   "Reading the display topology size")
            paths, modes = (PathInfo * path_count.value)(), (ModeInfo * mode_count.value)()
            result = user32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, byref(path_count), paths,
                                               byref(mode_count), modes, None)
            if result != ERROR_INSUFFICIENT_BUFFER:
                _check(result, "Reading the display topology")
                return list(paths[:path_count.value])
        raise BackendError("The display topology kept changing. Try again.")

    def _device_info(self, structure, kind: int, adapter: LUID, identifier: int):
        info = structure()
        info.header.type, info.header.size = kind, sizeof(info)
        info.header.adapterId, info.header.id = adapter, identifier
        _check(self._user32.DisplayConfigGetDeviceInfo(byref(info)), "Reading a display name")
        return info

    def _current_mode(self, device: str) -> DevMode:
        mode = DevMode()
        mode.dmSize = sizeof(mode)
        if not self._user32.EnumDisplaySettingsExW(device, ENUM_CURRENT_SETTINGS, byref(mode), 0):
            raise BackendError(f"Could not read the settings of {device}.")
        return mode

    def displays(self) -> list[Display]:
        """Active, non-mirrored displays, the primary first so it is the default reference."""
        paths = self._active_paths()
        shared = Counter(_source_key(path) for path in paths)
        displays = []
        for path in paths:
            if shared[_source_key(path)] > 1:
                continue  # several targets on one source: a mirrored (clone) set
            source, target = path.sourceInfo, path.targetInfo
            device = self._device_info(SourceDeviceName, DEVICE_INFO_GET_SOURCE_NAME,
                                       source.adapterId, source.id).viewGdiDeviceName
            monitor = self._device_info(TargetDeviceName, DEVICE_INFO_GET_TARGET_NAME,
                                        target.adapterId, target.id)
            mode = self._current_mode(device)
            is_builtin = monitor.outputTechnology in BUILT_IN_OUTPUTS
            displays.append(Display(
                name=device,
                label="Laptop" if is_builtin else monitor.monitorFriendlyDeviceName or device,
                identity=monitor.monitorDevicePath or device,
                is_builtin=is_builtin,
                x=mode.dmPositionX, y=mode.dmPositionY, width=mode.dmPelsWidth, height=mode.dmPelsHeight,
                physical_mm=(0, 0), scale=1.0, transform=mode.dmDisplayOrientation,
                is_primary=(mode.dmPositionX, mode.dmPositionY) == (0, 0),
            ))
        return sorted(displays, key=lambda d: (not d.is_primary, d.name))

    def cursor_position(self) -> tuple[float, float]:
        point = Point()
        if not self._user32.GetCursorPos(byref(point)):
            raise BackendError("Could not read the pointer position.")
        return (float(point.x), float(point.y))

    def move_cursor(self, x: float, y: float) -> None:
        if not self._user32.SetCursorPos(round_half_away(x), round_half_away(y)):
            raise BackendError("Could not move the pointer.")

    def apply_origins(self, origins: Mapping[str, tuple[int, int]]) -> None:
        """Move displays, all in one step: stage each position in the registry, then commit them together."""
        current = {d.name: d for d in self.displays()}
        changes = {}
        for name, origin in origins.items():
            if name not in current:
                raise BackendError(f"Unknown display: {name!r}")
            if origin == current[name].origin:
                continue
            if current[name].is_primary:
                raise BackendError("Windows keeps the primary display at 0,0.")
            changes[name] = origin
        staged = []
        try:
            for name, (x, y) in changes.items():
                self._stage(name, x, y)
                staged.append(name)
            result = self._user32.ChangeDisplaySettingsExW(None, None, None, 0, None)
            if result != DISP_CHANGE_SUCCESSFUL:
                raise BackendError(f"Windows could not apply the layout (code {result}).")
        except BackendError:
            for name in staged:  # leave no half-staged layout behind in the registry
                try:
                    self._stage(name, *current[name].origin)
                except BackendError:
                    pass
            raise

    def _stage(self, name: str, x: int, y: int) -> None:
        mode = self._current_mode(name)
        mode.dmFields = DM_POSITION
        mode.dmPositionX, mode.dmPositionY = int(x), int(y)
        result = self._user32.ChangeDisplaySettingsExW(name, byref(mode), None,
                                                       CDS_UPDATEREGISTRY | CDS_NORESET, None)
        if result != DISP_CHANGE_SUCCESSFUL:
            raise BackendError(f"Windows refused to move {name} (code {result}).")
