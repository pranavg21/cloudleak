"""A selected historical month should never infer its base from the future."""

import json

import pytest

from cloudleak.cli import main
from tests.test_export_shapes import write
from tests.test_report_decisions import charge


@pytest.mark.parametrize("current,expected", [("07", "06"), ("08", "07")])
@pytest.mark.parametrize("split", [False, True])
def test_infer_prior_period_relative_to_current(tmp_path, capsys, current, expected, split):
    rows = [charge(f"2026-{n:02}", BilledCost=str(10 * (n - 5))) for n in range(6, 10)]
    paths = [str(write(tmp_path / "before.csv", rows))]
    if split:
        paths.append(str(write(tmp_path / "after.csv", rows[1:])))
    assert main(["variance", *paths, "--current", f"2026-{current}", "--format", "json"]) == 0
    bridge, = json.loads(capsys.readouterr().out)["variance"]
    assert (bridge["base_period"], bridge["current_period"], bridge["delta"]) == (
        f"2026-{expected}", f"2026-{current}", "10.00")


def test_no_earlier_base_requires_explicit_selection(tmp_path, capsys):
    path = write(tmp_path / "data.csv", [charge("2026-06"), charge("2026-07"), charge("2026-08")])
    assert main(["variance", str(path), "--current", "2026-06"]) == 2
    assert "--base" in capsys.readouterr().err
    assert main(["variance", str(path), "--current", "2026-06", "--base", "2026-08"]) == 0
