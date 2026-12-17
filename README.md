# Dispa

Dispa lines up two displays at a point you choose, so the pointer crosses between them where the screens physically meet. This fork runs on Linux under Hyprland. The original macOS app is [MichaelYuhe/Dispa](https://github.com/MichaelYuhe/Dispa).

## Requirements

- Hyprland with exactly two enabled displays in extended mode, not mirrored.
- Python 3.10 or later.
- PyGObject, GTK 4 and gtk4-layer-shell from your distribution. On Arch:

  ```sh
  sudo pacman -S python-gobject gtk4 gtk4-layer-shell
  ```

On Omarchy, Dispa saves each layout through Omarchy's monitor settings, so it survives a restart. On other Hyprland setups, a layout lasts until Hyprland reloads its config.

## Run

Clone the repository and start Dispa from the project root:

```sh
git clone https://github.com/geovane-gc/Dispa.git
cd Dispa
python -m dispa
```

To start Dispa from the app launcher, install pipx, then the `dispa` command and the desktop entry. On Arch:

```sh
sudo pacman -S python-pipx
pipx install --system-site-packages .
install -Dm644 dispa.desktop ~/.local/share/applications/dispa.desktop
```

`--system-site-packages` lets the `dispa` command use the PyGObject that your distribution installed. The desktop entry runs `dispa`, so `~/.local/bin` must be on your `PATH`.

## Choose the reference display

Dispa keeps one display in place, the reference, and moves the other. A laptop's built-in panel is always the reference. With two external displays, the window names the current reference. Click **Swap** to use the other display.

## Align your displays

1. Click **Align**. Both displays dim, and the pointer moves to the center of the display that will move.
2. On the reference display, a crosshair marks a point. Move it with the arrow keys or the scroll wheel. Press **Space** to center it.
3. On the other display, move the pointer to the edge nearest the reference display. A guide line follows the pointer along that edge.
4. Line up the guide with the crosshair, then click. Dispa moves the display so the two lines meet. Press **Esc** to cancel.

To restore the previous layout, click **Undo** or press **Ctrl+Z**.

## Save and reuse a layout

Under **Position**, which carries the reference display's name, click **Click to save** on the highlighted card. The cards describe where the reference display sits relative to the other display. For example, choose **Below** when the other display is above the reference.

Dispa remembers one layout each for **Left**, **Below** and **Right**, for each pair of displays. When you reconnect the displays, click a saved card to apply it. Layouts are stored in `~/.config/dispa/layouts.json`.

## Test

```sh
python -m unittest discover
```
