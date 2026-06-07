"""Input stack schema contract for model inference."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

from dtm_sr.application.errors import ApplicationError, ApplicationErrorCode

DEFAULT_INPUT_SCHEMA_PATH = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "model_cards"
    / "deepdem-fabdem-s2-v0.input_schema.json"
)
EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER: tuple[str, ...] = (
    "dem_base",
    "red",
    "green",
    "blue",
    "nir",
    "ndvi",
    "nodata_mask",
)
SUPPORTED_MODEL_INPUT_DTYPES: frozenset[str] = frozenset({"float32", "uint8"})
SUPPORTED_MASK_ROLES: frozenset[str] = frozenset({"continuous_input", "validity_mask"})


@dataclass(frozen=True, slots=True)
class InputChannelSpec:
    """One ordered channel in the model input stack."""

    index: int
    name: str
    display_name: str
    source: str
    target_resolution_m: float
    dtype: str
    unit: str
    scale: Mapping[str, Any] = field(default_factory=dict)
    mask: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.index < 1:
            raise _invalid_schema(
                "Channel index must be one-based and positive.",
                {"index": self.index, "channel": self.name},
            )
        object.__setattr__(self, "name", _required_text(self.name, "channel.name"))
        object.__setattr__(
            self,
            "display_name",
            _required_text(self.display_name, f"channels[{self.index}].display_name"),
        )
        object.__setattr__(
            self,
            "source",
            _required_text(self.source, f"channels[{self.index}].source"),
        )
        resolution = float(self.target_resolution_m)
        if resolution <= 0:
            raise _invalid_schema(
                "Channel target_resolution_m must be greater than zero.",
                {"index": self.index, "channel": self.name, "target_resolution_m": resolution},
            )
        object.__setattr__(self, "target_resolution_m", resolution)
        if self.dtype not in SUPPORTED_MODEL_INPUT_DTYPES:
            raise _invalid_schema(
                "Channel dtype is not supported by the input stack contract.",
                {
                    "index": self.index,
                    "channel": self.name,
                    "dtype": self.dtype,
                    "supported": sorted(SUPPORTED_MODEL_INPUT_DTYPES),
                },
            )
        object.__setattr__(self, "unit", _required_text(self.unit, f"channels[{self.index}].unit"))
        frozen_scale = MappingProxyType(dict(self.scale))
        frozen_mask = MappingProxyType(dict(self.mask))
        if not frozen_scale:
            raise _invalid_schema(
                "Channel scale contract must be declared.",
                {"index": self.index, "channel": self.name},
            )
        if not frozen_mask:
            raise _invalid_schema(
                "Channel mask contract must be declared.",
                {"index": self.index, "channel": self.name},
            )
        mask_role = frozen_mask.get("role")
        if mask_role not in SUPPORTED_MASK_ROLES:
            raise _invalid_schema(
                "Channel mask role is not supported by the input stack contract.",
                {
                    "index": self.index,
                    "channel": self.name,
                    "mask_role": mask_role,
                    "supported": sorted(SUPPORTED_MASK_ROLES),
                },
            )
        object.__setattr__(self, "scale", frozen_scale)
        object.__setattr__(self, "mask", frozen_mask)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> InputChannelSpec:
        """Build a channel spec from a JSON mapping."""
        try:
            return cls(
                index=_required_int(raw, "index"),
                name=_required_text(raw.get("name"), "channel.name"),
                display_name=_required_text(raw.get("display_name"), "channel.display_name"),
                source=_required_text(raw.get("source"), "channel.source"),
                target_resolution_m=_required_float(raw, "target_resolution_m"),
                dtype=_required_text(raw.get("dtype"), "channel.dtype"),
                unit=_required_text(raw.get("unit"), "channel.unit"),
                scale=_required_mapping(raw, "scale"),
                mask=_required_mapping(raw, "mask"),
            )
        except KeyError as exc:
            raise _invalid_schema(
                "Channel schema is missing a required field.",
                {"missing_field": str(exc)},
            ) from exc


@dataclass(frozen=True, slots=True)
class ModelInputSchema:
    """Versioned contract for the complete model input stack."""

    schema_version: str
    model_id: str
    model_version: str
    array_layout: str
    channel_axis: str
    channel_count: int
    channels: tuple[InputChannelSpec, ...]
    invariants: tuple[str, ...]
    raw_metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "schema_version",
            _required_text(self.schema_version, "schema_version"),
        )
        object.__setattr__(self, "model_id", _required_text(self.model_id, "model_id"))
        object.__setattr__(
            self,
            "model_version",
            _required_text(self.model_version, "model_version"),
        )
        if self.array_layout != "channels_first":
            raise _invalid_schema(
                "Only channels_first input layout is supported in the v0 contract.",
                {"array_layout": self.array_layout},
            )
        if self.channel_axis != "C":
            raise _invalid_schema(
                "Only channel axis C is supported in the v0 contract.",
                {"channel_axis": self.channel_axis},
            )
        if self.channel_count != len(self.channels):
            raise _invalid_schema(
                "Declared channel_count does not match channels length.",
                {"channel_count": self.channel_count, "actual": len(self.channels)},
            )
        if self.channel_count != 7:
            raise _invalid_schema(
                "The DeepDEM/FABDEM/Sentinel-2 v0 input contract must have exactly 7 channels.",
                {"channel_count": self.channel_count},
            )
        expected_indexes = tuple(range(1, self.channel_count + 1))
        actual_indexes = tuple(channel.index for channel in self.channels)
        if actual_indexes != expected_indexes:
            raise _invalid_schema(
                "Channel indexes must be contiguous and match their physical order.",
                {"expected_indexes": expected_indexes, "actual_indexes": actual_indexes},
            )
        names = self.channel_order
        if len(set(names)) != len(names):
            raise _invalid_schema(
                "Channel names must be unique.",
                {"channel_order": names},
            )
        if names != EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER:
            raise _invalid_schema(
                "Channel order does not match the DeepDEM/FABDEM/Sentinel-2 v0 contract.",
                {
                    "expected_channel_order": EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER,
                    "actual_channel_order": names,
                },
            )
        if any(channel.target_resolution_m != 10.0 for channel in self.channels):
            raise _invalid_schema(
                "All v0 input stack channels must target 10 m resolution.",
                {"channel_resolutions": self.channel_resolutions},
            )
        if "exactly_7_channels" not in self.invariants:
            raise _invalid_schema(
                "Schema invariants must include exactly_7_channels.",
                {"invariants": self.invariants},
            )
        object.__setattr__(self, "raw_metadata", MappingProxyType(dict(self.raw_metadata)))

    @property
    def channel_order(self) -> tuple[str, ...]:
        """Return the ordered channel names expected by the model."""
        return tuple(channel.name for channel in self.channels)

    @property
    def channel_resolutions(self) -> tuple[float, ...]:
        """Return target channel resolutions in physical order."""
        return tuple(channel.target_resolution_m for channel in self.channels)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> ModelInputSchema:
        """Build and validate a model input schema from a JSON mapping."""
        raw_channels = raw.get("channels")
        if not isinstance(raw_channels, Sequence) or isinstance(raw_channels, str):
            raise _invalid_schema(
                "Schema field channels must be a sequence of channel objects.",
                {"field": "channels"},
            )
        channels: list[InputChannelSpec] = []
        for raw_channel in raw_channels:
            if not isinstance(raw_channel, Mapping):
                raise _invalid_schema(
                    "Each channel entry must be an object.",
                    {"channel_entry_type": type(raw_channel).__name__},
                )
            channels.append(InputChannelSpec.from_mapping(raw_channel))
        raw_invariants = raw.get("invariants", ())
        if not isinstance(raw_invariants, Sequence) or isinstance(raw_invariants, str):
            raise _invalid_schema(
                "Schema field invariants must be a sequence of strings.",
                {"field": "invariants"},
            )
        invariants = tuple(_required_text(item, "invariants[]") for item in raw_invariants)
        return cls(
            schema_version=_required_text(raw.get("schema_version"), "schema_version"),
            model_id=_required_text(raw.get("model_id"), "model_id"),
            model_version=_required_text(raw.get("model_version"), "model_version"),
            array_layout=_required_text(raw.get("array_layout"), "array_layout"),
            channel_axis=_required_text(raw.get("channel_axis"), "channel_axis"),
            channel_count=_required_int(raw, "channel_count"),
            channels=tuple(channels),
            invariants=invariants,
            raw_metadata={key: value for key, value in raw.items() if key != "channels"},
        )

    @classmethod
    def from_json_file(cls, path: Path | str = DEFAULT_INPUT_SCHEMA_PATH) -> ModelInputSchema:
        """Load and validate a model input schema JSON file."""
        schema_path = Path(path)
        try:
            raw = json.loads(schema_path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise _invalid_schema(
                "Unable to read model input schema file.",
                {"path": str(schema_path)},
            ) from exc
        except json.JSONDecodeError as exc:
            raise _invalid_schema(
                "Model input schema file is not valid JSON.",
                {"path": str(schema_path), "line": exc.lineno, "column": exc.colno},
            ) from exc
        if not isinstance(raw, Mapping):
            raise _invalid_schema(
                "Model input schema root must be a JSON object.",
                {"path": str(schema_path)},
            )
        return cls.from_mapping(raw)


def load_default_input_schema() -> ModelInputSchema:
    """Load the canonical DeepDEM/FABDEM/Sentinel-2 v0 input schema."""
    return ModelInputSchema.from_json_file(DEFAULT_INPUT_SCHEMA_PATH)


def _required_text(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _invalid_schema(
            "Schema field must be a non-empty string.",
            {"field": field_name, "value_type": type(value).__name__},
        )
    return value.strip()


def _required_mapping(raw: Mapping[str, Any], field_name: str) -> Mapping[str, Any]:
    value = raw.get(field_name)
    if not isinstance(value, Mapping):
        raise _invalid_schema(
            "Schema field must be an object.",
            {"field": field_name, "value_type": type(value).__name__},
        )
    return MappingProxyType(dict(value))


def _required_int(raw: Mapping[str, Any], field_name: str) -> int:
    value = raw.get(field_name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise _invalid_schema(
            "Schema field must be an integer.",
            {"field": field_name, "value_type": type(value).__name__},
        )
    return value


def _required_float(raw: Mapping[str, Any], field_name: str) -> float:
    value = raw.get(field_name)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _invalid_schema(
            "Schema field must be numeric.",
            {"field": field_name, "value_type": type(value).__name__},
        )
    return float(value)


def _invalid_schema(message: str, details: Mapping[str, Any]) -> ApplicationError:
    return ApplicationError(
        ApplicationErrorCode.INVALID_MODEL_INPUT_SCHEMA,
        message,
        details,
        retryable=False,
    )
