"""Full-screen alignment overlays: one borderless, topmost, dimmed window per display."""

import contextlib
import tkinter as tk
from tkinter import font as tkfont

from ..core.errors import BackendError

# Wheel notches that move the crosshair by one step. Windows reports 120 units per notch.
WHEEL_UNITS_PER_STEP = 120
DIM = 0.075  # the dimmed backdrop, as a gray level
ALPHA = 0.88
BACKGROUND = "#131313"


def blend(alpha: float, level: float = 1.0) -> str:
    """The color of `level` gray at `alpha` over the dimmed backdrop. Canvas colors cannot be translucent."""
    value = round((DIM * (1 - alpha) + level * alpha) * 255)
    return f"#{value:02x}{value:02x}{value:02x}"


def caption_lines(model, is_reference, selection, hit_kind, anchor):
    """The caption as `(kind, text)` lines, kind being title, message, hint or error."""
    reference, target = model.reference_display, model.target_display
    if is_reference:
        title = f"{reference.label}  ·  {round(anchor * 100)}%"
        message = "Line up the guide on the other display with the crosshair."
    else:
        title = target.label
        if selection is not None:
            message = f"{selection.reference_position.arrow} {model.position_label(selection)} · Click to confirm"
        elif hit_kind == "corner":
            message = "Move away from the corner to select an edge."
        else:
            message = f"Move the pointer to the edge nearest your {reference.label}."
    lines = [("title", title), ("message", message),
             ("hint", "Arrow keys or scroll to move · Space to center · Esc to cancel")]
    if model.error:
        lines.append(("error", model.error))
    return lines


def _rounded_rect(canvas, x0, y0, x1, y1, radius, **options):
    radius = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    points = [x0 + radius, y0, x1 - radius, y0, x1, y0, x1, y0 + radius, x1, y1 - radius, x1, y1,
              x1 - radius, y1, x0 + radius, y1, x0, y1, x0, y1 - radius, x0, y0 + radius, x0, y0]
    return canvas.create_polygon(points, smooth=True, **options)


def _guide(canvas, start, end, active):
    if active:
        canvas.create_line(*start, *end, fill=blend(0.15), width=8)
    canvas.create_line(*start, *end, fill=blend(1 if active else 0.25), width=2)


