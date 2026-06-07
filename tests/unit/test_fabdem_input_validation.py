from __future__ import annotations

from pathlib import Path

import pytest

from dtm_sr.application.ports import RasterBandStatistics, RasterInspection
from dtm_sr.application.validation import (
    FabdemInputValidator,
    InputValidationIssueCode,
    InputValidationPolicy,
    InputValidationSeverity,
)
from dtm_sr.domain import DomainError, DomainErrorCode, NodataPolicy, RasterSpec


class _FakeRasterInspector:
    def __init__(self, inspection: RasterInspection) -> None:
        self._inspection = inspection
        self.calls = 0

    def inspect(self, path: Path) -> RasterInspection:
        self.calls += 1
        return self._inspection


class _FailingRasterInspector:
    def __init__(self, error: DomainError) -> None:
        self._error = error

    def inspect(self, path: Path) -> RasterInspection:
        raise self._error


def _inspection(
    *,
    resolution: tuple[float, float] = (30.0, 30.0),
    bounds: tuple[float, float, float, float] = (0.0, 0.0, 300.0, 300.0),
    nodata_ratio: float = 0.10,
    nodata_value: float | None = -9999.0,
    driver: str = "GTiff",
) -> RasterInspection:
    width = 10
    height = 10
    spec = RasterSpec(
        crs="EPSG:31983",
        transform=(resolution[0], 0.0, bounds[0], 0.0, -resolution[1], bounds[3]),
        width=width,
        height=height,
        resolution=resolution,
        bounds=bounds,
        nodata_policy=NodataPolicy(
            nodata_value=nodata_value,
            nodata_ratio=nodata_ratio,
        ),
    )
    return RasterInspection(
        spec=spec,
        dtype="float32",
        band_count=1,
        statistics=RasterBandStatistics(
            band_index=1,
            min_value=100.0,
            max_value=120.0,
            mean_value=110.0,
            valid_pixel_count=90,
            nodata_pixel_count=10,
            total_pixel_count=100,
        ),
        driver=driver,
    )


def _write_placeholder(path: Path, size_bytes: int = 128) -> Path:
    path.write_bytes(b"0" * size_bytes)
    return path


