import os
import sys

LAYER_SHELL = "libgtk4-layer-shell.so.0"


def main():
    if sys.platform == "win32":
        from .app_windows import main as run_windows
        return run_windows()
    # gtk4-layer-shell must load before libwayland-client, which Python's gi imports pull in.
    preload = os.environ.get("LD_PRELOAD", "")
    if "gtk4-layer-shell" not in preload:
        os.environ["LD_PRELOAD"] = f"{LAYER_SHELL}:{preload}" if preload else LAYER_SHELL
        os.execv(sys.executable, [sys.executable, "-m", "dispa", *sys.argv[1:]])
    from .app import main as run
    return run()


if __name__ == "__main__":
    sys.exit(main())
