from gi.repository import Gdk, Gio, Gtk

from ..core.memory import SLOTS
from ..core.models import RelativeEdge

CSS = """
window.dispa-overlay { background: transparent; }
.slot-card { min-height: 88px; border-radius: 10px; border: 1px solid alpha(currentColor, 0.12);
             background: alpha(currentColor, 0.04); }
.slot-card.active { border-color: alpha(currentColor, 0.62); background: alpha(currentColor, 0.10); }
.align-button { min-height: 42px; border-radius: 10px; }
"""


def install_css():
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def _label(text="", css=None, wrap=False, xalign=0.0):
    label = Gtk.Label(label=text, xalign=xalign, wrap=wrap)
    for name in css or ():
        label.add_css_class(name)
    return label


class MainWindow(Gtk.ApplicationWindow):
    def __init__(self, app, model):
        super().__init__(application=app, title="Dispa", default_width=410, resizable=False)
        self.model = model

        undo = Gio.SimpleAction.new("undo", None)
        undo.connect("activate", lambda *_: model.undo())
        self.add_action(undo)
        self.undo_action = undo
        app.set_accels_for_action("win.undo", ["<Control>z"])

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=14, margin_bottom=18,
                       margin_start=24, margin_end=24)
        self.set_child(root)

        header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        header.append(_label("Align Displays", ["title-1"]))
        self.subtitle = _label(css=["dim-label"])
        header.append(self.subtitle)
        self.reference_row = Gtk.Box(spacing=10)
        self.reference_label = _label(css=["dim-label"])
        self.reference_label.set_hexpand(True)
        self.reference_row.append(self.reference_label)
        swap = Gtk.Button(label="Swap")
        swap.connect("clicked", lambda _b: model.swap())
        self.reference_row.append(swap)
        header.append(self.reference_row)
        root.append(header)

        self.align_button = Gtk.Button(label="Align")
        self.align_button.add_css_class("suggested-action")
        self.align_button.add_css_class("align-button")
        self.align_button.connect("clicked", lambda _b: model.start())
        root.append(self.align_button)
        root.append(Gtk.Separator())

        position_row = Gtk.Box(spacing=10, height_request=22)
        self.position_title = _label(css=["heading"])
        self.position_title.set_hexpand(True)
        position_row.append(self.position_title)
        self.update_button = Gtk.Button()
        self.update_button.connect("clicked", lambda _b: model.save())
        position_row.append(self.update_button)
        root.append(position_row)

        cards = Gtk.Box(spacing=10, homogeneous=True)
        self.cards = {}
        for edge in SLOTS:
            card = Gtk.Button()
            card.add_css_class("slot-card")
            card.connect("clicked", self._on_card, edge)
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7, valign=Gtk.Align.CENTER)
            body.append(_label(edge.arrow, ["title-3"], xalign=0.5))
            body.append(_label(edge.short_label, ["heading"], xalign=0.5))
            caption = _label(css=["caption", "dim-label"], xalign=0.5)
            body.append(caption)
            card.set_child(body)
            self.cards[edge] = (card, caption)
            cards.append(card)
        root.append(cards)

        footer = Gtk.Box(spacing=10, height_request=32)
        self.status = _label(wrap=True)
        self.status.set_hexpand(True)
        self.status.set_lines(2)
        footer.append(self.status)
        self.undo_button = Gtk.Button(label="Undo", action_name="win.undo", valign=Gtk.Align.CENTER)
        footer.append(self.undo_button)
        root.append(footer)

        model.listeners.append(self.update)
        self.connect("notify::is-active", lambda w, _p: w.is_active() and model.refresh())
        self.update()

    def _on_card(self, _button, edge):
        saved = self.model.memory.layouts.get(edge) if self.model.memory else None
        current = self.model.current
        if saved is None and current is not None and current.reference_position == edge:
            self.model.save()
        else:
            self.model.restore(edge)

    def update(self):
        model = self.model
        reference, target, current = model.reference_display, model.target_display, model.current
        connected = model.memory is not None
        idle = model.calibration is None
        if idle and not self.get_sensitive():
            self.set_sensitive(True)
            self.align_button.grab_focus()  # the window lost focus while it was insensitive
        self.set_sensitive(idle)
        self.subtitle.set_label(f"{reference.label}  ·  {target.label}" if connected
                                else "Connect two displays in extended mode.")
        self.reference_row.set_visible(model.can_swap)
        if connected:
            self.reference_label.set_label(f"Reference display: {reference.label}")
        self.align_button.set_sensitive(connected)
        self.position_title.set_label(f"{reference.label} Position" if connected else "Position")

        stored_current = model.memory.layouts.get(current.reference_position) if connected and current else None
        self.update_button.set_visible(stored_current is not None and stored_current != current)
        if self.update_button.get_visible():
            self.update_button.set_label(f"Update {current.reference_position.short_label} Layout")

        for edge, (card, caption) in self.cards.items():
            saved = model.memory.layouts.get(edge) if connected else None
            active = current is not None and current.reference_position == edge
            can_save = active and saved is None
            in_use = saved is not None and current == saved
            caption.set_label("Click to save" if can_save else "In use" if in_use
                              else "Not saved" if saved is None else "Click to apply")
            card.set_sensitive(saved is not None or can_save)
            (card.add_css_class if active else card.remove_css_class)("active")

        if current is None:
            hint = "Connect a display to save a layout."
        elif current.reference_position is RelativeEdge.TOP:
            hint = f"{model.position_label(current)}. Only Left, Below and Right can be saved."
        else:
            hint = model.position_label(current)
        self.status.set_label(model.error or model.status or hint)
        (self.status.remove_css_class if model.error else self.status.add_css_class)("dim-label")
        self.undo_action.set_enabled(model.can_undo and connected)
