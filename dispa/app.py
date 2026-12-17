import sys

from . import ui  # noqa: F401  (selects the GI versions before any gi.repository import)
from gi.repository import Gdk, Gio, Gtk

from .hyprland import Hyprland
from .model import AppModel
from .ui.overlay import OverlayController
from .ui.window import MainWindow, install_css


class DispaApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.dispa.Dispa", flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.model = None
        self.window = None

    def do_activate(self):
        if self.window is None:
            install_css()
            self.model = AppModel(Hyprland())
            self.model.overlay = OverlayController(self.model)
            self.window = MainWindow(self, self.model)
            Gdk.Display.get_default().get_monitors().connect("items-changed", lambda *_: self.model.refresh())
        self.model.refresh()
        self.window.present()


def main():
    return DispaApplication().run(sys.argv)