class OverlayWindow(tk.Toplevel):
    def __init__(self, root, controller, display, is_reference):
        super().__init__(root)
        self.controller, self.display, self.is_reference = controller, display, is_reference
        self.overrideredirect(True)
        self.geometry(f"{display.width}x{display.height}+{display.x}+{display.y}")
        self.attributes("-topmost", True)
        self.attributes("-alpha", ALPHA)
        self.canvas = tk.Canvas(self, bg=BACKGROUND, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        base = tkfont.nametofont("TkDefaultFont")
        size = base.cget("size")
        self.fonts = {"title": tkfont.Font(family=base.cget("family"), size=size + 6, weight="bold"),
                      "message": tkfont.Font(family=base.cget("family"), size=size + 2, weight="bold"),
                      "hint": tkfont.Font(family=base.cget("family"), size=max(7, size - 1)),
                      "error": tkfont.Font(family=base.cget("family"), size=size + 2)}

        self.bind("<Key>", lambda event: controller.on_key(event.keysym))
        self.canvas.bind("<MouseWheel>", lambda e: controller.on_scroll(0, -e.delta / WHEEL_UNITS_PER_STEP))
        self.canvas.bind("<Shift-MouseWheel>", lambda e: controller.on_scroll(-e.delta / WHEEL_UNITS_PER_STEP, 0))
        self.canvas.bind("<Button-4>", lambda _e: controller.on_scroll(0, -1))  # X11, for development
        self.canvas.bind("<Button-5>", lambda _e: controller.on_scroll(0, 1))
        self.canvas.bind("<Motion>", lambda e: controller.on_motion(is_reference, e.x, e.y))
        if not is_reference:
            self.canvas.bind("<ButtonPress-1>", lambda e: controller.on_press(e.x, e.y))
            self.canvas.bind("<ButtonRelease-1>", lambda e: controller.on_release(e.x, e.y))

    def draw(self):
        session = self.controller.model.calibration
        canvas = self.canvas
        canvas.delete("all")
        if session is None:
            return
        width, height = self.display.width, self.display.height
        selection = session.hit.spec
        anchor = session.reference_anchor if self.is_reference else (selection.target_anchor if selection else 0.5)

        if not self.is_reference:
            d = session.band
            bands = [("left", 0, d, d, height - 2 * d), ("right", width - d, d, d, height - 2 * d),
                     ("top", d, 0, width - 2 * d, d), ("bottom", d, height - d, width - 2 * d, d)]
            for edge, x, y, w, h in bands:
                active = selection is not None and edge == selection.edge.opposite.value
                _rounded_rect(canvas, x + 2, y + 2, x + w - 2, y + h - 2, 12,
                              fill=blend(0.20 if active else 0.055), outline=blend(0.8 if active else 0.22))

        horizontal = selection.edge.is_horizontal_arrangement if selection else None
        if self.is_reference or horizontal is True:
            _guide(canvas, (0, height * anchor), (width, height * anchor), horizontal is not False)
        if self.is_reference or horizontal is False:
            _guide(canvas, (width * anchor, 0), (width * anchor, height), horizontal is not True)

        wrap = int(min(460, width * 0.52))
        colors = {"title": blend(1), "message": blend(1), "hint": blend(0.65), "error": blend(1)}
        y = 0
        for kind, text in caption_lines(self.controller.model, self.is_reference, selection,
                                        session.hit.kind, anchor):
            item = canvas.create_text(0, y, text=text, font=self.fonts[kind], fill=colors[kind], width=wrap,
                                      justify="center", anchor="n", tags="caption")
            y = canvas.bbox(item)[3] + 8
        left, top, right, bottom = canvas.bbox("caption")
        center_x = width * (0.72 if anchor < 0.5 else 0.28)
        center_y = height * (0.74 if anchor < 0.5 else 0.26)
        canvas.move("caption", center_x - (left + right) / 2, center_y - (top + bottom) / 2)


class OverlayController:
    def __init__(self, root, model):
        self.root, self.model = root, model
        self.windows = []
        self._scroll_remainder = 0.0
        self._pointer_origin = None
        model.listeners.append(self.redraw)

    def redraw(self):
        for window in self.windows:
            window.draw()

    def show(self):
        self.close(restore_pointer=False)
        model = self.model
        reference, target = model.reference_display, model.target_display
        with contextlib.suppress(BackendError):
            px, py = model.backend.cursor_position()
            source = next((d for d in model.displays if d.contains(px, py)), None)
            if source:
                self._pointer_origin = (source.name, px - source.x, py - source.y)
        try:
            # The target goes last, so it ends up on top with the keyboard.
            for display, is_reference in ((reference, True), (target, False)):
                self.windows.append(OverlayWindow(self.root, self, display, is_reference))
            self.redraw()
            self.windows[-1].update_idletasks()
            self.windows[-1].focus_force()
            model.backend.move_cursor(*target.center)
        except (tk.TclError, BackendError):
            self.close()
            return False
        return True

    def close(self, restore_pointer=True):
        self._scroll_remainder = 0.0
        origin, self._pointer_origin = self._pointer_origin, None
        if restore_pointer and origin:
            name, local_x, local_y = origin
            source = next((d for d in self.model.displays if d.name == name), None)
            if source and source.contains(source.x + local_x, source.y + local_y):
                with contextlib.suppress(BackendError):
                    self.model.backend.move_cursor(source.x + local_x, source.y + local_y)
        windows, self.windows = self.windows, []
        for window in windows:
            window.destroy()

    def on_key(self, keysym):
        session = self.model.calibration
        if session is None:
            return None
        if keysym == "Escape":
            self.model.cancel_overlay_and_restore()
            return "break"
        if keysym in ("Left", "Up"):
            session.move_reference(-1)
        elif keysym in ("Right", "Down"):
            session.move_reference(1)
        elif keysym == "space":
            session.center_reference()
        self.redraw()
        return "break"

    def on_scroll(self, dx, dy):
        session = self.model.calibration
        if session is None:
            return None
        self._scroll_remainder += dx if abs(dx) > abs(dy) else dy
        steps = int(self._scroll_remainder)
        if steps:
            self._scroll_remainder -= steps
            session.move_reference(steps)
            self.redraw()
        return "break"

    def on_motion(self, is_reference, x, y):
        session = self.model.calibration
        if session is None:
            return
        if not is_reference:
            session.hover((x, y))
        elif session.pointer is not None:
            session.hover(None)
        else:
            return
        self.redraw()

    def on_press(self, x, y):
        if self.model.calibration is not None:
            self.model.calibration.press((x, y))
            self.redraw()

    def on_release(self, x, y):
        session = self.model.calibration
        if session is None:
            return
        if session.release((x, y)):
            self.model.confirm_and_close_overlay()
        else:
            self.redraw()
