"""Offline mathematical guarantees, forensic identity and bounded raster IO."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import Window

from dtm_sr.infrastructure.raster import real_input_alignment as production
from dtm_sr.infrastructure.raster.sr_base_sensitivity_diagnostics import (
    EPSILONS,
    HISTORICAL_EVIDENCE_SCHEMA,
    STRUCTURAL_LIMITATION,
    GuaranteeCounts,
    HistoricalBase,
    LegacyBase,
    correction_distribution,
    critical_epsilon,
    diagnose_base_sensitivity,
    forensic_inventory,
    mae_envelope,
    minimum_base_correction,
    ordering_bounds,
    perturbed_components,
    primary_hash,
    terrain_envelopes,
    validate_historical_artifact,
    validate_reference,
)
from dtm_sr.infrastructure.raster.sr_decomposition_diagnostics import (
    diagnose_decomposition,
    interaction_classes,
)
from dtm_sr.infrastructure.raster.sr_diagnostics import StreamingStatistics, _identity
from dtm_sr.infrastructure.raster.sr_geomorphic_diagnostics import LABELS


def raster(path: Path, values: Any, **options: Any) -> Path:
    array = np.asarray(values, dtype="float64")
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        count=1,
        width=array.shape[1],
        height=array.shape[0],
        dtype="float64",
        crs="EPSG:32722",
        transform=options.pop("transform", from_origin(500000, 7000000, 10, 10)),
        **options,
    ) as dataset:
        dataset.write(array, 1)
    return path


def inputs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    sr = raster(tmp_path / "sr.tif", np.full((9, 11), 103.0))
    q = raster(tmp_path / "q.tif", np.full((9, 11), 102.0))
    source = raster(
        tmp_path / "source.tif",
        np.full((81, 81), 10000.0),
        transform=from_origin(499000, 7001000, 30, 30),
    )
    diagnose_decomposition(
        sr,
        q,
        source,
        tmp_path / "prior",
        source_dem_vertical_scale=0.01,
        block_size=4,
        sample_size=100,
    )
    return sr, q, source, tmp_path / "prior/decomposition_diagnosis.json"


def run(tmp_path: Path, **options: Any) -> dict[str, Any]:
    sr, q, source, prior = inputs(tmp_path)
    return diagnose_base_sensitivity(
        sr,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        reference_diagnosis_path=prior,
        block_size=4,
        sample_size=100,
        search_roots=(),
        **options,
    )


def identities(sr: Path, q: Path, source: Path) -> dict[str, Any]:
    return {"sr": _identity(sr), "baseline": _identity(q), "source_dem": _identity(source)}


def historical_evidence(
    path: Path, ids: dict[str, Any], values: Any, band: int = 1
) -> dict[str, Any]:
    with rasterio.open(ids["sr"]["path"]) as sr:
        profile = dict(sr.profile, count=band)
    with rasterio.open(path, "w", **profile) as writer:
        for index in range(1, band + 1):
            writer.write(np.asarray(values, dtype=float), index)
            writer.set_band_description(index, "dem_base" if index == band else "other_channel")
            writer.update_tags(index, unit="m")
    evidence = {
        "schema_version": HISTORICAL_EVIDENCE_SCHEMA,
        "sr_sha256": primary_hash(ids["sr"]),
        "source_dem_sha256": primary_hash(ids["source_dem"]),
        "artifact_path": str(path),
        "artifact_sha256": primary_hash(_identity(path)),
        "job_id": "synthetic_historical_job",
        "code_revision": "synthetic_preserved_revision",
        "artifact_role": "final_composition_base_before_residual",
        "source_vertical_scale": 0.01,
        "vertical_unit": "m",
        "preprocessing": "mask, scale 0.01, round 2, bilinear",
        "mask_policy": "preserved valid mask",
        "nodata_policy": "declared source validity",
        "base_band": band,
    }
    evidence["execution_artifacts"] = {
        role: {"job_id": evidence["job_id"], "sha256": digest}
        for role, digest in (
            ("source_dem", evidence["source_dem_sha256"]),
            ("observed_sr", evidence["sr_sha256"]),
            ("composition_base", evidence["artifact_sha256"]),
        )
    }
    return evidence


def test_perturbation_identities_and_invariant_total() -> None:
    b, i, r, e = (
        np.array([0.25, -2.0, 4.0]),
        np.array([1.0, -2, 3]),
        np.array([-2.0, 4, 1]),
        np.array([0.1, -0.2, 0.5]),
    )
    q, c = b - i, b + r
    changed = perturbed_components(c, q, b, e)
    np.testing.assert_allclose(changed["B_star"], b + e)
    np.testing.assert_allclose(changed["I_star"], i + e)
    np.testing.assert_allclose(changed["R_star"], r - e)
    np.testing.assert_allclose(changed["T"], i + r)
    np.testing.assert_allclose(changed["T"], changed["I_star"] + changed["R_star"])


@pytest.mark.parametrize("epsilon", EPSILONS)
def test_mae_bounds_for_spatially_varying_adversarial_errors(epsilon: float) -> None:
    rng = np.random.default_rng(42)
    residual = rng.normal(size=1000)
    interpolation = rng.uniform(-2, 2, size=1000)
    bounds = mae_envelope(
        float(np.abs(residual).mean()), float(np.abs(interpolation).mean()), epsilon
    )
    for error in (
        np.full(1000, epsilon),
        np.full(1000, -epsilon),
        np.sign(residual) * epsilon,
        -np.sign(interpolation) * epsilon,
    ):
        for key, changed in (("R", residual - error), ("I", interpolation + error)):
            mae = np.abs(changed).mean()
            assert bounds[f"lower_MAE_{key}"] - 1e-14 <= mae <= bounds[f"upper_MAE_{key}"] + 1e-14


def test_critical_epsilon_and_strict_equality() -> None:
    assert critical_epsilon(3.0, 1.0) == 1
    assert critical_epsilon(1.0, 1.0) is None
    assert critical_epsilon(None, 1.0) is None
    assert mae_envelope(3, 1, 0.99)["R_MAE_guaranteed_greater_than_I"] is True
    assert mae_envelope(3, 1, 1)["R_MAE_guaranteed_greater_than_I"] is False
    assert mae_envelope(0, 0, 2)["lower_MAE_R"] == 0
    assert mae_envelope(None, None, 1)["lower_MAE_R"] is None
    assert critical_epsilon(1.1024239172226589, 0.21440411257613676) == pytest.approx(
        0.4440099023232611
    )


def test_guaranteed_dominance_strict_bounds_and_not_changed() -> None:
    epsilon, tolerance = 0.5, 0.125
    margin = 2 * epsilon + tolerance
    residual = np.array([2.0, 0, margin, np.nextafter(margin, np.inf)])
    interpolation = np.array([0.0, 2, 0, 0])
    stats = GuaranteeCounts((epsilon,), tolerance)
    stats.update(residual + interpolation, interpolation, residual)
    row = stats.report()[0]["dominance"]
    assert row["guaranteed_residual_dominant"]["count"] == 2
    assert row["guaranteed_interpolation_dominant"]["count"] == 1
    assert row["not_guaranteed"]["count"] == 1
    # A not-guaranteed pixel can retain its original class for e=0.
    assert (
        interaction_classes(residual + interpolation, interpolation, residual, tolerance)[
            "dominance"
        ][2]
        == 0
    )


def test_guarantees_hold_for_all_sampled_spatial_errors() -> None:
    i = np.array([-4.0, 1, 4, 0.2, 0])
    r = np.array([1.0, -5, 1, -0.2, 0])
    t = i + r
    epsilon, tolerance = 0.25, 0.01
    guaranteed_r = np.abs(r) - np.abs(i) > 2 * epsilon + tolerance
    guaranteed_i = np.abs(i) - np.abs(r) > 2 * epsilon + tolerance
    for error in np.linspace(-epsilon, epsilon, 101):
        observed = interaction_classes(t, i + error, r - error, tolerance)["dominance"]
        assert np.all(observed[guaranteed_r] == 0)
        assert np.all(observed[guaranteed_i] == 1)


def test_toward_away_and_not_guaranteed() -> None:
    i = np.array([2.0, 1, 1])
    t = np.array([0.0, 4, 1])
    stats = GuaranteeCounts((0.1, 0.5, 1.0), 0.01)
    stats.update(t, i, t - i)
    for row in stats.report():
        assert row["baseline_direction"]["guaranteed_toward_baseline"]["count"] == 1
        assert row["baseline_direction"]["guaranteed_away_from_baseline"]["count"] == 1
        assert row["baseline_direction"]["not_guaranteed"]["count"] == 1
        epsilon = row["epsilon_m"]
        for error in np.linspace(-epsilon, epsilon, 51):
            classes = interaction_classes(t, i + error, t - i - error, 0.01)
            assert classes["direction"][0] == 0
            assert classes["direction"][1] == 1


@pytest.mark.parametrize("name", ["slope", "roughness"])
def test_adjacent_ordering_robust_and_not_robust(name: str) -> None:
    lower = {"class": f"{name}_low", "mean_abs_R": 1.0}
    higher = {"class": f"{name}_high", "mean_abs_R": 2.0}
    result = ordering_bounds(lower, higher, (0.25, 0.5, 1.0))
    assert result["epsilon_critical_ordering"] == 0.5
    assert [e["ordering_guaranteed"] for e in result["envelopes"]] == [True, False, False]
    lower["mean_abs_R"] = None
    assert ordering_bounds(lower, higher, (0.1,))["envelopes"][0]["ordering_guaranteed"] is None


def test_valley_ordering_critical_threshold() -> None:
    valley = {"class": "valley_like_context", "mean_abs_R": 0.8114453513394893}
    other = {"class": "other_terrain", "mean_abs_R": 1.1415454769594293}
    result = ordering_bounds(valley, other, (0.1, 0.25))
    assert result["epsilon_critical_ordering"] == pytest.approx(0.16505006280997)
    assert [e["ordering_guaranteed"] for e in result["envelopes"]] == [True, False]


def test_terrain_reused_classes_no_forced_ordering(tmp_path: Path) -> None:
    _, _, _, prior = inputs(tmp_path)
    reference = json.loads(prior.read_text(encoding="utf-8"))
    result = terrain_envelopes(reference, EPSILONS)
    assert [c["class"] for c in result["slope_sensitivity"]["classes"]] == list(LABELS["slope"])
    assert result["slope_sensitivity"]["all_adjacent_ordering"][0]["guaranteed"] is False
    reference["slope_decomposition"]["classes"][0]["class"] = "invented_slope"
    with pytest.raises(ValueError, match="classes"):
        terrain_envelopes(reference, EPSILONS)


def test_extreme_and_last_row_minimum_correction() -> None:
    residual = np.array([-1253.1984252929688, -20, 0, 100.0])
    for limit in (0, 1, 5, 10, 20, 50):
        correction = minimum_base_correction(residual, limit)
        np.testing.assert_allclose(correction, np.maximum(np.abs(residual) - limit, 0))
        assert np.all(np.abs(residual - np.sign(residual) * correction) <= limit)
    assert minimum_base_correction(residual, 50)[0] == 1203.1984252929688
    stats = StreamingStatistics(sample_size=100)
    stats.update(np.abs(residual))
    result = correction_distribution(stats, 50)
    expected = np.maximum(np.abs(residual) - 50, 0)
    assert [result[k] for k in ("P50", "P95", "P99")] == pytest.approx(
        np.percentile(expected, [50, 95, 99])
    )
    assert result["max"] == expected.max()
    assert result["distribution"]["estimated"] is False
    stats = StreamingStatistics(sample_size=1)
    stats.update(np.abs(residual))
    assert correction_distribution(stats, 50)["max"] == 1203.1984252929688
    assert correction_distribution(stats, 50)["distribution"]["estimated"] is True


def test_approximate_partial_blocks_ocean_and_structural_uncertainty(tmp_path: Path) -> None:
    report = run(tmp_path)
    assert report["historical_base_provenance"]["status"] == "approximate"
    assert report["processing"]["blocks"] == 9
    assert report["coverage"]["eligible_C_Q_B_count"] == 99
    assert report["mae_sensitivity"]["interior_border_2"]["epsilon_critical_mae"] == 0.5
    assert report["comparison_with_I04"]["interior_border_2"]["delta_MAE_R"] == 0
    assert report["ocean_analysis"]["proxy"] == "source_dem == 0"
    assert "specific Fathom" in report["ocean_analysis"]["scope"]
    assert "epsilon>0" in report["ocean_analysis"]["exact_zero_robustness"]
    assert "Mask/extent/fill/repair" in STRUCTURAL_LIMITATION
    assert (
        report["structural_uncertainty"]["specific_historical_mask_or_extent_error_proved"] is False
    )
    assert len(report["questions"]) == 12
    assert not list((tmp_path / "out").glob("*.tif"))
    assert not list((tmp_path / "out").glob("*.geojson"))
    assert (
        json.loads(
            (tmp_path / "out/base_provenance_and_sensitivity.json").read_text(encoding="utf-8")
        )
        == report
    )


@pytest.mark.parametrize("band", [1, 7])
def test_exact_artifact_channel_identity_not_band_position(tmp_path: Path, band: int) -> None:
    sr, q, source, _ = inputs(tmp_path)
    ids = identities(sr, q, source)
    evidence = historical_evidence(tmp_path / "historical.tif", ids, np.full((9, 11), 150.0), band)
    result = validate_historical_artifact(evidence, ids, 0.01)
    assert result["status"] == "exact_historical_artifact"
    assert result["base_band"] == band
    with rasterio.open(tmp_path / "historical.tif") as dataset:
        values, valid = HistoricalBase(dataset, band).read(Window(0, 0, 2, 2))
    assert np.all(values == 150)
    assert valid.all()
    with rasterio.open(tmp_path / "historical.tif", "r+") as dataset:
        dataset.set_band_description(band, "unknown")
    evidence["artifact_sha256"] = primary_hash(_identity(tmp_path / "historical.tif"))
    assert validate_historical_artifact(evidence, ids, 0.01)["status"] == "blocked"


@pytest.mark.parametrize(
    "field",
    [
        "sr_sha256",
        "source_dem_sha256",
        "artifact_role",
        "source_vertical_scale",
        "vertical_unit",
        "job_id",
        "artifact_sha256",
    ],
)
def test_false_historical_provenance_blocked(tmp_path: Path, field: str) -> None:
    sr, q, source, _ = inputs(tmp_path)
    ids = identities(sr, q, source)
    evidence = historical_evidence(tmp_path / "historical.tif", ids, np.full((9, 11), 100.0))
    evidence[field] = "unverified"
    assert validate_historical_artifact(evidence, ids, 0.01)["status"] == "blocked"


def test_forensic_payloads_and_derived_report_not_historical_base(tmp_path: Path) -> None:
    sr, q, source, prior = inputs(tmp_path)
    ids = identities(sr, q, source)
    root = tmp_path / "artifacts"
    root.mkdir()
    raster(root / "payload", np.full((9, 11), 100.0))
    metadata = {
        "content_type": "image/tiff",
        "artifact_type": "input_stack",
        "filename": "stack.tif",
        "job_id": "unrelated_job",
        "checksum_sha256": primary_hash(_identity(root / "payload")),
        "metadata": {"dem": {"vertical_scale": 0.01}},
    }
    (root / "metadata.json").write_text(json.dumps(metadata))
    (root / "derived.json").write_bytes(prior.read_bytes())
    audit = forensic_inventory((root,), ids, 0.01)
    assert audit["status"] == "approximate"
    assert len(audit["raster_records"]) == 1
    assert audit["raster_records"][0]["artifact_checksum_verified"] is True
    assert audit["raster_records"][0]["base_channels_named"] == []
    record = next(r for r in audit["metadata_records"] if r["path"].endswith("derived.json"))
    assert record["evidence_kind"] == "derived_diagnostic"
    assert set(record["reference_matches"]) == {"sr", "baseline", "source_dem"}


def test_recovered_exact_base_redecomposition_and_comparison(tmp_path: Path) -> None:
    sr, q, source, prior = inputs(tmp_path)
    ids = identities(sr, q, source)
    root = tmp_path / "historical"
    root.mkdir()
    evidence = historical_evidence(root / "b.tif", ids, np.full((9, 11), 150.0))
    (root / "evidence.json").write_text(json.dumps(evidence))
    report = diagnose_base_sensitivity(
        sr,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        reference_diagnosis_path=prior,
        block_size=4,
        sample_size=100,
        search_roots=(root,),
    )
    assert report["historical_base_provenance"]["status"] == "exact_historical_artifact"
    assert report["reference_decomposition"]["interior_border_2"]["mean_abs_R"] == 47
    assert report["comparison_with_I04"]["interior_border_2"]["delta_MAE_R"] == 44
    assert report["terrain_method"]["origin"].startswith("same SourceTerrain")
    assert report["terrain_sensitivity"]["slope_sensitivity"]["classes"][0]["MAE_R"] == 47


def test_legacy_shared_helper_and_float64_after_resampling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sr, q, source, _ = inputs(tmp_path)
    calls = []

    def helper(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return ((10050.123046875,),), ((False,),)

    monkeypatch.setattr(production, "_reproject_dataset_band", helper)
    with rasterio.open(source) as src, rasterio.open(sr) as target:
        values, valid = LegacyBase(src, target, 0.01).read(Window(0, 0, 1, 1))
    assert values[0, 0] == 10050.123046875 * 0.01
    assert valid[0, 0]
    assert calls[0]["resampling"] == "bilinear"
    assert calls[0]["src_nodata"] is None


def test_empirical_legacy_variant_no_new_rasters(tmp_path: Path) -> None:
    report = run(tmp_path, test_legacy_base=True)
    variant = report["empirical_variants"][0]
    assert "7d154d9" in variant["code_source"]
    assert variant["difference_from_reference_B"]["global"]["max_abs"] == 0
    assert variant["decomposition"]["global"]["count"] == 99
    assert variant["coverage"]["global"]["matched_count"] == 99
    assert not list((tmp_path / "out").glob("*.tif"))


def test_nodata_reference_identity_failure_and_no_overwrite(tmp_path: Path) -> None:
    sr, q, source, prior = inputs(tmp_path)
    with rasterio.open(sr, "r+") as writer:
        values = np.full((9, 11), 103.0)
        values[0, 0] = np.nan
        writer.write(values, 1)
    with pytest.raises(ValueError, match="identity/sidecars"):
        validate_reference(prior, identities(sr, q, source), 0.01, 4, 42)
    assert not (tmp_path / "out").exists()
    diagnose_decomposition(
        sr,
        q,
        source,
        tmp_path / "prior2",
        source_dem_vertical_scale=0.01,
        block_size=4,
        sample_size=100,
    )
    report = diagnose_base_sensitivity(
        sr,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        reference_diagnosis_path=tmp_path / "prior2/decomposition_diagnosis.json",
        block_size=4,
        sample_size=100,
        search_roots=(),
    )
    assert report["coverage"]["eligible_C_Q_B_count"] == 98
    with pytest.raises(ValueError, match="already exists"):
        diagnose_base_sensitivity(
            sr,
            q,
            source,
            tmp_path / "out",
            source_dem_vertical_scale=0.01,
            reference_diagnosis_path=prior,
        )


def test_bounded_reads_samples_and_memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sr, q, source, prior = inputs(tmp_path)
    original = rasterio.open
    reads = []

    class Guard:
        def __init__(self, dataset: Any) -> None:
            self.dataset = dataset

        def __getattr__(self, key: str) -> Any:
            return getattr(self.dataset, key)

        def __enter__(self) -> Guard:
            return self

        def __exit__(self, *args: Any) -> None:
            self.dataset.close()

        def read(self, *args: Any, **kwargs: Any) -> Any:
            assert kwargs.get("window") is not None
            reads.append(kwargs["window"])
            return self.dataset.read(*args, **kwargs)

        def read_masks(self, *args: Any, **kwargs: Any) -> Any:
            assert kwargs.get("window") is not None
            return self.dataset.read_masks(*args, **kwargs)

    monkeypatch.setattr(rasterio, "open", lambda *args, **kwargs: Guard(original(*args, **kwargs)))
    report = diagnose_base_sensitivity(
        sr,
        q,
        source,
        tmp_path / "out",
        source_dem_vertical_scale=0.01,
        reference_diagnosis_path=prior,
        block_size=4,
        sample_size=2,
        search_roots=(),
        test_legacy_base=True,
    )
    assert reads
    assert report["processing"]["full_rasters_materialized"] is False
    assert (
        report["reference_decomposition"]["global"]["effective_residual"]["distribution"][
            "sample_size"
        ]
        <= 2
    )
    assert report["reference_decomposition"]["global"]["count"] == 99


def test_cli_and_reference_required(tmp_path: Path) -> None:
    sr, q, source, prior = inputs(tmp_path)
    command = [
        sys.executable,
        "scripts/diagnose_sr_base_sensitivity.py",
        "--sr-path",
        str(sr),
        "--baseline-path",
        str(q),
        "--source-dem-path",
        str(source),
        "--output-dir",
        str(tmp_path / "out"),
        "--source-dem-vertical-scale",
        "0.01",
        "--block-size",
        "4",
        "--sample-size",
        "100",
        "--search-root",
        str(tmp_path / "empty-historical-scope"),
    ]
    assert subprocess.run(command, capture_output=True, check=False).returncode == 2
    # Real repository inventory is optional for this synthetic CLI test via default scope;
    # input hashes differ from real jobs, hence no real artifact can be promoted.
    result = subprocess.run(
        [*command, "--reference-diagnosis-path", str(prior)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "out/base_provenance_and_sensitivity.md").exists()


@pytest.mark.parametrize("epsilon", [-1.0, float("nan"), float("inf")])
def test_invalid_envelope_parameters(epsilon: float) -> None:
    with pytest.raises(ValueError, match="epsilon"):
        mae_envelope(1, 2, epsilon)
