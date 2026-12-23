#!/usr/bin/env python3
"""Fail if source tree still contains forbidden hardcoded secrets/paths (AC-C3)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PATTERNS = [
    (re.compile(r"39\.100\."), "hardcoded host 39.100.*"),
    (re.compile(r'password\s*=\s*["\']Milvus["\']'), "hardcoded Milvus password"),
    (re.compile(r"E:\\\\my_project"), "Windows personal absolute path"),
    (re.compile(r"E:/my_project"), "Windows personal absolute path"),
    (re.compile(r"/root/autodl"), "autodl absolute path as live default"),
]

# Plan D24: forbid handwritten user filter concat outside filter_safety.py
FILTER_CONCAT_PATTERNS = [
    (re.compile(r"f'user\s*==\s*\""), "handwritten user filter concat"),
    (re.compile(r'f"user\s*==\s*"'), "handwritten user filter concat"),
]
FILTER_ALLOW_FILES = {"filter_safety.py", "check_config_hygiene.py"}

SKIP_DIR_NAMES = {".git", "__pycache__", ".pytest_cache", "output", "logs", ".idea"}
ALLOW_SUFFIX = {".py", ".env.example", ".txt", ".toml", ".yml", ".yaml", ".ini", ".cfg"}


def main() -> int:
    violations: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix and path.suffix not in ALLOW_SUFFIX and path.name != ".env.example":
            continue
        if path.name == "check_config_hygiene.py":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            # commented examples in .py still fail AC-P5 if they look like defaults;
            # allow pure comment lines that are clearly documentary for autodl only in tests?
            for cre, label in PATTERNS:
                if cre.search(line):
                    rel = path.relative_to(ROOT)
                    violations.append(f"{rel}:{i}: {label} :: {line.strip()[:120]}")
            if (
                path.suffix == ".py"
                and path.name not in FILTER_ALLOW_FILES
                and "tests" not in path.parts
            ):
                for cre, label in FILTER_CONCAT_PATTERNS:
                    if cre.search(line):
                        rel = path.relative_to(ROOT)
                        violations.append(f"{rel}:{i}: {label} :: {line.strip()[:120]}")
    if violations:
        print("CONFIG HYGIENE FAILED:")
        for v in violations:
            print(v)
        return 1
    print("CONFIG HYGIENE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
