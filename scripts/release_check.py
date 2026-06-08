#!/usr/bin/env python3
"""Run lightweight release governance checks for beta readiness."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    ".github/pull_request_template.md",
    "docs/data/DATA_CARD.md",
    "docs/release/RELEASE_POLICY.md",
    "docs/release/BETA_GO_NO_GO.md",
    "docs/science/DOMAIN_LIMITATIONS.md",
]

REQUIRED_SNIPPETS = {
    "CHANGELOG.md": ["## Unreleased", "### Breaking changes"],
    ".github/pull_request_template.md": ["CHANGELOG.md", "make qa", "Breaking changes"],
    "docs/release/BETA_GO_NO_GO.md": [
        "NO-GO",
        "security_scan_green_or_justified",
        "docker_compose_smoke",
    ],
    "docs/data/DATA_CARD.md": ["FABDEM", "Sentinel-2", "license_name"],
}


def main() -> int:
    errors: list[str] = []
    for relative_path in REQUIRED_FILES:
        if not (ROOT / relative_path).exists():
            errors.append(f"missing required release file: {relative_path}")
    for relative_path, snippets in REQUIRED_SNIPPETS.items():
        text = (ROOT / relative_path).read_text(encoding="utf-8")
        for snippet in snippets:
            if snippet not in text:
                errors.append(f"{relative_path}: missing snippet {snippet!r}")
    if errors:
        print("\n".join(errors))
        return 1
    print("Release governance checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
