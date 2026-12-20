"""scripts/check_focus_conformance.py turns focus-validator JUnit results into a CI verdict."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_focus_conformance.py"


def junit(tmp_path: Path, name: str, failed: list[str], passed: int = 3) -> Path:
    cases = [f'<testcase name="Ok-{i} :: Type"/>' for i in range(passed)]
    cases += [f'<testcase name="{rule} :: Validation"><failure message="{rule} failed"/></testcase>' for rule in failed]
    path = tmp_path / name
    path.write_text(f'<testsuites><testsuite name="focus">{"".join(cases)}</testsuite></testsuites>')
    return path


def run(*paths: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, paths)], capture_output=True, text=True,
                          check=False)


def test_only_known_validator_defects_pass(tmp_path):
    result = run(junit(tmp_path, "a.xml", ["CommitmentDiscountStatus-C-005-M", "InvoiceId-C-005-C"]))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "CommitmentDiscountStatus-C-005-M" in result.stdout  # each accepted failure is shown with its reason


def test_any_other_failed_rule_fails(tmp_path):
    result = run(junit(tmp_path, "a.xml", []), junit(tmp_path, "b.xml", ["CostAndUsage-D-036-M"]))
    assert result.returncode == 1
    assert "b.xml" in result.stdout and "CostAndUsage-D-036-M" in result.stdout


def test_no_results_is_an_error(tmp_path):
    assert run(junit(tmp_path, "a.xml", [], passed=0)).returncode == 2
    missing = tmp_path / "missing.xml"
    assert run(missing).returncode == 2
    assert run().returncode == 2
