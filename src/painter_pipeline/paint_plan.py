from __future__ import annotations

import math
from dataclasses import dataclass


BASE_LONG_EDGE = 900


@dataclass(frozen=True)
class PaintPass:
    diameter: float
    budget: int
    rounds: int
    brush: str
    layer: str

    @property
    def filename(self) -> str:
        return f"pass_{self.diameter:g}.png"


# The six stages used by upstream examples/oil_from_blank.py, starting at its
# 900-pixel reference size.
BASE_PASSES: tuple[tuple[float, int, int, str, str], ...] = (
    (70.0, 300, 3, "oil_flat", "01 ground"),
    (34.0, 800, 3, "oil_flat", "01 ground"),
    (17.0, 1650, 3, "oil_flat", "02 form"),
    (9.0, 3600, 3, "oil_flat", "02 form"),
    (5.0, 5200, 3, "oil_flat", "03 detail"),
    (3.0, 6200, 3, "oil_impasto", "04 accents"),
)


def scaled_passes(max_side: int, *, base_long_edge: int = BASE_LONG_EDGE) -> list[PaintPass]:
    """Scale brush sizes and stroke budgets for a larger reference.

    Both grow by sqrt(scale): relative brush size decreases modestly (adding
    detail), while total stroke area and runtime grow roughly with pixel area.
    At the original 900-pixel long edge this reproduces the upstream passes
    exactly.
    """
    if max_side < 256:
        raise ValueError("max_side must be at least 256 pixels")
    scale = max_side / float(base_long_edge)
    tuning = math.sqrt(scale)
    return [
        PaintPass(
            diameter=round(diameter * tuning, 4),
            budget=max(1, int(round(budget * tuning))),
            rounds=rounds,
            brush=brush,
            layer=layer,
        )
        for diameter, budget, rounds, brush, layer in BASE_PASSES
    ]