def test_accepts_small_valid_fixture(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_small.tif")
    inspector = _FakeRasterInspector(_inspection())
    validator = FabdemInputValidator(
        inspector,
        InputValidationPolicy(max_area_square_units=100_000.0, max_nodata_ratio=0.50),
    )

    report = validator.validate(path)

    assert report.accepted is True
    assert report.inspection is not None
    assert report.errors == ()
    assert report.warnings == ()
    assert inspector.calls == 1


def test_rejects_area_above_limit(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_large.tif")
    inspector = _FakeRasterInspector(_inspection(bounds=(0.0, 0.0, 1_000.0, 1_000.0)))
    validator = FabdemInputValidator(
        inspector,
        InputValidationPolicy(max_area_square_units=100_000.0),
    )

    report = validator.validate(path)

    assert report.accepted is False
    assert [issue.code for issue in report.errors] == [InputValidationIssueCode.AREA_TOO_LARGE]
    assert report.errors[0].severity is InputValidationSeverity.ERROR


def test_rejects_excessive_nodata_ratio(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_nodata.tif")
    inspector = _FakeRasterInspector(_inspection(nodata_ratio=0.85))
    validator = FabdemInputValidator(
        inspector,
        InputValidationPolicy(max_nodata_ratio=0.40),
    )

    report = validator.validate(path)

    assert report.accepted is False
    assert [issue.code for issue in report.errors] == [
        InputValidationIssueCode.NODATA_RATIO_TOO_HIGH
    ]


def test_warns_for_resolution_outside_tolerance(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_resolution.tif")
    inspector = _FakeRasterInspector(_inspection(resolution=(24.0, 30.0)))
    validator = FabdemInputValidator(
        inspector,
        InputValidationPolicy(
            expected_resolution=(30.0, 30.0),
            resolution_tolerance=(1.0, 1.0),
        ),
    )

    report = validator.validate(path)

    assert report.accepted is True
    assert report.errors == ()
    assert [issue.code for issue in report.warnings] == [
        InputValidationIssueCode.UNEXPECTED_RESOLUTION
    ]
    assert report.warnings[0].severity is InputValidationSeverity.WARNING


def test_rejects_unsupported_extension_before_inspection(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_small.txt")
    inspector = _FakeRasterInspector(_inspection())
    validator = FabdemInputValidator(inspector)

    report = validator.validate(path)

    assert report.accepted is False
    assert [issue.code for issue in report.errors] == [
        InputValidationIssueCode.UNSUPPORTED_EXTENSION
    ]
    assert inspector.calls == 0


def test_rejects_unsupported_raster_driver(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_small.tif")
    inspector = _FakeRasterInspector(_inspection(driver="JPEG"))
    validator = FabdemInputValidator(inspector)

    report = validator.validate(path)

    assert report.accepted is False
    assert [issue.code for issue in report.errors] == [
        InputValidationIssueCode.UNSUPPORTED_RASTER_FORMAT
    ]


def test_rejects_file_above_size_limit(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_large_file.tif", size_bytes=32)
    inspector = _FakeRasterInspector(_inspection())
    validator = FabdemInputValidator(inspector, InputValidationPolicy(max_file_size_bytes=16))

    report = validator.validate(path)

    assert report.accepted is False
    assert [issue.code for issue in report.errors] == [InputValidationIssueCode.FILE_TOO_LARGE]
    assert inspector.calls == 0


def test_warns_when_nodata_is_missing(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_without_nodata.tif")
    inspector = _FakeRasterInspector(_inspection(nodata_value=None, nodata_ratio=0.0))
    validator = FabdemInputValidator(inspector)

    report = validator.validate(path)

    assert report.accepted is True
    assert [issue.code for issue in report.warnings] == [InputValidationIssueCode.MISSING_NODATA]


def test_policy_rejects_invalid_file_size_limit() -> None:
    with pytest.raises(ValueError, match="max_file_size_bytes"):
        InputValidationPolicy(max_file_size_bytes=0)


def test_policy_rejects_invalid_area_limit() -> None:
    with pytest.raises(ValueError, match="max_area_square_units"):
        InputValidationPolicy(max_area_square_units=0.0)


def test_policy_rejects_invalid_nodata_limit() -> None:
    with pytest.raises(ValueError, match="max_nodata_ratio"):
        InputValidationPolicy(max_nodata_ratio=1.5)


def test_policy_rejects_extension_without_dot() -> None:
    with pytest.raises(ValueError, match="allowed_extensions"):
        InputValidationPolicy(allowed_extensions=("tif",))


def test_maps_missing_crs_to_blocking_validation_error(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_without_crs.tif")
    inspector = _FailingRasterInspector(
        DomainError(
            DomainErrorCode.INVALID_CRS,
            "CRS must be a non-empty string.",
            {"field": "crs"},
        )
    )
    validator = FabdemInputValidator(inspector)

    report = validator.validate(path)

    assert report.accepted is False
    assert [issue.code for issue in report.errors] == [InputValidationIssueCode.MISSING_CRS]
    assert report.inspection is None


def test_validation_report_as_dict_separates_errors_and_warnings(tmp_path: Path) -> None:
    path = _write_placeholder(tmp_path / "fabdem_resolution.tif")
    inspector = _FakeRasterInspector(_inspection(resolution=(24.0, 30.0)))
    validator = FabdemInputValidator(
        inspector,
        InputValidationPolicy(resolution_tolerance=(1.0, 1.0)),
    )

    report_dict = validator.validate(path).as_dict()

    assert report_dict["accepted"] is True
    assert report_dict["errors"] == []
    assert report_dict["warnings"][0]["code"] == "UNEXPECTED_RESOLUTION"
