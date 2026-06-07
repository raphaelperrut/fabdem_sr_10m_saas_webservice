"""Tests for the DeepDEM/FABDEM/Sentinel-2 input stack schema contract."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from dtm_sr.application import (
    EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER,
    ApplicationError,
    ApplicationErrorCode,
    ModelInputSchema,
    load_default_input_schema,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_CARD_PATH = REPO_ROOT / "docs" / "model_cards" / "deepdem-fabdem-s2-v0.md"
INPUT_SCHEMA_PATH = REPO_ROOT / "docs" / "model_cards" / "deepdem-fabdem-s2-v0.input_schema.json"


def assert_application_error(
    exc_info: pytest.ExceptionInfo[ApplicationError],
    code: ApplicationErrorCode,
) -> None:
    assert exc_info.value.code is code
    assert exc_info.value.as_dict()["code"] == code.value


def channel_names_from_model_card() -> tuple[str, ...]:
    text = MODEL_CARD_PATH.read_text(encoding="utf-8")
    names: list[str] = []
    for line in text.splitlines():
        match = re.match(r"\|\s*([1-7])\s*\|\s*`([^`]+)`\s*\|", line)
        if match:
            names.append(match.group(2))
    return tuple(names)


def test_input_schema_has_exactly_7_channels() -> None:
    schema = load_default_input_schema()

    assert schema.channel_count == 7
    assert len(schema.channels) == 7
    assert schema.channel_order == EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
    assert schema.channel_resolutions == (10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 10.0)


def test_channel_order_matches_model_card() -> None:
    schema = load_default_input_schema()

    assert channel_names_from_model_card() == schema.channel_order


def test_input_schema_declares_scale_and_mask_for_every_channel() -> None:
    schema = load_default_input_schema()

    for channel in schema.channels:
        assert channel.scale
        assert channel.mask
        assert "role" in channel.mask


def test_input_schema_rejects_channel_order_change() -> None:
    raw = json.loads(INPUT_SCHEMA_PATH.read_text(encoding="utf-8"))
    channels = list(raw["channels"])
    channels[1], channels[2] = channels[2], channels[1]
    for physical_index, channel in enumerate(channels, start=1):
        channel["index"] = physical_index
    raw["channels"] = channels

    with pytest.raises(ApplicationError) as exc_info:
        ModelInputSchema.from_mapping(raw)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_MODEL_INPUT_SCHEMA)
    assert exc_info.value.details["actual_channel_order"] != (
        EXPECTED_DEEPDEM_FABDEM_S2_V0_CHANNEL_ORDER
    )


def test_input_schema_rejects_missing_channel() -> None:
    raw = json.loads(INPUT_SCHEMA_PATH.read_text(encoding="utf-8"))
    raw["channels"] = raw["channels"][:-1]

    with pytest.raises(ApplicationError) as exc_info:
        ModelInputSchema.from_mapping(raw)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_MODEL_INPUT_SCHEMA)


def test_input_schema_rejects_missing_mask_contract() -> None:
    raw = json.loads(INPUT_SCHEMA_PATH.read_text(encoding="utf-8"))
    del raw["channels"][0]["mask"]

    with pytest.raises(ApplicationError) as exc_info:
        ModelInputSchema.from_mapping(raw)

    assert_application_error(exc_info, ApplicationErrorCode.INVALID_MODEL_INPUT_SCHEMA)
