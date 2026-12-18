"""What the UI needs to know about each filter beyond core's defaults: labels and slider ranges."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ParamSpec:
    name: str
    label: str
    minimum: float
    maximum: float
    step: float
    integer: bool = False


KIND_LABELS = {
    "illumination": "Illumination correction",
    "sauvola": "Sauvola threshold",
    "otsu": "Otsu threshold",
    "adaptive": "Adaptive threshold",
    "despeckle": "Remove specks",
    "docentr": "DocEnTr (neural)",
    "showthrough": "Show-through removal",
}

GROUPS = [
    ("Light & threshold", ["illumination", "sauvola", "otsu", "adaptive", "despeckle"]),
    ("Neural", ["docentr"]),
    ("Recto / verso", ["showthrough"]),
]

SPECS = {
    "illumination": [ParamSpec("radius", "Radius", 5, 151, 2, True)],
    "sauvola": [ParamSpec("window", "Window", 11, 151, 2, True),
                ParamSpec("k", "Sensitivity (k)", 0.05, 0.6, 0.01)],
    "otsu": [],
    "adaptive": [ParamSpec("block", "Block", 11, 151, 2, True),
                 ParamSpec("c", "Offset (c)", 0, 30, 1, True)],
    "despeckle": [ParamSpec("min_area", "Min. area", 1, 200, 1, True)],
    "docentr": [ParamSpec("threshold", "Threshold", 0.1, 0.9, 0.01)],
    "showthrough": [ParamSpec("k", "Strength (k)", 0.0, 0.8, 0.01),
                    ParamSpec("sigma", "Blur (σ)", 1.0, 8.0, 0.5)],
}


def spec_for(kind: str, name: str) -> ParamSpec:
    return next(s for s in SPECS[kind] if s.name == name)
