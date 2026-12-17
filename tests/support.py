from dispa.core.models import Display


def display(name, x, y, width, height, builtin=False, label=None, transform=0, primary=False):
    return Display(name=name, label=label or ("Laptop" if builtin else name), identity=f"make {name} serial",
                   is_builtin=builtin, x=x, y=y, width=width, height=height, physical_mm=(0, 0),
                   scale=1.0, transform=transform, is_primary=primary)


def laptop(x=0, y=0):
    return display("eDP-1", x, y, 1728, 1117, builtin=True, label="Laptop")


def monitor27(x=1728, y=0):
    return display("DP-1", x, y, 2560, 1440, label="27 4K")
