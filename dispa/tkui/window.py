import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from ..core.memory import SLOTS
from ..core.models import RelativeEdge

DIM = "#6b6b6b"
CARD_BORDER = "#d4d4d4"
CARD_ACTIVE_BORDER = "#3d3d3d"
CARD_BACKGROUND = "#f4f4f4"
CARD_ACTIVE_BACKGROUND = "#e6e6e6"
ERROR = "#b3261e"


class MainWindow:
    def __init__(self, root: tk.Tk, model) -> None:
        self.root, self.model = root, model
        root.title("Dispa")
        root.resizable(False, False)
        root.minsize(410, 0)

        base = tkfont.nametofont("TkDefaultFont")
        self.title_font = base.copy()
        self.title_font.configure(size=base.cget("size") + 8, weight="bold")
        self.heading_font = base.copy()
        self.heading_font.configure(weight="bold")
        self.small_font = base.copy()
        self.small_font.configure(size=max(7, base.cget("size") - 1))
        self.arrow_font = base.copy()
        self.arrow_font.configure(size=base.cget("size") + 6)
        ttk.Style().configure("Align.TButton", padding=(0, 10), font=self.heading_font)

        frame = ttk.Frame(root, padding=(24, 14, 24, 18))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)

        ttk.Label(frame, text="Align Displays", font=self.title_font).grid(row=0, column=0, sticky="w")
        self.subtitle = tk.Label(frame, fg=DIM, anchor="w")
        self.subtitle.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.reference_row = ttk.Frame(frame)
        self.reference_row.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        self.reference_row.columnconfigure(0, weight=1)
        self.reference_label = tk.Label(self.reference_row, fg=DIM, anchor="w")
        self.reference_label.grid(row=0, column=0, sticky="ew")
        self.swap_button = ttk.Button(self.reference_row, text="Swap", command=model.swap)
        self.swap_button.grid(row=0, column=1, padx=(10, 0))

        self.align_button = ttk.Button(frame, text="Align", style="Align.TButton", command=model.start)
        self.align_button.grid(row=3, column=0, sticky="ew", pady=(18, 0))
        ttk.Separator(frame).grid(row=4, column=0, sticky="ew", pady=18)

        position_row = ttk.Frame(frame)
        position_row.grid(row=5, column=0, sticky="ew")
        position_row.columnconfigure(0, weight=1)
        self.position_title = ttk.Label(position_row, font=self.heading_font)
        self.position_title.grid(row=0, column=0, sticky="w")
        self.update_button = ttk.Button(position_row, command=model.save)
        self.update_button.grid(row=0, column=1, padx=(10, 0))

        cards = ttk.Frame(frame)
        cards.grid(row=6, column=0, sticky="ew", pady=(10, 18))
        self.cards = {}
        self.enabled_cards = set()
        for column, edge in enumerate(SLOTS):
            cards.columnconfigure(column, weight=1, uniform="card")
            self.cards[edge] = self._card(cards, column, edge)

        footer = ttk.Frame(frame)
        footer.grid(row=7, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.status = tk.Label(footer, anchor="w", justify="left", wraplength=290, height=2)
        self.status.grid(row=0, column=0, sticky="ew")
        self.undo_button = ttk.Button(footer, text="Undo", command=model.undo)
        self.undo_button.grid(row=0, column=1, padx=(10, 0))

        root.bind("<Control-z>", lambda _event: self._undo_if_enabled())
        root.bind("<FocusIn>", lambda event: event.widget is root and model.refresh())
        model.listeners.append(self.update)
        self.update()

    def _card(self, parent, column, edge):
        card = tk.Frame(parent, highlightthickness=2, padx=6, pady=14)
        card.grid(row=0, column=column, sticky="nsew", padx=5)
        arrow = tk.Label(card, text=edge.arrow, font=self.arrow_font)
        name = tk.Label(card, text=edge.short_label, font=self.heading_font)
        caption = tk.Label(card, font=self.small_font)
        for label in (arrow, name, caption):
            label.pack()
        for widget in (card, arrow, name, caption):
            widget.bind("<Button-1>", lambda _event, edge=edge: self._on_card(edge))
        return card, (arrow, name, caption), caption

    def _on_card(self, edge):
        if edge not in self.enabled_cards:
            return
        saved = self.model.memory.layouts.get(edge) if self.model.memory else None
        current = self.model.current
        if saved is None and current is not None and current.reference_position == edge:
            self.model.save()
        else:
            self.model.restore(edge)

    def _undo_if_enabled(self):
        if self.model.calibration is None and self.model.can_undo and self.model.memory is not None:
            self.model.undo()

    @staticmethod
    def _enable(button, enabled):
        button.state(["!disabled"] if enabled else ["disabled"])

    def update(self):
        model = self.model
        reference, target, current = model.reference_display, model.target_display, model.current
        connected = model.memory is not None
        idle = model.calibration is None
        self.subtitle.config(text=f"{reference.label}  ·  {target.label}" if connected
                             else "Connect two displays in extended mode.")
        if model.can_swap:
            self.reference_row.grid()
        else:
            self.reference_row.grid_remove()
        if connected:
            self.reference_label.config(text=f"Reference display: {reference.label}")
        self._enable(self.swap_button, idle)
        self._enable(self.align_button, connected and idle)
        self.position_title.config(text=f"{reference.label} Position" if connected else "Position")

        stored_current = model.memory.layouts.get(current.reference_position) if connected and current else None
        if stored_current is not None and stored_current != current:
            self.update_button.config(text=f"Update {current.reference_position.short_label} Layout")
            self.update_button.grid()
        else:
            self.update_button.grid_remove()
        self._enable(self.update_button, idle)

        for edge, (card, labels, caption) in self.cards.items():
            saved = model.memory.layouts.get(edge) if connected else None
            active = current is not None and current.reference_position == edge
            can_save = active and saved is None
            in_use = saved is not None and current == saved
            caption.config(text="Click to save" if can_save else "In use" if in_use
                           else "Not saved" if saved is None else "Click to apply")
            enabled = idle and (saved is not None or can_save)
            (self.enabled_cards.add if enabled else self.enabled_cards.discard)(edge)
            background = CARD_ACTIVE_BACKGROUND if active else CARD_BACKGROUND
            card.config(bg=background, cursor="hand2" if enabled else "",
                        highlightbackground=CARD_ACTIVE_BORDER if active else CARD_BORDER)
            for label in labels:
                label.config(bg=background, fg="black" if enabled else DIM, cursor="hand2" if enabled else "")

        if current is None:
            hint = "Connect a display to save a layout."
        elif current.reference_position is RelativeEdge.TOP:
            hint = f"{model.position_label(current)}. Only Left, Below and Right can be saved."
        else:
            hint = model.position_label(current)
        self.status.config(text=model.error or model.status or hint, fg=ERROR if model.error else DIM)
        self._enable(self.undo_button, model.can_undo and connected and idle)
        if idle and connected and self.root.focus_get() is None:
            self.align_button.focus_set()  # the window lost focus while it was insensitive
