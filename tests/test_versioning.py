"""The version, changelog and documented Action ref follow RELEASING.md.

A bug report must identify the code that produced it. A released version number therefore belongs to
one commit, its tag: main moves to the next .dev0 version right after a release, so an install from
main never reports a released version.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from cloudleak import __version__

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_version.py"
RELEASE = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:rc\d+)?")  # a final release or a release candidate
DEV = re.compile(r"(\d+)\.(\d+)\.(\d+)\.dev\d+")


def base(version: str) -> tuple[int, ...]:
    match = RELEASE.fullmatch(version) or DEV.fullmatch(version)
    assert match, f"{version} is neither X.Y.Z, X.Y.ZrcN nor X.Y.Z.devN"
    return tuple(map(int, match.groups()))


def test_version_is_a_release_or_a_dev_version():
    base(__version__)


def test_changelog_matches_the_version():
    headings = re.findall(r"^## (.+)$", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.MULTILINE)
    if DEV.fullmatch(__version__):
        assert headings[0] == "Unreleased"
    else:
        assert "Unreleased" not in headings, "a release version cannot carry unreleased notes"
        final = ".".join(map(str, base(__version__)))  # a candidate's notes sit under its final version
        assert re.fullmatch(rf"{re.escape(final)} \(\d{{4}}-\d{{2}}-\d{{2}}\)", headings[0]), headings[0]


def test_documented_action_refs_are_release_tags():
    docs = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
    refs = [ref for path in docs for ref in re.findall(r"uses: pranavg21/cloudleak@(\S+)",
                                                        path.read_text(encoding="utf-8"))]
    assert refs
    for ref in refs:
        assert RELEASE.fullmatch(ref.removeprefix("v")) and ref.startswith("v"), f"{ref} is not a release tag"
        if RELEASE.fullmatch(__version__):
            assert ref == f"v{__version__}"
        else:
            assert base(ref[1:]) < base(__version__)


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                    "-c", "tag.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)


def check(repo: Path, version: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), "--version", version], cwd=repo,
                          capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "release 1.0.0")
    git(tmp_path, "tag", "v1.0.0")
    return tmp_path


def test_a_released_version_is_allowed_on_its_tag(repo):
    assert check(repo, "1.0.0").returncode == 0


def test_a_released_version_is_refused_after_its_tag(repo):
    git(repo, "commit", "-q", "--allow-empty", "-m", "later work")
    result = check(repo, "1.0.0")
    assert result.returncode == 1
    assert "1.0.1.dev0" in result.stderr


@pytest.mark.parametrize("version", ["1.0.1.dev0", "1.0.1"])
def test_dev_versions_and_unreleased_versions_are_allowed(repo, version):
    git(repo, "commit", "-q", "--allow-empty", "-m", "later work")
    assert check(repo, version).returncode == 0


def test_ci_runs_the_version_check_with_tags():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\n", ci.split("\njobs:\n", 1)[1], flags=re.MULTILINE)
    jobs = dict(zip(parts[1::2], parts[2::2]))
    assert "fetch-depth: 0" in jobs.get("version", "")
    assert "python scripts/check_version.py" in jobs["version"]


@pytest.fixture
def rc_repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "release candidate 1.0.0rc1")
    git(tmp_path, "tag", "v1.0.0rc1")
    return tmp_path


def test_a_release_candidate_is_allowed_on_its_tag(rc_repo):
    assert check(rc_repo, "1.0.0rc1").returncode == 0


def test_a_release_candidate_is_refused_after_its_tag_without_crashing(rc_repo):
    git(rc_repo, "commit", "-q", "--allow-empty", "-m", "later work")
    result = check(rc_repo, "1.0.0rc1")
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert "1.0.0rc2" in result.stderr and "1.0.0 " in result.stderr


@pytest.mark.parametrize("version", ["1.0.0", "1.0.0rc2"])
def test_the_final_version_or_next_candidate_follows_a_candidate(rc_repo, version):
    git(rc_repo, "commit", "-q", "--allow-empty", "-m", "set the next version")
    assert check(rc_repo, version).returncode == 0
