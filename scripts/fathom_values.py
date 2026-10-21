"""User-confirmed Fathom storage semantics; never use for reference DEMs."""

from dataclasses import dataclass

import numpy as np

SCALE_CONTRACT = {
    "policy": "USER_CONFIRMED_DIVIDE_BY_100",
    "rule_source": "USER_CONFIRMED_OPERATIONAL_RULE",
    "raw_domain": "FATHOM_STORED_VALUES",
    "output_domain": "METERS_OPERATIONAL",
    "factor": 0.01,
    "divisor": 100.0,
    "application_count": 1,
    "mask_before_scale": True,
    "round_decimals": 2,
    "output_dtype": "float32",
    "metadata_scale_is_not_applied_in_addition": True,
    "formula": "np.round(raw_valid.astype(np.float32) / np.float32(100.0), 2).astype(np.float32)",
}


@dataclass(frozen=True)
class FathomValues:
    values: np.ndarray
    valid: np.ndarray
    domain: str = "RAW"
    application_count: int = 0


def metadata_scale_conflict(scales=(1.0,), offsets=(0.0,)):
    # A declared 0.01 scale is corroboration, never another multiplication.
    return any(s not in (1.0, 0.01) for s in scales) or any(o != 0.0 for o in offsets)


def convert_fathom_raw_to_meters(data, *, nodata=None, scales=(1.0,), offsets=(0.0,)):
    """Mask in RAW domain, convert valid samples once, round2, keep invalid NaN."""
    if not isinstance(data, FathomValues) or data.domain != "RAW" or data.application_count != 0:
        raise ValueError("Fathom conversion accepts only RAW with zero scale applications")
    if metadata_scale_conflict(scales, offsets):
        raise ValueError("FATHOM_METADATA_SCALE_CONFLICT")
    raw = np.asarray(data.values)
    valid = np.asarray(data.valid, dtype=bool).copy()
    if raw.shape != valid.shape:
        raise ValueError("Fathom raw/mask shape mismatch")
    valid &= np.isfinite(raw)
    if nodata is not None:
        valid &= raw != nodata
    output = np.full(raw.shape, np.nan, dtype=np.float32)
    output[valid] = np.round(raw[valid].astype(np.float32) / np.float32(100.0), 2)
    if not np.isfinite(output[valid]).all():
        raise ValueError("Fathom conversion overflow")
    return FathomValues(output, valid, "METERS", 1)
