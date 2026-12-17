# Releasing CloudLeak

A release is a `vX.Y.Z` tag on a commit of `main`. Pushing the tag starts
[`.github/workflows/release.yml`](.github/workflows/release.yml):

```text
ci ──► build ──► publish-pypi ──┬──► github-release
(full    (tag =    (waits for     └──► container
 matrix)  version,  approval of        (verifies the wheel's attestation,
          wheel,    the `pypi`          builds ghcr.io/pranavg21/cloudleak:vX.Y.Z
          sdist,    environment)        from that wheel)
          SBOM)
```

Every release starts as a release candidate, `vX.Y.Zrc1`. PyPI treats it as a pre-release (pip installs it
only with `--pre` or an exact pin), and GitHub marks its release as a pre-release. After the candidate is
verified, a small pull request sets `X.Y.Z` for the final tag.

Nothing is published before a reviewer approves the `pypi` environment. A released version number
belongs to its tag only: right after a release, `main` moves to the next `.dev0` version, and the CI
`version` job (`scripts/check_version.py`) fails on any later commit that still claims the released
number.

## Repository settings this relies on

Check these once, in Settings, because a workflow cannot enforce them:

- Environment `pypi`: a required reviewer, and deployments limited to tags matching `v*`.
- PyPI project `cloudleak-cli`: trusted publisher = this repository, workflow `release.yml`, environment
  `pypi`.
- A tag ruleset for `v*` that restricts who can create tags and blocks updating or deleting them.

## 1. Prepare the release pull request

1. Branch from `main`.
2. In `src/cloudleak/_version.py`, set `X.Y.Zrc1`.
3. In `CHANGELOG.md`, rename `## Unreleased` to `## X.Y.Z (YYYY-MM-DD)` with the planned tag date of the
   final release. The candidate's notes sit under the final version's heading. List changes that alter an
   exit code or an output field under `### Upgrade notes`.
4. In `README.md`, update the Action example to `uses: pranavg21/cloudleak@vX.Y.Zrc1` and the "Project
   status" line.
5. Run `python -m pytest`. `tests/test_versioning.py` checks steps 2 to 4.
6. Open the pull request. Merge only when CI is green on every job.

## 2. Tag and publish the release candidate

The repository squash-merges, so tag the commit on `main`, not a commit on the branch:

```bash
git fetch origin main --tags
```

```bash
git show origin/main:src/cloudleak/_version.py
```

```bash
git tag -a vX.Y.Zrc1 -m "CloudLeak X.Y.Zrc1" origin/main
```

```bash
git push origin vX.Y.Zrc1
```

In the Actions tab, open the Release run. Approve the `pypi` environment only after all of these hold:

- the `ci` job is green, including the Windows, macOS, oldest-DuckDB, container and Action jobs;
- the `build` job passed its "tag matches the package version" step;
- the `dist` artifact holds one wheel, one sdist and `cloudleak-sbom.cdx.json`.

After approval, `publish-pypi` uploads to PyPI. `github-release` and `container` then run in parallel.
The GitHub release of a candidate is marked as a pre-release.

## 3. Verify the candidate

Run these with `X.Y.ZrcN` in place of `X.Y.Z`. Run the candidate against real exports you are allowed to
use, on the platforms you support. If verification finds a problem, fix it in a pull request that also sets
`X.Y.Zrc(N+1)`, then tag and verify that candidate. The CI `version` job refuses any other commit after a
candidate's tag that still carries its version.

```bash
python -m venv /tmp/cl && /tmp/cl/bin/pip install "cloudleak-cli==X.Y.Z" && /tmp/cl/bin/cloudleak --version
```

```bash
pip download "cloudleak-cli==X.Y.Z" --no-deps -d /tmp/cl-wheel && gh attestation verify /tmp/cl-wheel/*.whl --repo pranavg21/cloudleak
```

```bash
docker run --rm --network=none ghcr.io/pranavg21/cloudleak:vX.Y.Z --version
```

