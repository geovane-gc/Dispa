# Contributing to Dispa

Bug reports, fixes and support for more compositors are welcome.

## Report a bug

Open an issue with the **Bug report** form. Include your operating system, your compositor on Linux, both displays' resolutions and scaling, and what Dispa showed.

## Change the code

1. Fork the repository and create a branch from `main`.
2. Make the change. Keep the code in `dispa/core` and `dispa/model.py` free of platform code: each platform has its own backend (`dispa/hyprland.py`, `dispa/windows.py`) and UI (`dispa/ui`, `dispa/tkui`).
3. Add or update tests in `tests/`, then run them:

   ```sh
   python -m unittest discover -s tests -t .
   ```

4. Open a pull request against `main` and describe how you tested the change on real displays.

The tests must pass on Linux and Windows before a pull request can merge, and a maintainer must approve it. Pull requests are squash-merged, so the pull request title becomes the commit message.

## Code of conduct

By taking part, you agree to follow the [code of conduct](CODE_OF_CONDUCT.md).
