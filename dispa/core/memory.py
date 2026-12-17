import json
import os
from pathlib import Path
from typing import Optional

from .models import AlignmentSpec, Display, RelativeEdge

SLOTS = (RelativeEdge.LEFT, RelativeEdge.BOTTOM, RelativeEdge.RIGHT)


def default_path() -> Path:
    config = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(config) / "dispa" / "layouts.json"


def pair_key(reference: Display, target: Display) -> str:
    """Identifies a reference and target monitor, rotation included, whichever port they are on."""
    return "|".join(f"{d.identity}#{d.transform}" for d in (reference, target))


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class LayoutMemory:
    """One saved layout per slot (reference on the left, below or right), for one monitor pair."""

    def __init__(self, pair: str, path: Optional[Path] = None) -> None:
        self.pair = pair
        self.path = path or default_path()
        self.layouts: dict[RelativeEdge, AlignmentSpec] = {}
        for entry in _read(self.path).get(pair, []):
            try:
                spec = AlignmentSpec.from_dict(entry)
            except (KeyError, TypeError, ValueError):
                continue
            if spec.reference_position in SLOTS:
                self.layouts[spec.reference_position] = spec

    def save(self, spec: AlignmentSpec) -> None:
        if spec.reference_position not in SLOTS:
            return
        updated = {**self.layouts, spec.reference_position: spec}
        stored = _read(self.path)
        stored[self.pair] = [s.to_dict() for s in updated.values()]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(stored, indent=2))
        temporary.replace(self.path)
        self.layouts = updated