```bash
gh attestation verify oci://ghcr.io/pranavg21/cloudleak:vX.Y.Z --repo pranavg21/cloudleak
```

## 4. Release the final version

1. Open a small pull request: set `src/cloudleak/_version.py` to `X.Y.Z`, the README Action example to
   `uses: pranavg21/cloudleak@vX.Y.Z`, and the "Project status" line. Keep the changelog heading, and
   update its date if the final tag is on another day.
2. Merge it, then tag and push `vX.Y.Z` on that commit of `main`, as in step 2.
3. Approve the `pypi` environment after the same checks, and verify with the commands in section 3.

## 5. Move main to the next development version

Do this right away. CI on `main` fails until it lands.

1. In `src/cloudleak/_version.py`, set `X.Y.(Z+1).dev0`.
2. In `CHANGELOG.md`, add an empty `## Unreleased` section above `## X.Y.Z`.
3. Merge the pull request. From now on, an install from `main` reports a `.dev0` version, so a bug report
   always says whether it came from a release.

## When a release run stops partway

| Where it stopped | What is public | What to do |
| --- | --- | --- |
| `ci` or `build` failed | Nothing | Fix `main` through a pull request. Delete the tag (`git push origin :refs/tags/vX.Y.Z`, then `git tag -d vX.Y.Z`) and tag the fixed commit. This is safe only because nothing was published. |
| Approval rejected or never given | Nothing; the container job waits for the same approval | Delete the tag as above, fix, tag again. |
| `publish-pypi` failed before any upload | Nothing | Use "Re-run failed jobs". If code must change, delete and recreate the tag. |
| PyPI upload done; `github-release` or `container` failed | The PyPI release | Use "Re-run failed jobs" within the artifact retention period (90 days by default). The jobs reuse the same `dist` artifact. Never move or delete the tag now. |
| Only some PyPI files uploaded | Part of the release | PyPI files are immutable and a re-upload fails. Yank `X.Y.Z` and release `X.Y.(Z+1)`. |
| The wrong code was published | PyPI release, possibly the image | Yank (below) and release `X.Y.(Z+1)`. |

## Roll back

CloudLeak runs on users' machines, so rolling back means installing the previous release:

- pipx: `pipx install --force "cloudleak-cli==X.Y.(Z-1)"`
- uv: `uv tool install --force "cloudleak-cli==X.Y.(Z-1)"`
- Container: `ghcr.io/pranavg21/cloudleak:vX.Y.(Z-1)`. Pin the digest for an immutable reference:
  `docker buildx imagetools inspect ghcr.io/pranavg21/cloudleak:vX.Y.(Z-1)` prints it.
- GitHub Action: `uses: pranavg21/cloudleak@vX.Y.(Z-1)`, or that tag's commit SHA.

Maintainers fix forward. Revert the faulty change on `main` with `git revert` in a pull request, then
release `X.Y.(Z+1)`. A version number is never reused: PyPI refuses it, and users may have pinned it.

## Yank a release

Yank when a release gives wrong results, fails to install, or has a security problem:

1. On pypi.org, open cloudleak-cli → Manage → Releases → `X.Y.Z` → Options → **Yank**. Give a reason
   that names the fixed version. Unpinned installs and version ranges then skip `X.Y.Z`; an exact pin
   (`==X.Y.Z`) still installs it, so existing lockfiles keep working.
2. On GitHub, edit the `vX.Y.Z` release: add "(yanked)" to the title and put the reason and the
   replacement version at the top of the notes. Keep the tag.
3. Leave the container image in place unless it is a security problem, because deleting a package version
   breaks every pinned pull. For a security problem, delete that version under the repository's Packages →
   cloudleak → Manage versions, and publish a GitHub Security Advisory (see [SECURITY.md](SECURITY.md)).
4. Record the yank in the next release's changelog entry.

Do not delete a PyPI release. The number can never be reused, and pinned installs break. If a secret was
published, rotate the secret first. Deletion does not remove copies that mirrors and caches already hold.
