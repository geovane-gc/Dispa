import tkinter as tk

from .model import AppModel
from .tkui.overlay import OverlayController
from .tkui.window import MainWindow
from .windows import Windows, enable_dpi_awareness, load_user32

# Tk gets no WM_DISPLAYCHANGE, so the displays are read again on this period.
REFRESH_MS = 1000


def main():
    user32 = load_user32()
    enable_dpi_awareness(user32)  # before Tk creates its first window
    root = tk.Tk()
    model = AppModel(Windows(user32))
    model.overlay = OverlayController(root, model)
    MainWindow(root, model)

    def poll():
        model.refresh()
        root.after(REFRESH_MS, poll)

    model.refresh()
    root.after(REFRESH_MS, poll)

    def close():
        model.cancel_overlay_and_restore()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    root.mainloop()
