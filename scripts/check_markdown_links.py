#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")


def iter_markdown_files() -> list[Path]:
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

    return sorted(path for path in ROOT.rglob("*.md") if not ignored_parts.intersection(path.parts))


def is_external(target: str) -> bool:
    parsed = urlparse(target)
    return parsed.scheme in {"http", "https", "mailto"} or target.startswith("#")


def target_path(source: Path, raw_target: str) -> Path | None:
    target = raw_target.strip().split()[0]
    target = target.split("#", 1)[0]
    target = unquote(target)
    if not target or is_external(raw_target):
        return None
    return (source.parent / target).resolve()


def main() -> int:
    errors: list[str] = []
    for md_file in iter_markdown_files():
        text = md_file.read_text(encoding="utf-8")
        for match in LINK_RE.finditer(text):
            resolved = target_path(md_file, match.group(1))
            if resolved is None:
                continue
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                errors.append(f"{md_file}: link escapes repository: {match.group(1)}")
                continue
            if not resolved.exists():
                errors.append(f"{md_file}: broken internal link: {match.group(1)}")
    if errors:
        print("\n".join(errors))
        return 1
    print(f"Markdown links OK: {len(iter_markdown_files())} files checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
