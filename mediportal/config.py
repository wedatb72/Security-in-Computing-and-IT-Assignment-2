"""Layer configuration for MediPortal.

Each Defense-in-Depth (DiD) layer can be switched on or off independently, so
that the evaluation harness can test every combination of layers. The four
layers follow the Week 5 lecture: Application, Operating System, Database and
Data.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

LAYER_NAMES: tuple[str, ...] = ("app", "os", "db", "data")


@dataclass(frozen=True)
class Layers:
    """Which DiD layers are active. All False means the fully vulnerable portal."""

    app: bool = False
    os: bool = False
    db: bool = False
    data: bool = False

    @classmethod
    def parse(cls, spec: str) -> "Layers":
        """Build a configuration from a string such as "none", "all" or "app,db"."""
        spec = spec.strip().lower()
        if spec in ("", "none"):
            return cls()
        if spec == "all":
            return cls(app=True, os=True, db=True, data=True)
        names = {part.strip() for part in spec.split(",") if part.strip()}
        unknown = names - set(LAYER_NAMES)
        if unknown:
            raise ValueError(
                f"Unknown layer(s): {', '.join(sorted(unknown))}. "
                f"Valid layers are: {', '.join(LAYER_NAMES)}, or 'none' / 'all'."
            )
        return cls(**{name: (name in names) for name in LAYER_NAMES})

    @classmethod
    def all_combinations(cls) -> list["Layers"]:
        """Return all 2^4 = 16 layer configurations, from none to all."""
        return [cls(*flags) for flags in product((False, True), repeat=len(LAYER_NAMES))]

    def label(self) -> str:
        """Short human-readable label, e.g. "app+db" or "none"."""
        active = [name for name in LAYER_NAMES if getattr(self, name)]
        return "+".join(active) if active else "none"
