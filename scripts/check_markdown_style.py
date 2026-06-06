#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def iter_markdown_files() -> list[Path]:
    return sorted(p for p in ROOT.rglob('*.md') if '.git' not in p.parts)


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    lines = path.read_text(encoding='utf-8').splitlines()
    h1_count = 0
    previous_heading_level = 0
    in_fence = False

    for index, line in enumerate(lines, start=1):
        if line.rstrip() != line:
            errors.append(f'{path}:{index}: trailing whitespace')
        if '\t' in line:
            errors.append(f'{path}:{index}: tab character')
        if line.strip().startswith('```'):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith('#'):
            marker = line.split(' ', 1)[0]
            if not set(marker) <= {'#'} or len(marker) > 6:
                continue
            if len(line) == len(marker) or line[len(marker)] != ' ':
                errors.append(f'{path}:{index}: heading marker must be followed by one space')
                continue
            level = len(marker)
            if level == 1:
                h1_count += 1
            if previous_heading_level and level > previous_heading_level + 1:
                errors.append(f'{path}:{index}: heading level jumps from H{previous_heading_level} to H{level}')
            previous_heading_level = level

    if in_fence:
        errors.append(f'{path}: unclosed fenced code block')
    if h1_count != 1:
        errors.append(f'{path}: expected exactly one H1, found {h1_count}')
    return errors


def main() -> int:
    errors: list[str] = []
    for path in iter_markdown_files():
        errors.extend(check_file(path))
    if errors:
        print('\n'.join(errors))
        return 1
    print(f'Markdown style OK: {len(iter_markdown_files())} files checked')
    return 0


if __name__ == '__main__':
    sys.exit(main())
