"""Resume only the authenticated E351130_N7395490 acquisition and assessment."""

import argparse
import json
import socket
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
import validate_sr_m3_shrinkage as validation  # noqa: E402

OLD = validation.OUT
OUT = OLD.with_name(OLD.name + "-RESUME")
HEAD = "da6a1085fd422f81bb966c39cdf18b0b987f7321"
PREVIOUS = "b55ac52879390e13fefb0f16642a034dd28ff7fe603f3c8feed1461a2da37efa"
BLOCK = "E351130_N7395490"
BLOCK_SHA = "4bb0741817e7558e31a54cae559420d00408c11f56d82779f7eb530af75c4395"
DESIGN = "32ff7f333af36f6293c922cf11558f1ec239da3c6ac062d8230789c7e6d1db9b"
read, receipt, require, save = (
    validation.read,
    validation.receipt,
    validation.require,
    validation.save,
)


def authenticate():
    validation.baseline()
    manifest = OLD / "result_manifest.json"
    require(receipt(manifest)["sha256"] == PREVIOUS, "PREVIOUS_RESULT_DRIFT")
    validation.verify()
    prior = read(manifest)
    block = read(OLD / "independent_block_contract.json")
    require(
        prior["decision"]["M3_SHRINKAGE_VALIDATION_STATUS"] == "BLOCKED_INDEPENDENT_VALIDATION"
        and block["block_id"] == BLOCK == prior["decision"]["INDEPENDENT_BLOCK_ID"]
        and prior["artifacts"]["independent_block_contract.json"]["sha256"] == BLOCK_SHA,
        "FROZEN_BLOCK_DRIFT",
    )
    contract = validation.design.OUT / "m3_intervention_contract.json"
    require(
        receipt(contract)["sha256"] == DESIGN
        and receipt(validation.confirm.CHECKPOINT)["sha256"] == validation.CHECKPOINT_SHA
        and read(contract)["ALPHA"] == validation.ALPHA == 0.25,
        "CANDIDATE_DRIFT",
    )
    inputs = dict(prior["inputs"])
    for name in [*prior["artifacts"], "decision.json", "result_manifest.json"]:
        inputs[(OLD / name).as_posix()] = receipt(OLD / name)
    inputs[Path(__file__).as_posix()] = receipt(Path(__file__))
    return block, {
        "inputs": inputs,
        "contract": read(contract),
        "previous_result": PREVIOUS,
        "HEAD": HEAD,
        "block_sha256": BLOCK_SHA,
        "historical_replay_repeated": False,
    }


class OfficialTransport:
    """Retry transport failures before the original adapter writes any bytes."""

    def __init__(self, urls):
        self.urls = urls

    def get(self, url, **kwargs):
        import requests

        require(url in self.urls, "UNREGISTERED_SOURCE")
        for attempt, delay in enumerate((0, 3, 10), 1):
            if delay:
                time.sleep(delay)
            event = {
                "url": url,
                "attempt": attempt,
                "delay_seconds": delay,
                "time_ns": time.time_ns(),
            }
            try:
                event["dns"] = sorted(
                    {
                        s[4][0]
                        for s in socket.getaddrinfo(
                            urlsplit(url).hostname, 443, type=socket.SOCK_STREAM
                        )
                    }
                )
            except socket.gaierror as exc:
                event["dns_error"] = str(exc)
            try:
                response = requests.get(url, **kwargs)
                event["http_status"] = response.status_code
                if response.status_code not in (408, 429, 500, 502, 503, 504) or attempt == 3:
                    return response
                response.close()
            except (requests.ConnectionError, requests.Timeout) as exc:
                event["transport_error"] = str(exc)
                if attempt == 3 or isinstance(exc, requests.exceptions.SSLError):
                    raise
            finally:
                save(f"transport/{self.urls[url]}_{attempt}.json", event)
        raise AssertionError("unreachable")


def adapter_for(block):
    adapter = validation.load_adapter()
    load = adapter.local_module
    transport = OfficialTransport(
        {
            row["url"].replace("downloadIfr.aspx", "downloadArquivo.aspx"): row["articulation_id"]
            for row in block["required_source_files"]
        }
    )

    def isolated(path, name):
        module = load(path, name)
        if hasattr(module, "acquire_one"):
            module.requests = transport
        return module

    adapter.local_module = isolated
    return adapter


