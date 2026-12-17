# Dispa

Dispa lines up two displays at a point you choose, so the pointer crosses between them where the screens physically meet. This fork runs on Linux under Hyprland and on Windows 10 and 11. The original macOS app is [MichaelYuhe/Dispa](https://github.com/MichaelYuhe/Dispa).

**Download for Windows:** [Dispa-Setup-0.1.0.exe](https://github.com/geovane-gc/Dispa/releases/download/v0.1.0/Dispa-Setup-0.1.0.exe) or the [portable zip](https://github.com/geovane-gc/Dispa/releases/download/v0.1.0/Dispa-0.1.0-windows-portable.zip). Other versions are on the [releases page](https://github.com/geovane-gc/Dispa/releases). On Linux, follow [Run](#run).

<p align="center"><img src="docs/screenshots/main-window.png" width="410" alt="Dispa's main window: an Align button, three cards to save a layout for Left, Below and Right, and an Undo button"></p>

## Requirements

- Exactly two enabled displays in extended mode, not mirrored.
- Python 3.10 or later.
- Linux only: Hyprland, and PyGObject, GTK 4 and gtk4-layer-shell from your distribution. On Arch:

  ```sh
  sudo pacman -S python-gobject gtk4 gtk4-layer-shell
  ```

- Windows only: tkinter, which the python.org installer includes. Dispa needs no other packages.

Linux only: on Omarchy, Dispa saves each layout through Omarchy's monitor settings, so it survives a restart. On other Hyprland setups, a layout lasts until Hyprland reloads its config.

Windows only: Windows keeps the layout in its display settings, so it survives a restart.

## Install on Windows

1. Download `Dispa-Setup-<version>.exe` from the [latest release](https://github.com/geovane-gc/Dispa/releases/latest) and run it. It installs for your user only and needs no administrator rights. To install for all users, choose that option in the first dialog. Tick **Create a desktop shortcut** if you want one.
2. Windows may show **Windows protected your PC**. This is expected, because Dispa is not signed yet. Click **More info**, then **Run anyway**.
3. Start Dispa from the Start menu. To remove it, use **Settings > Apps > Installed apps**.

To check the download, download `SHA256SUMS` from the same release and compare the hash it lists for the installer with the one PowerShell prints:

```powershell
Get-FileHash .\Dispa-Setup-<version>.exe -Algorithm SHA256
```

If you prefer not to install, download `Dispa-<version>-windows-portable.zip`, extract it anywhere and run `Dispa.exe`. This needs neither Python nor tkinter. To run Dispa from the source code instead, follow **Run** below.

## Run

Clone the repository and start Dispa from the project root:

```sh
git clone https://github.com/geovane-gc/Dispa.git
cd Dispa
python -m dispa
```

On Windows, run `py -m dispa` instead of `python -m dispa`. Run `pythonw -m dispa` to start it without a console window.

Linux only: to start Dispa from the app launcher, install pipx, then the `dispa` command and the desktop entry. On Arch:

```sh
sudo pacman -S python-pipx
pipx install --system-site-packages .
install -Dm644 dispa.desktop ~/.local/share/applications/dispa.desktop
```

`--system-site-packages` lets the `dispa` command use the PyGObject that your distribution installed. The desktop entry runs `dispa`, so `~/.local/bin` must be on your `PATH`.

## Choose the reference display

Dispa keeps one display in place, the reference, and moves the other. A laptop's built-in panel is always the reference. With two external displays, the window names the current reference. Click **Swap** to use the other display.

Windows only: Windows keeps the primary display at the top left corner of the desktop, so it cannot move. When the display to move is the primary display, Dispa moves the other display instead, which gives the same result.

## Align your displays

1. Click **Align**. Both displays dim, and the pointer moves to the center of the display that will move.
2. On the reference display, a crosshair marks a point. Move it with the arrow keys or the scroll wheel. Press **Space** to center it.
3. On the other display, move the pointer to the edge nearest the reference display. A guide line follows the pointer along that edge.
4. Line up the guide with the crosshair, then click. Dispa moves the display so the two lines meet. Press **Esc** to cancel.

Before you click, the two lines usually sit at different heights. Here the crosshair is at 60% of the laptop's height, and the guide follows the pointer along the external display's left edge:

![Alignment overlays on a laptop and an external display. The laptop's horizontal line and the external display's guide are at different heights.](docs/screenshots/align-before.png)

After you click, Dispa moves the external display so that the two lines meet, and the pointer crosses the edge at that height:

![The same overlays after Dispa moved the external display. The two lines now form one straight line across both displays.](docs/screenshots/align-after.png)

To restore the previous layout, click **Undo** or press **Ctrl+Z**.

## Save and reuse a layout

Under **Position**, which carries the reference display's name, click **Click to save** on the highlighted card. The cards describe where the reference display sits relative to the other display. For example, choose **Below** when the other display is above the reference.

Dispa remembers one layout each for **Left**, **Below** and **Right**, for each pair of displays. When you reconnect the displays, click a saved card to apply it. Layouts are stored in `~/.config/dispa/layouts.json`, which on Windows is `.config\dispa\layouts.json` in your user folder.

## Test

```sh
python -m unittest discover
```

## Release

Maintainers: update `version` in `pyproject.toml`, then push a tag named `vX.Y.Z`:

```sh
git tag vX.Y.Z
git push origin vX.Y.Z
```

The **release** workflow builds the Windows installer and the portable zip, tests the installer, and creates a draft release with `SHA256SUMS`. Review the draft on GitHub, then publish it.

## License

Dispa is released under the [MIT License](LICENSE). The original macOS app is copyright Yuhang, and this fork keeps that notice. The Windows installer installs the license as `LICENSE.txt` next to `Dispa.exe`.
