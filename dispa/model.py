"""Application state and actions. No toolkit: the UI observes it through `listeners`."""

from pathlib import Path
from typing import Callable, Optional, Protocol

from .core.alignment import VisualAlignment
from .core.calibration import EdgeCalibration
from .core.errors import BackendError
from .core.geometry import infer_spec
from .core.memory import SLOTS, LayoutMemory, pair_key
from .core.models import AlignmentSpec, Display, RelativeEdge

UNDO_LIMIT = 20


class Overlay(Protocol):
    def show(self) -> bool: ...
    def close(self, restore_pointer: bool = True) -> None: ...


class AppModel:
    overlay: Overlay  # assigned by the UI, which needs the model to build it

    def __init__(self, backend, memory_path: Optional[Path] = None) -> None:
        self.backend = backend
        self.memory_path = memory_path
        self.listeners: list[Callable[[], None]] = []
        self.displays: list[Display] = []
        self.memory: Optional[LayoutMemory] = None
        self.calibration: Optional[EdgeCalibration] = None
        self.error: Optional[str] = None
        self.status = ""
        self.undo_stack: list[dict[str, tuple[int, int]]] = []
        self._calibrated_spec: Optional[AlignmentSpec] = None
        self._pair_key: Optional[str] = None
        self._reference_name: Optional[str] = None

    def notify(self) -> None:
        for listener in self.listeners:
            listener()

    @property
    def reference_display(self) -> Optional[Display]:
        return self._pair()[0]

    @property
    def target_display(self) -> Optional[Display]:
        return self._pair()[1]

    def _pair(self) -> tuple[Optional[Display], Optional[Display]]:
        """The built-in panel when exactly one exists, otherwise the one the user picked, else the first."""
        if len(self.displays) != 2:
            return (None, None)
        builtin = [d for d in self.displays if d.is_builtin]
        if len(builtin) == 1:
            reference = builtin[0]
        else:
            reference = next((d for d in self.displays if d.name == self._reference_name), self.displays[0])
        return (reference, next(d for d in self.displays if d is not reference))

    @property
    def can_swap(self) -> bool:
        return self.memory is not None and sum(d.is_builtin for d in self.displays) != 1

    @property
    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    @property
    def current(self) -> Optional[AlignmentSpec]:
        reference, target = self._pair()
        if self.memory is None or reference is None or target is None:
            return None
        return self._calibrated_spec or infer_spec(reference, target)

    def position_label(self, spec: AlignmentSpec) -> str:
        return spec.reference_position.position_label(self.reference_display.label)

    def refresh(self) -> None:
        try:
            live = self.backend.displays()
            failure = None
        except BackendError as error:
            live, failure = [], str(error)
        previous = self.displays
        self.displays = live
        reference, target = self._pair()
        key = pair_key(reference, target) if reference and target else None
        if live == previous and key == self._pair_key and failure is None:
            return
        interrupted = self.calibration is not None
        if interrupted:
            self.cancel_overlay_and_restore()
        self._calibrated_spec = None
        self.status = ""
        self.error = failure or ("Displays changed. Start alignment again." if interrupted else None)
        self._pair_key = key
        self.memory = LayoutMemory(key, self.memory_path) if key else None
        self.notify()

    def swap(self) -> None:
        if not self.ready() or not self.can_swap:
            return
        self._reference_name = self.target_display.name
        self.refresh()

    def ready(self) -> bool:
        before, key = self.displays, self._pair_key
        self.refresh()
        return self.memory is not None and before == self.displays and key == self._pair_key

    def save(self) -> None:
        if not self.ready():
            return
        spec, reference, target = self.current, self.reference_display, self.target_display
        if spec is None or spec.reference_position not in SLOTS:
            return
        if not VisualAlignment(reference, target, spec).matches_layout:
            self.error = "Align the displays with the crosshair first."
        else:
            try:
                self.memory.save(spec)
                self.error = None
                self.status = f"Saved · {self.position_label(spec)}"
            except OSError as error:
                self.error = str(error)
        self.notify()

    def restore(self, edge: RelativeEdge) -> None:
        if self.ready() and edge in self.memory.layouts:
            self._apply(self.memory.layouts[edge])

    def start(self) -> None:
        if self.calibration is not None or not self.ready():
            return
        target = self.target_display
        self.error = None
        self.calibration = EdgeCalibration(target.width, target.height)
        if not self.overlay.show():
            self.cancel_overlay_and_restore()
            self.error = "Could not start alignment. Check the display connection."
        self.notify()

    def cancel_overlay_and_restore(self) -> None:
        if self.calibration is None:
            return
        self.overlay.close()
        self.calibration = None
        self.error = None
        self.notify()

    def confirm_and_close_overlay(self) -> None:
        if self.calibration is not None and self.calibration.hit.kind == "edge" and self.ready():
            self._apply(self.calibration.hit.spec)

    def _apply(self, spec: AlignmentSpec) -> None:
        reference, target = self.reference_display, self.target_display
        if not EdgeCalibration.can_apply(spec, reference, target):
            self.error = "Too little overlap. Move the guide and try again."
            self.notify()
            return
        positions = VisualAlignment(reference, target, spec).positions
        moving, origin = (reference, positions[0]) if target.is_primary else (target, positions[1])
        try:
            if moving.origin != origin:
                self._write({moving.name: origin})
            # A successful alignment only moves one display. Leave the pointer where the user put it.
            if self.calibration is not None:
                self.overlay.close(restore_pointer=False)
                self.calibration = None
            reference, target = self.reference_display, self.target_display
            if (reference.origin, target.origin) != positions:
                self._calibrated_spec = None
                self.error = f"{self.backend.name} applied a different layout. Try again."
            else:
                self._calibrated_spec = spec
                self.error = None
                self.status = f"Aligned · {self.position_label(spec)}"
        except BackendError as error:
            self.error = str(error)
        self.notify()

    def _write(self, origins: dict[str, tuple[int, int]]) -> None:
        """Apply origins, remember the layout they replace, and re-read what the compositor ended up with."""
        before = {d.name: d.origin for d in self.displays}
        self.backend.apply_origins(origins)
        self.undo_stack = [*self.undo_stack, before][-UNDO_LIMIT:]
        self.displays = self.backend.displays()

    def undo(self) -> None:
        if not self.ready() or not self.undo_stack:
            return
        snapshot = self.undo_stack[-1]
        if set(snapshot) != {d.name for d in self.displays}:
            self.error = "Displays changed. The previous layout could not be restored."
        else:
            try:
                self.backend.apply_origins(snapshot)
                restored = self.backend.displays()
                self.displays = restored
                if any(snapshot.get(d.name) != d.origin for d in restored):
                    self.error = "Displays changed. The previous layout could not be restored."
                else:
                    self.undo_stack = self.undo_stack[:-1]
                    self._calibrated_spec = None
                    self.error = None
                    self.status = "Previous layout restored."
            except BackendError as error:
                self.error = str(error)
        self.notify()
