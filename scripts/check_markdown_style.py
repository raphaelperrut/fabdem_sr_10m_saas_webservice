#!/usr/bin/env python3
from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def iter_markdown_files(root: Path) -> Iterable[Path]:
    ignored_parts = {
        ".git",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "htmlcov",
        "node_modules",
        "site-packages",
    }

    markdown_files: list[Path] = []
    for path in root.rglob("*.md"):
        if ignored_parts.intersection(path.parts):
            continue
        markdown_files.append(path)

    return sorted(markdown_files)


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    h1_count = 0
    previous_heading_level = 0
    in_fence = False

    for index, line in enumerate(lines, start=1):
        if line.rstrip() != line:
            errors.append(f"{path}:{index}: trailing whitespace")
        if "\t" in line:
            errors.append(f"{path}:{index}: tab character")
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("#"):
            marker = line.split(" ", 1)[0]
            if not set(marker) <= {"#"} or len(marker) > 6:
                continue
            if len(line) == len(marker) or line[len(marker)] != " ":
                errors.append(f"{path}:{index}: heading marker must be followed by one space")
                continue
            level = len(marker)
            if level == 1:
                h1_count += 1
            if previous_heading_level and level > previous_heading_level + 1:
                errors.append(
                    f"{path}:{index}: heading level jumps from "
                    f"H{previous_heading_level} to H{level}"
                )
            previous_heading_level = level

    if in_fence:
        errors.append(f"{path}: unclosed fenced code block")
    if h1_count != 1:
        errors.append(f"{path}: expected exactly one H1, found {h1_count}")
    return errors


def main() -> int:
    errors: list[str] = []
    markdown_files = list(iter_markdown_files(ROOT))

    for path in markdown_files:
        errors.extend(check_file(path))

    if errors:
        print("\n".join(errors))
        return 1

    print(f"Markdown style OK: {len(markdown_files)} files checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
