"""M3 preregistration and synthetic controls. No scientific model execution."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from itertools import product
from pathlib import Path

import numpy as np
import pytest
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
design = importlib.import_module("design_sr_m3_retraining")
m2_loss = importlib.import_module("design_sr_proxy_m2_loss")


def test_authenticated_baseline_and_m2_closure():
    evidence = design.authenticate()
    assert (
        evidence["BASELINE_HEAD"]
        == evidence["BASELINE_ORIGIN_TRACKING_HEAD"]
        == ("7bba8c0bdad57401da649dfad7a64d5a0a21fc89")
    )
    assert evidence["R2_RESULT_SHA256"] == (
        "c2f6ebb9cea21054170b18322910ef4c57970a74e30da03a9197dbdf6da3d6b7"
    )
    assert evidence["I15_STATUS"] == "PASS"
    assert evidence["I15_HOLDOUT_STATUS"] == "CONSUMED_BY_I15"
    assert evidence["I16A_STATUS"] == "FAIL"
    assert evidence["TRANSFER_STATUS"] == "REAL_30_TO_10_TRANSFER_TECHNICALLY_INVALID"
    assert evidence["I16A_DIAG_STATUS"] == "PASS"
    assert evidence["R1_REMEDIATION"] == evidence["R2_REMEDIATION"] == "NO_ACCEPTABLE_CANDIDATE"
    assert evidence["P4_GATE_F"] == "FAIL_9_OF_9"
    assert evidence["ORACLE_PERIODICITY_WITHOUT_INTERNAL_TILING"] == ["flat_land", "steep_rough"]
    assert (evidence["M2_EPOCH"], evidence["M2_GLOBAL_STEP"]) == (49, 3724)
    assert design.CLOSURE == {
        "M2_PROXY_STATUS": "ACCEPT_PROXY",
        "M2_REAL_30_TO_10_STATUS": "REJECT_REAL_TRANSFER",
        "M2_INFERENCE_REMEDIATION_STATUS": "EXHAUSTED_WITHOUT_ACCEPTABLE_CANDIDATE",
        "M2_PRODUCTION_STATUS": "NOT_ACCEPTED",
    }


@pytest.mark.parametrize(
    ("key", "output"), [("branch", "wrong"), ("HEAD", "wrong"), ("origin", "wrong")]
)
def test_git_authentication_fails_closed(monkeypatch, key, output):
    def git(command, *args):
        if command == "branch":
            return output if key == "branch" else design.BRANCH
        if command == "rev-parse":
            ref = "HEAD" if args[0] == "HEAD" else "origin"
            return output if key == ref else design.HEAD
        return ""

    monkeypatch.setattr(design, "git", git)
    with pytest.raises(ValueError, match="WRONG_"):
        design.authenticate_head()


def test_real_supervision_grid_datum_and_training_normalization():
    data = design.data_contract()
    assert data["primary"] == "REAL_FATHOM_30_TO_INDEPENDENT_10"
    assert data["missing_qualified_source"] == "M3_REAL_SUPERVISION=BLOCKED"
    qualification = data["source_qualification"]
    assert qualification["native_pixel_size_max_m_each_axis"] == 10
    assert qualification["incompatible_or_unknown_datum"] == "SOURCE_BLOCKED_VERTICAL_DATUM"
    assert not qualification["fitted_tile_offsets"]
    grid = data["grid"]
    assert "strict-valid area-weighted mean" in grid["T10"]
    assert "arithmetic mean" in grid["T10"]
    assert grid["target_sharpening"] is grid["target_cubic_interpolation"] is False
    assert grid["F30"].startswith("Actual deployment Fathom")
    assert grid["B10"].startswith("Bilinear F30 directly to exact T10 pixel centers")
    assert (grid["R_target"], grid["B0"], grid["SR_pred"]) == ("T10 - B10", "B10", "B10 + P_m")
    assert len(data["input"]["channels"]) == 7
    assert data["input"]["sentinel"]["reflectance_factor_once"] == 0.0001
    norm = data["input"]["normalization"]
    assert norm["fit_split"] == norm["target_scale_fit_split"] == "M3_TRAIN"
    assert "sqrt(mean(R_target**2))" in norm["target_scale_m"]
    assert norm["persist_with_sha256"] == ["INPUT_MEAN", "INPUT_STD", "TARGET_SCALE"]


def test_no_leakage_pec_i15_and_confirm():
    data = design.data_contract()
    assert data["splits"]["names"] == ["M3_TRAIN", "M3_DEV", "M3_CONFIRM"]
    assert data["splits"]["no_random_patch_split"]
    assert data["splits"]["confirm_sealed"]
    assert data["splits"]["min_confirm_groups"] >= 2
    assert set(data["pec"]["forbidden_roles"]) == {
        "TRAIN",
        "DEV",
        "CONFIRM",
        "normalization",
        "loss calibration",
        "architecture selection",
        "checkpoint selection",
    }
    assert data["pec"]["elevation_values_blinded"]
    assert data["pec"]["reserved_roots"] == [
        "D:/teste_fathom_SR/referencias/amapa/",
        "D:/teste_fathom_SR/referencias/rio_grande_do_sul/",
    ]
    assert data["proxy"]["i15_holdout"] == "CLOSED"
    assert not data["proxy"]["used_in_four_candidate_matrix"]
    confirm = design.selection_contract()["confirm"]
    assert confirm["required"]
    assert confirm["sealed_until_selected_candidate_freeze"]
    assert confirm["evaluations"] == 1
    assert "CONFIRM PASS" in confirm["pec_opening"]
    assert "frozen model" in confirm["pec_opening"]
    assert "historical regression" in confirm["pec_opening"]
    assert "Stop before historical regression and PEC" in confirm["on_fail"]


class A1Synthetic(nn.Module):
    """Minimal static/synthetic fixture instantiated from the architecture receipt."""

    def __init__(self, config):
        super().__init__()
        width = config["width"]
        conv = config["convolution"]
        args = (conv["kernel"], conv["stride"], conv["padding"], conv["dilation"])
        self.stem = nn.Conv2d(7, width, *args, bias=conv["bias"])
        self.blocks = nn.ModuleList(
            nn.Sequential(
                nn.Conv2d(width, width, *args, bias=conv["bias"]),
                nn.ReLU(),
                nn.Conv2d(width, width, *args, bias=conv["bias"]),
            )
            for _ in range(config["blocks"])
        )
        self.head = nn.Conv2d(width, 1, *args, bias=conv["bias"])

    def forward(self, inputs):
        features = self.stem(inputs)
        for block in self.blocks:
            features = features + 0.1 * block(features)
        return self.head(features)


def test_exact_architectures_parameter_counts_and_static_shapes():
    smp = importlib.import_module("segmentation_models_pytorch")
    contract = design.architecture_contract()
    a0, a1 = contract[design.A0], contract[design.A1]
    assert smp.__version__ == a0["smp_version"] == "0.5.0"
    assert a0["kwargs"]["encoder_name"] == "resnet34"
    assert a0["kwargs"]["encoder_weights"] is None
    assert a1["trainable_parameters"] == 25_120_393
    assert (a1["width"], a1["blocks"]) == (264, 20)
    assert a0["trainable_parameters"] == 24_448_913
    assert 0.5 <= a1["trainable_parameters"] / a0["trainable_parameters"] <= 1.5
    assert a1["infeasible"] == "A1_TECHNICALLY_INFEASIBLE"
    assert a1["convolution"] == {
        "kernel": 3,
        "stride": 1,
        "padding": 1,
        "dilation": 1,
        "bias": True,
    }
    assert {"downsampling", "upsampling", "transposed convolution", "pixel shuffle"} <= set(
        a1["forbidden_operations"]
    )
    with torch.device("meta"), torch.no_grad():
        inputs = torch.empty(2, 7, 160, 160)
        unet = smp.Unet(**a0["kwargs"]).eval()
        cnn = A1Synthetic(a1).eval()
        assert [f.shape[-1] for f in unet.encoder(inputs)] == a0["spatial_audit"][
            "encoder_sizes_px"
        ]
        for model, spec in ((unet, a0), (cnn, a1)):
            assert (
                sum(p.numel() for p in model.parameters() if p.requires_grad)
                == (spec["trainable_parameters"])
            )
            assert model(inputs).shape == (2, 1, 160, 160)
        for module in cnn.modules():
            if isinstance(module, nn.Conv2d):
                assert module.stride == module.dilation == module.padding == (1, 1)
                assert module.kernel_size == (3, 3)
        assert not any(
            isinstance(module, (nn.ConvTranspose2d, nn.Upsample, nn.PixelShuffle))
            for module in cnn.modules()
        )


def test_four_candidate_factorial_and_common_training_policy():
    policy = design.training_contract()
    assert list(policy["candidate_matrix"]) == [
        "M3_C0",
        "M3_C1_OBJECTIVE",
        "M3_C2_ARCH",
        "M3_C3_ARCH_OBJECTIVE",
    ]
    assert {tuple(pair) for pair in policy["candidate_matrix"].values()} == set(
        product((design.A0, design.A1), (design.L0, design.L1))
    )
    assert policy["initialization"] == "FROM_SCRATCH"
    assert policy["pretrained_weights"] is policy["m2_initialization"] is False
    assert "TRAIN/DEV manifests" in policy["identical_across_candidates"]
    assert policy["optimizer"]["name"] == "Adam"
    assert policy["optimizer"]["lr"] == 1e-4
    assert (
        policy["max_epochs"],
        policy["early_stop_patience"],
        policy["early_stop_min_delta_m"],
    ) == (
        50,
        7,
        0,
    )
    assert policy["patch_geometry"]["meta_px"] == 224
    assert not any(policy["conditioning"].values())


def test_l0_reference_rule_and_exact_physical_boundary():
    contract = design.loss_contract()
    l0 = contract[design.L0]
    assert contract["low_threshold_m_inclusive"] == 0.1
    assert l0["reference"].endswith("::weighted_l1")
    assert l0["equation"] == "sum_V(w * abs(p-y)) / sum_V(w)"
    assert l0["train_only"]["W_LOW"] == "0.5 / P_LOW"
    assert l0["train_only"]["W_HIGH"] == "0.5 / P_HIGH"
    meters = torch.tensor([0.1, -0.1, np.nextafter(0.1, np.inf)], dtype=torch.float64)
    p = torch.tensor([1.0, 3.0, 9.0])
    value = m2_loss.weighted_l1(
        p, torch.zeros_like(p), meters, torch.ones(3, dtype=torch.bool), 2, 1
    )
    assert value.item() == pytest.approx(17 / 5)


def paired(field):
    return torch.stack([field[:160, :160], field[64:224, 64:224]])


def test_synthetic_identity_gradient_and_robust_order():
    row, col = torch.meshgrid(
        torch.arange(224, dtype=torch.float64),
        torch.arange(224, dtype=torch.float64),
        indexing="ij",
    )
    truth = paired(0.3 * row + 0.1 * col)
    valid = torch.ones_like(truth, dtype=torch.bool)
    unit_scales = dict.fromkeys(("S_identity", "S_gradient", "S_order", "S"), 1.0)
    zero = torch.zeros_like(truth, requires_grad=True)
    terms = design.synthetic_auxiliary_terms(zero, truth, truth, valid, unit_scales)
    assert all(value.item() == 0 for value in terms.values())
    composite = design.loss_contract()[design.L1]
    assert set(composite["coefficients"]) == {"L_residual", *terms}
    assert composite["coefficients"] == {
        "L_residual": 1.0,
        "L_identity": 0.25,
        "L_gradient": 0.25,
        "L_neighbor_order": 0.125,
        "L_phase_consistency": 0.25,
    }
    pred = (-2 * truth).requires_grad_()
    inverted = design.synthetic_auxiliary_terms(pred, truth, truth, valid, unit_scales)
    assert inverted["L_gradient"] > 0
    assert inverted["L_neighbor_order"] > 0
    inverted["L_neighbor_order"].backward()
    assert torch.isfinite(pred.grad).all()
    assert torch.count_nonzero(pred.grad) > 0


def test_static_pattern_phase_registration_and_disagreement():
    row, col = torch.meshgrid(torch.arange(224), torch.arange(224), indexing="ij")
    row, col = row.double(), col.double()
    fields = [
        torch.ones_like(row),
        0.25 * row + col,
        ((row == 112) & (col == 110)).double(),
        ((row + col) % 2) * 2 - 1,
        *(torch.sin(2 * torch.pi * (row + col) / period) for period in (16, 32, 128, 160)),
    ]
    assert design.phase_core_slices() == ((80, 144), (16, 80))
    assert design.loss_contract()["phase_offset_row_col_px"] == [64, 64]
    unit_scales = dict.fromkeys(("S_identity", "S_gradient", "S_order", "S"), 1.0)
    for field in fields:
        pred = paired(field)
        base = torch.zeros_like(pred)
        valid = torch.ones_like(pred, dtype=torch.bool)
        valid[1, 17, 17] = False
        terms = design.synthetic_auxiliary_terms(pred, base, pred, valid, unit_scales)
        assert terms["L_phase_consistency"].item() == 0
        pred[1, 17, 17] += 10
        terms = design.synthetic_auxiliary_terms(pred, base, pred, valid, unit_scales)
        assert terms["L_phase_consistency"].item() == 0
        pred[1, 18, 18] += 1
        terms = design.synthetic_auxiliary_terms(pred, base, pred, valid, unit_scales)
        assert terms["L_phase_consistency"].item() == pytest.approx(1 / (64**2 - 1))


def test_dev_hard_gates_and_lexicographic_order():
    selection = design.selection_contract()
    gates = selection["dev_gates"]
    assert set(gates) == {
        "accuracy",
        "structural",
        "hydro_gate_e",
        "periodicity_gate_f",
        "phase_consistency",
        "identity",
        "technical",
    }
    accuracy = gates["accuracy"]
    assert accuracy["median_relative_mae_improvement_min"] == 0.05
    assert accuracy["fraction_blocks_strictly_improved_mae_min"] == 0.70
    assert accuracy["bootstrap"]["ci95_upper_bound_max_m"] == 0
    assert gates["structural"]["max_relative_regression"] == 0.02
    assert gates["periodicity_gate_f"]["signal"] == "Error E_candidate=SR_pred-T10 and E_B0=B0-T10"
    assert gates["periodicity_gate_f"]["periods_px"] == [16, 32, 128, 160]
    assert gates["phase_consistency"]["max_mean_abs_m"] == 0.02
    assert gates["identity"]["max_p95_abs_m"] == 0.1
    assert selection["lexicographic_ascending"] == [
        "equal_block_DEV_MAE",
        "equal_block_DEV_RMSE",
        "periodicity_failure_endpoint_count",
        "truth_referenced_hydro_inversion_count",
        "equal_block_phase_p95",
        "canonical_forward_MACs_per_160px_support",
        "conceptual_departure_rank",
    ]
    assert selection["no_eligible"] == {
        "M3_SELECTION": "NO_ACCEPTABLE_CANDIDATE",
        "NEXT_STAGE": "M3_FAILURE_DIAGNOSIS",
        "confirm_remains_sealed": True,
    }


def test_verify_cli_is_read_only_and_hashes_match():
    paths = [design.OUT, *sorted(design.OUT.iterdir()), design.CHECKPOINT]
    paths += [design.DIAGNOSTICS / path for path in design.HISTORICAL_SHA]
    before = [path.stat().st_mtime_ns for path in paths]
    completed = subprocess.run(
        [sys.executable, str(design.ROOT / "scripts/design_sr_m3_retraining.py"), "--verify"],
        cwd=design.ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    decision = json.loads(completed.stdout)
    assert decision == json.loads((design.OUT / "decision.json").read_bytes())
    assert decision["M3_R0_STATUS"] == "PASS_DESIGN_ONLY"
    assert decision["NEXT_STAGE"] == "S02_I16A_M3_SOURCE_ACQUISITION_AND_QUALIFICATION"
    manifest_bytes = (design.OUT / "m3_retraining_design.json").read_bytes()
    assert design.sha256(manifest_bytes) == decision["M3_RETRAINING_DESIGN_SHA256"]
    hashes = json.loads(manifest_bytes)["contracts_sha256"]
    assert hashes["m3_loss_contract.json"] == decision["M3_LOSS_CONTRACT_SHA256"]
    assert all(
        design.sha256((design.OUT / name).read_bytes()) == sha for name, sha in hashes.items()
    )
    assert decision["M3_CANDIDATE_COUNT"] == 4
    assert decision["M3_CONFIRM_ONE_SHOT"]
    assert decision["REFERENCE_VALUES_BLINDED"]
    assert (
        decision["PRODUCTION_CHANGE"]
        is decision["EXISTING_PEC_REFERENCES_ALLOWED_FOR_TRAINING"]
        is False
    )
    for key in (
        "REAL_MODEL_TRAINING_STEPS",
        "REAL_MODEL_FORWARDS",
        "OPTIMIZER_STEPS",
        "PEC_ELEVATION_READS",
        "I15_NEW_FORWARDS",
        "I15_SCIENTIFIC_TARGET_READS",
        "DATA_DOWNLOADS",
    ):
        assert decision[key] == 0
    assert before == [path.stat().st_mtime_ns for path in paths]


def test_package_refuses_overwrite_and_coherently_rehashed_drift(tmp_path):
    files, _ = design.package({})
    out = tmp_path / "run01"
    design.write_package(out, files)
    with pytest.raises(ValueError, match="REFUSE_EXISTING_RUN"):
        design.write_package(out, files)
    changed = {"primary": "PROXY_ONLY"}
    (out / "m3_data_requirements.json").write_bytes(design.encode(changed))
    manifest = json.loads(files["m3_retraining_design.json"])
    manifest["contracts_sha256"]["m3_data_requirements.json"] = design.sha256(
        design.encode(changed)
    )
    (out / "m3_retraining_design.json").write_bytes(design.encode(manifest))
    decision = json.loads(files["decision.json"])
    decision["M3_RETRAINING_DESIGN_SHA256"] = design.sha256(design.encode(manifest))
    (out / "decision.json").write_bytes(design.encode(decision))
    with pytest.raises(ValueError, match="DESIGN_CONTENT_MISMATCH"):
        design.verify_package(out, files)
