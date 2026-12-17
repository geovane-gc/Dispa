"""Full-screen alignment overlays: one layer-shell surface per display, above everything."""

import contextlib
import math

from gi.repository import Gdk, GLib, Gtk, Gtk4LayerShell as LayerShell, Pango, PangoCairo

from ..core.errors import BackendError

# Screen pixels of smooth scrolling that move the crosshair by one step.
SMOOTH_SCROLL_PIXELS_PER_STEP = 30
BACKGROUND = (0.075, 0.075, 0.075, 0.88)


def _rounded_rect(cr, x, y, width, height, radius):
    radius = min(radius, width / 2, height / 2)
    cr.new_sub_path()
    cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
    cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
    cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
    cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _guide(cr, start, end, active):
    cr.move_to(*start)
    cr.line_to(*end)
    if active:
        cr.set_source_rgba(1, 1, 1, 0.15)
        cr.set_line_width(8)
        cr.stroke_preserve()
    cr.set_source_rgba(1, 1, 1, 1 if active else 0.25)
    cr.set_line_width(2)
    cr.stroke()


def _caption(model, is_reference, selection, hit_kind, anchor):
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
    escape = GLib.markup_escape_text
    markup = (f'<span size="large" weight="bold">{escape(title)}</span>\n'
              f'<span weight="600">{escape(message)}</span>\n'
              '<span alpha="65%" weight="normal" size="small">'
              'Arrow keys or scroll to move · Space to center · Esc to cancel</span>')
    if model.error:
        markup += f'\n<span weight="normal">{escape(model.error)}</span>'
    return markup


def draw(area, cr, width, height, model, is_reference):
    session = model.calibration
    if session is None:
        return
    selection = session.hit.spec
    anchor = session.reference_anchor if is_reference else (selection.target_anchor if selection else 0.5)
    cr.set_source_rgba(*BACKGROUND)
    cr.paint()

    if not is_reference:
        d = session.band
        bands = [("left", 0, d, d, height - 2 * d), ("right", width - d, d, d, height - 2 * d),
                 ("top", d, 0, width - 2 * d, d), ("bottom", d, height - d, width - 2 * d, d)]
        for edge, x, y, w, h in bands:
            active = selection is not None and edge == selection.edge.opposite.value
            _rounded_rect(cr, x + 2, y + 2, w - 4, h - 4, 12)
            cr.set_source_rgba(1, 1, 1, 0.20 if active else 0.055)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, 0.8 if active else 0.22)
            cr.set_line_width(1)
            cr.stroke()

    horizontal = selection.edge.is_horizontal_arrangement if selection else None
    if is_reference or horizontal is True:
        _guide(cr, (0, height * anchor), (width, height * anchor), horizontal is not False)
    if is_reference or horizontal is False:
        _guide(cr, (width * anchor, 0), (width * anchor, height), horizontal is not True)

    layout = area.create_pango_layout(None)
    layout.set_font_description(Pango.FontDescription.from_string("Sans 14"))
    layout.set_width(int(min(460, width * 0.52) * Pango.SCALE))
    layout.set_alignment(Pango.Alignment.CENTER)
    layout.set_spacing(int(8 * Pango.SCALE))
    layout.set_markup(_caption(model, is_reference, selection, session.hit.kind, anchor), -1)
    text_width, text_height = layout.get_pixel_size()
    center_x = width * (0.72 if anchor < 0.5 else 0.28)
    center_y = height * (0.74 if anchor < 0.5 else 0.26)
    cr.set_source_rgba(1, 1, 1, 1)
    cr.move_to(center_x - text_width / 2, center_y - text_height / 2)
    PangoCairo.show_layout(cr, layout)


class OverlayWindow(Gtk.Window):
    def __init__(self, controller, monitor, is_reference):
        super().__init__(application=Gtk.Application.get_default())
        self.is_reference = is_reference
        self.add_css_class("dispa-overlay")
        self.set_decorated(False)
        self.set_cursor_from_name("crosshair")

        LayerShell.init_for_window(self)
        LayerShell.set_namespace(self, "dispa")
        LayerShell.set_layer(self, LayerShell.Layer.OVERLAY)
        for edge in (LayerShell.Edge.LEFT, LayerShell.Edge.RIGHT, LayerShell.Edge.TOP, LayerShell.Edge.BOTTOM):
            LayerShell.set_anchor(self, edge, True)
        LayerShell.set_monitor(self, monitor)
        # -1 covers the whole monitor, bars and docks included.
        LayerShell.set_exclusive_zone(self, -1)
        LayerShell.set_keyboard_mode(
            self, LayerShell.KeyboardMode.NONE if is_reference else LayerShell.KeyboardMode.EXCLUSIVE)

        self.area = Gtk.DrawingArea(hexpand=True, vexpand=True)
        self.area.set_draw_func(lambda area, cr, w, h: draw(area, cr, w, h, controller.model, is_reference))
        self.set_child(self.area)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", lambda _c, keyval, _code, _state: controller.on_key(keyval))
        self.add_controller(keys)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll.connect("scroll", lambda c, dx, dy: controller.on_scroll(dx, dy, c.get_unit() == Gdk.ScrollUnit.SURFACE))
        self.add_controller(scroll)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda _c, x, y: controller.on_motion(is_reference, x, y))
        self.add_controller(motion)
        if not is_reference:
            click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
            click.connect("pressed", lambda _g, _n, x, y: controller.on_press(x, y))
            click.connect("released", lambda _g, _n, x, y: controller.on_release(x, y))
            self.add_controller(click)


class OverlayController:
    def __init__(self, model):
        self.model = model
        self.windows = []
        self._scroll_remainder = 0.0
        self._pointer_origin = None
        model.listeners.append(self.redraw)

    def redraw(self):
        for window in self.windows:
            window.area.queue_draw()

    def show(self):
        self.close(restore_pointer=False)
        model = self.model
        reference, target = model.reference_display, model.target_display
        if not LayerShell.is_supported():
            return False
        monitors = {m.get_connector(): m for m in Gdk.Display.get_default().get_monitors()}
        if reference.name not in monitors or target.name not in monitors:
            return False
        with contextlib.suppress(BackendError):
            px, py = model.backend.cursor_position()
            source = next((d for d in model.displays if d.contains(px, py)), None)
            if source:
                self._pointer_origin = (source.name, px - source.x, py - source.y)
        # The target goes last, so it ends up on top with the keyboard.
        for display, is_reference in ((reference, True), (target, False)):
            window = OverlayWindow(self, monitors[display.name], is_reference)
            self.windows.append(window)
            window.present()
        try:
            model.backend.move_cursor(*target.center)
        except BackendError:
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

    def on_key(self, keyval):
        session = self.model.calibration
        if session is None:
            return False
        if keyval == Gdk.KEY_Escape:
            self.model.cancel_overlay_and_restore()
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Up):
            session.move_reference(-1)
        elif keyval in (Gdk.KEY_Right, Gdk.KEY_Down):
            session.move_reference(1)
        elif keyval == Gdk.KEY_space:
            session.center_reference()
        self.redraw()
        return True

    def on_scroll(self, dx, dy, smooth):
        session = self.model.calibration
        if session is None:
            return False
        delta = dx if abs(dx) > abs(dy) else dy
        self._scroll_remainder += delta / (SMOOTH_SCROLL_PIXELS_PER_STEP if smooth else 1)
        steps = int(self._scroll_remainder)
        if steps:
            self._scroll_remainder -= steps
            session.move_reference(steps)
            self.redraw()
        return True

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
