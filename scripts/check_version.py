"""Refuse a released version number on any commit other than its tag.

A bug report must identify the code that produced it. After a release, main moves to the next .dev0
version (RELEASING.md), so an install from main never reports a released version. Run from a checkout
that has the tags (actions/checkout with fetch-depth: 0).

Versions are X.Y.Z, X.Y.ZrcN (a release candidate) or X.Y.Z.devN. Exit 0 when the version is a dev
version, has no tag yet, or HEAD is its tag; exit 1 when a released number is reused; exit 2 for a version
in any other form.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:rc(\d+)|\.dev\d+)?")


def current_version() -> str:
    text = (ROOT / "src" / "cloudleak" / "_version.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"$', text, re.MULTILINE)
    if not match:
        raise SystemExit("error: no __version__ in src/cloudleak/_version.py")
    return match.group(1)


def commit_of(ref: str) -> str | None:
    # A fixed git command; the ref is built from the package's own version string.
    result = subprocess.run(["git", "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],  # noqa: S603, S607
                            capture_output=True, text=True)
    return result.stdout.strip() or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refuse a released version number after its tag.")
    parser.add_argument("--version", help="version to check (default: src/cloudleak/_version.py)")
    version = parser.parse_args(argv).version or current_version()
    match = VERSION.fullmatch(version)
    if not match:
        print(f"error: {version!r} is not X.Y.Z, X.Y.ZrcN or X.Y.Z.devN", file=sys.stderr)
        return 2
    tagged = commit_of(f"refs/tags/v{version}")
    head = commit_of("HEAD")
    if ".dev" in version or tagged is None or tagged == head:
        print(f"version {version}: ok")
        return 0
    major, minor, patch, candidate = match.groups()
    final = f"{major}.{minor}.{patch}"
    if candidate:
        step = (f"Set src/cloudleak/_version.py to {final} for the final release, or to "
                f"{final}rc{int(candidate) + 1} for another candidate")
    else:
        step = (f"Set src/cloudleak/_version.py to {major}.{minor}.{int(patch) + 1}.dev0 and open a "
                "'## Unreleased' section in CHANGELOG.md")
    print(f"error: {version} was released at tag v{version} ({tagged[:12]}), but this commit is {(head or '?')[:12]}. "
          f"{step} (see RELEASING.md).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
