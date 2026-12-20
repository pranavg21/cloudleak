"""Relative links between the repository's Markdown files must resolve, including #anchors.

GitHub builds a heading's anchor from its text, so a changelog heading that changes date (as when a release
is re-dated before tagging) silently breaks every link to it. This catches that before it ships in the
README that PyPI also publishes.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6} +(.+?) *#*$", re.MULTILINE)
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)


def markdown_files() -> list[Path]:
    """The project's own Markdown: top level, docs, samples and .github (not virtualenvs or build output)."""
    files = set(ROOT.glob("*.md"))
    for folder in ("docs", "samples", ".github"):
        files.update((ROOT / folder).rglob("*.md"))
    return sorted(files)


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lowercase, punctuation dropped, spaces become hyphens."""
    text = re.sub(r"[`*]|\[([^\]]*)\]\([^)]*\)", r"\1", heading).lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    for heading in HEADING.findall(FENCE.sub("", path.read_text(encoding="utf-8"))):
        base = slug(heading)
        n = seen.get(base, 0)
        seen[base] = n + 1
        out.add(base if n == 0 else f"{base}-{n}")
    return out


def test_slug_matches_github():
    assert slug("0.2.0 (2026-12-20)") == "020-2026-12-20"
    assert slug("Upgrade notes") == "upgrade-notes"
    assert slug("finding_v1 schema") == "finding_v1-schema"
    assert slug("`cloudleak doctor`: checks") == "cloudleak-doctor-checks"


@pytest.mark.parametrize("source", markdown_files(), ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(source: Path):
    broken = []
    for target in LINK.findall(FENCE.sub("", source.read_text(encoding="utf-8"))):
        if re.match(r"[a-z]+:", target):
            continue  # an external URL or mailto
        file_part, _, anchor = target.partition("#")
        dest = (source.parent / file_part).resolve() if file_part else source
        if not dest.exists():
            broken.append(f"{target}: no such file")
        elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
            broken.append(f"{target}: no heading with that anchor")
    assert not broken, broken