def run():
    block, auth = authenticate()
    OUT.mkdir(exist_ok=False)
    validation.OUT = OUT
    save("authentication_manifest.json", auth)
    save("independent_block_contract.json", block)
    require(receipt(OUT / "independent_block_contract.json")["sha256"] == BLOCK_SHA, "COPY_DRIFT")
    save("implementation_contract.json", read(OLD / "implementation_contract.json"))
    decision = validation.base_decision()
    decision.update(
        PREVIOUS_RESULT_SHA256=PREVIOUS,
        INDEPENDENT_BLOCK_ID=BLOCK,
        INDEPENDENT_BLOCK_ACQUISITION_ATTEMPTS=1,
        NEW_BLOCK_SELECTIONS=0,
        BLOCK_CONTRACT_SHA256=BLOCK_SHA,
        SELECTED_INTERVENTION="M3_C2_S025",
    )
    phase = "ACQUISITION_AND_BUILD"
    try:
        import shapely
        from shapely.geometry import shape

        ledger = read(OLD / "exposure_ledger.json")
        exposed = shapely.union_all([shape(r["geometry"]) for r in ledger["records"]])
        adapter = adapter_for(block)
        validation.acquire_build(adapter, block, auth, exposed)
        phase = "INDEPENDENT_EVALUATION"
        result = validation.evaluate(adapter, block, auth)
        decision["M3_SHRINKAGE_VALIDATION_STATUS"] = result["status"]
        if "B0" in result:
            for product in ("B0", "S025"):
                for metric in ("MAE", "RMSE", "bias"):
                    decision[f"{product}_{metric.upper()}"] = result[product][metric]
            decision.update(
                INDEPENDENT_BLOCK_VALID_FRACTIONS=result["valid_fractions"],
                RELATIVE_MAE_IMPROVEMENT=result["relative_MAE_improvement"],
                RELATIVE_RMSE_IMPROVEMENT=result["relative_RMSE_improvement"],
                STRUCTURAL_GATE_RESULTS=result["gates"]["structural"],
                HYDROLOGICAL_GATE_RESULTS=result["gates"]["hydrological"],
                DETERMINISM_STATUS="PASS" if result["determinism"] else "FAIL",
            )
        else:
            save("validation_metrics.json", result)
        if result["status"] == "PASS_M3_SHRINKAGE_INDEPENDENT_CONFIRM":
            decision["NEXT_STAGE"] = "S02_I16A_M3_POST_FREEZE_EXTERNAL_CHECKS"
        else:
            decision["EARLIEST_BLOCKER"] = result.get(
                "model_output_failure", "FAILED_ACCEPTANCE_GATES"
            )
    except validation.BlockedError as exc:
        decision.update(EARLIEST_BLOCKER=str(exc), FAILURE_PHASE=phase)
        for name in ("independent_build_manifest.json", "validation_metrics.json"):
            if not (OUT / name).exists():
                save(
                    name,
                    {
                        "status": "NOT_COMPLETED",
                        "reason": str(exc),
                        "gates": "NOT_RUN",
                        "metrics": None,
                    },
                )
    events = [read(p) for p in sorted((OUT / "transport").glob("*.json"))]
    save(
        "acquisition_evidence.json",
        {
            "block": BLOCK,
            "max_get_attempts_per_file": 3,
            "previous_cached_LAZ": [
                p for p in read(OLD / "result_manifest.json")["artifacts"] if p.endswith(".laz")
            ],
            "events": events,
        },
    )
    validation.seal(decision, auth["inputs"])
    print(json.dumps(read(OUT / "decision.json")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    validation.HEAD = HEAD
    if args.verify:
        validation.OUT = OUT
        validation.verify()
        decision = read(OUT / "decision.json")
        require(
            decision["PREVIOUS_RESULT_SHA256"] == PREVIOUS
            and decision["BASELINE_HEAD"] == HEAD
            and decision["INDEPENDENT_BLOCK_ID"] == BLOCK
            and receipt(OUT / "independent_block_contract.json")["sha256"] == BLOCK_SHA
            and receipt(OLD / "result_manifest.json")["sha256"] == PREVIOUS,
            "RESUME_DRIFT",
        )
    else:
        run()


if __name__ == "__main__":
    main()
