"""PyInstaller entry point: starts the Windows app without the Linux LD_PRELOAD re-exec in dispa.__main__."""
from dispa.app_windows import main

if __name__ == "__main__":
    main()
