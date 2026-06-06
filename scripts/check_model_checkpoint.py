#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Calculate and validate model checkpoint SHA256.")
    parser.add_argument("--path", default="models/deepdem_model.ckpt", help="Checkpoint path.")
    parser.add_argument(
        "--metadata",
        default="docs/model_cards/deepdem-fabdem-s2-v0.json",
        help="Model metadata JSON path.",
    )
    args = parser.parse_args()

    checkpoint_path = Path(args.path)
    metadata_path = Path(args.metadata)

    if not checkpoint_path.exists():
        print(f"Checkpoint not found: {checkpoint_path}", file=sys.stderr)
        return 1
    if not metadata_path.exists():
        print(f"Metadata not found: {metadata_path}", file=sys.stderr)
        return 1

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    expected = metadata.get("checkpoint", {}).get("sha256_expected")
    actual = sha256_file(checkpoint_path)

    print(f"checkpoint={checkpoint_path}")
    print(f"sha256={actual}")

    if expected:
        if expected != actual:
            print("SHA256 mismatch.", file=sys.stderr)
            return 1
        print("SHA256 matches expected metadata.")
    else:
        print(
            "No expected SHA256 registered yet. Record the value above after checkpoint acceptance."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
