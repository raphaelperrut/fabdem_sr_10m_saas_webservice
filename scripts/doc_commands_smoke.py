#!/usr/bin/env python3
"""Validate local bootstrap command documentation without running Docker."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_SNIPPETS = {
    "README.md": [
        "docker compose up --build",
        "make compose-smoke",
        "models/deepdem_model.ckpt",
    ],
    "docs/09_DOCKER_REPRODUTIBILIDADE.md": [
        "scripts/bootstrap_local.sh",
        "fake provider",
        "fake model",
    ],
    "scripts/bootstrap_local.sh": [
        "docker compose up --build",
        "models/deepdem_model.ckpt",
    ],
}


def main() -> int:
    errors: list[str] = []
    for relative_path, snippets in REQUIRED_SNIPPETS.items():
        path = ROOT / relative_path
        text = path.read_text(encoding="utf-8")
        for snippet in snippets:
            if snippet not in text:
                errors.append(f"{relative_path}: missing snippet {snippet!r}")
    if errors:
        print("\n".join(errors))
        return 1
    print("Documented bootstrap commands are present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
