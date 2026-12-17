"""Release pipeline invariants that must not regress.

- The full CI matrix runs on exactly the tagged commit before anything is built for release.
- The container is published only after the PyPI release was approved and uploaded.
- The image installs the wheel that publish-pypi attested, after verifying that attestation, never a
  second build from source.
- Every base image is pinned by digest.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def jobs(workflow: str) -> dict[str, str]:
    """Each top-level job's YAML block, by job id."""
    text = (WORKFLOWS / workflow).read_text(encoding="utf-8")
    body = text.split("\njobs:\n", 1)[1]
    parts = re.split(r"^  ([A-Za-z0-9_-]+):\n", body, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def needs(block: str) -> set[str]:
    match = re.search(r"^    needs: *(\[[^\]]*\]|\S+)", block, re.MULTILINE)
    if not match:
        return set()
    return {n.strip() for n in match.group(1).strip("[]").split(",") if n.strip()}


def test_ci_is_callable_and_release_runs_it_first():
    ci = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r"^  workflow_call:", ci, re.MULTILINE)
    release = jobs("release.yml")
    assert re.search(r"^    uses: \./\.github/workflows/ci\.yml$", release["ci"], re.MULTILINE)
    assert "ci" in needs(release["build"])


def test_ci_artifact_names_do_not_collide_with_release_artifacts():
    ci_names = set(re.findall(r"^ +name: (\S+)$", "".join(b for b in jobs("ci.yml").values()
                                                           if "upload-artifact" in b), re.MULTILINE))
    release_names = set(re.findall(r"upload-artifact@\S+\n +with:\n +name: (\S+)",
                                   (WORKFLOWS / "release.yml").read_text(encoding="utf-8")))
    assert release_names and not ci_names & release_names


def test_container_waits_for_the_approved_pypi_release():
    release = jobs("release.yml")
    assert re.search(r"^    environment: pypi$", release["publish-pypi"], re.MULTILINE)
    assert "publish-pypi" in needs(release["container"])


def test_container_installs_the_verified_attested_wheel():
    container = jobs("release.yml")["container"]
    download = container.index("actions/download-artifact")
    verify = container.index("gh attestation verify dist/*.whl")
    build = container.index("docker/build-push-action")
    assert download < verify < build
    dockerfile = "\n".join(line for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
                           if not line.lstrip().startswith("#"))
    assert "python -m build" not in dockerfile and "COPY src" not in dockerfile
    assert re.search(r"^COPY dist/\*\.whl ", dockerfile, re.MULTILINE)


def test_every_base_image_is_pinned_by_digest():
    images = re.findall(r"^FROM (\S+)", (ROOT / "Dockerfile").read_text(encoding="utf-8"), re.MULTILINE)
    assert images
    assert all(re.fullmatch(r"[^@\s]+@sha256:[0-9a-f]{64}", image) for image in images), images


def test_dependabot_updates_the_pinned_base_image():
    config = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.search(r"package-ecosystem: docker\b", config)


def test_release_candidates_are_github_prereleases():
    release = jobs("release.yml")["github-release"]
    assert re.search(r"^ +prerelease: \$\{\{ contains\(github\.ref_name, 'rc'\) \}\}$", release, re.MULTILINE)
