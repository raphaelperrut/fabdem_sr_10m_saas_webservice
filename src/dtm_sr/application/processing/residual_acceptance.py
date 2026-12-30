"""Shared residual safety contract for tile contributions and final composition."""

from __future__ import annotations

import math

from dtm_sr.application.ports import ModelOutput

DEFAULT_MAX_ABS_RESIDUAL_M = 50.0


def accepts_residual_contribution(value: float, max_abs_residual_m: float) -> bool:
    """Accept finite values including both endpoints of the configured guard."""
    return math.isfinite(value) and abs(value) <= max_abs_residual_m


def is_absolute_dem_output(output: ModelOutput) -> bool:
    """Preserve the existing absolute/fake model pass-through semantics."""
    semantics = str(output.metadata.get("output_semantics", "")).lower()
    return semantics in {"absolute_dem_meters", "dem_meters", "absolute_dem"} or (
        output.model_id.startswith("fake-")
    )
