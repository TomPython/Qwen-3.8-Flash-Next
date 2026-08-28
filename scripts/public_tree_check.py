#!/usr/bin/env python3
"""Fail CI on private-environment residue, broken local links, or invalid Python."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".git", ".build", "__pycache__"}
TEXT_SUFFIXES = {
    "",
    ".md",
    ".py",
    ".sh",
    ".yaml",
    ".yml",
    ".example",
    ".patch",
}
BANNED = {
    "RFC1918 192.168 address": re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"),
    "homelab mount": re.compile(r"/mnt/(?:NV2t|fast)(?:/|\b)"),
    "Windows private path": re.compile(r"\b[A-Za-z]:\\(?:Users|AntiG)\\"),
    "private credential area": re.compile(r"private[-_]oneoff", re.IGNORECASE),
    "homelab activity": re.compile(r"\bactivity[_ -]?0\d{2}\b", re.IGNORECASE),
    "private key": re.compile(r"BEGIN (?:OPENSSH|RSA|EC|DSA) PRIVATE KEY"),
}
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def files():
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP_PARTS for part in path.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {
            "LICENSE",
            "NOTICE",
            ".gitignore",
        }:
            yield path


def main() -> int:
    errors: list[str] = []
    markdown: list[Path] = []
    python_files: list[Path] = []
    scanned = 0
    for path in files():
        scanned += 1
        if path.stat().st_size > 512 * 1024:
            errors.append(f"oversized public file: {path.relative_to(ROOT)}")
            continue
        raw = path.read_bytes()
        sourceable = path.suffix == ".sh" or (
            path.parent == ROOT / "service" and path.name.startswith("service.env")
        )
        if sourceable and b"\r\n" in raw:
            errors.append(f"CRLF in shell-sourced file: {path.relative_to(ROOT)}")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"non-UTF-8 text file: {path.relative_to(ROOT)}")
            continue
        for label, pattern in BANNED.items():
            if pattern.search(text):
                errors.append(f"{label}: {path.relative_to(ROOT)}")
        if path.suffix == ".md":
            markdown.append(path)
        if path.suffix == ".py":
            python_files.append(path)
            try:
                ast.parse(text, filename=str(path))
            except SyntaxError as error:
                errors.append(f"invalid Python {path.relative_to(ROOT)}: {error}")

    for path in markdown:
        text = path.read_text(encoding="utf-8")
        for match in LINK_RE.finditer(text):
            target = match.group(1).split("#", 1)[0]
            if not target or re.match(r"^(?:https?://|mailto:)", target):
                continue
            resolved = (path.parent / unquote(target)).resolve()
            if not resolved.exists():
                errors.append(
                    f"broken link: {path.relative_to(ROOT)} -> {target}"
                )

    if errors:
        print("\n".join(sorted(set(errors))), file=sys.stderr)
        return 1
    print(
        f"public_tree_check=PASS files={scanned} markdown={len(markdown)} "
        f"python={len(python_files)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
