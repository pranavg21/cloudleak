"""Billing timestamps must be UTC. A non-UTC offset is refused, never converted into another month."""

from __future__ import annotations

import json

import pytest

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_row, write_csv

FOCUS_COLS = ["BilledCost", "EffectiveCost", "ChargePeriodStart", "ChargePeriodEnd", "BillingPeriodStart",
              "BillingPeriodEnd", "ChargeCategory", "BillingCurrency", "ServiceName", "InvoiceId", "BillingAccountId"]


def focus_month(tmp_path, *, charge_zone: str, period_zone: str, name: str = "focus-2026-10.csv"):
    rows = [{
        "BilledCost": "10", "EffectiveCost": "10",
        "ChargePeriodStart": f"2026-10-{d:02d}T00:00:00{charge_zone}",
        "ChargePeriodEnd": f"2026-10-{d:02d}T23:59:59{charge_zone}",
        "BillingPeriodStart": f"2026-10-01T00:00:00{period_zone}",
        "BillingPeriodEnd": f"2026-11-01T00:00:00{period_zone}",
        "ChargeCategory": "Usage", "BillingCurrency": "USD", "ServiceName": "Compute",
        "InvoiceId": "I-1", "BillingAccountId": "B-1",
    } for d in range(1, 32)]
    return write_csv(tmp_path / name, FOCUS_COLS, rows)


@pytest.mark.parametrize("offset", ["+05:30", "-07:00", "+0100", "+09"])
def test_focus_period_with_non_utc_offset_exits_2_naming_file_column_and_value(tmp_path, capsys, offset):
    path = focus_month(tmp_path, charge_zone="Z", period_zone=offset)
    assert main(["doctor", str(path)]) == 2
    err = capsys.readouterr().err
    assert "focus-2026-10.csv" in err
    assert "BillingPeriodStart" in err
    assert f"2026-10-01T00:00:00{offset}" in err


def test_offset_in_charge_period_names_that_column(tmp_path, capsys):
    path = focus_month(tmp_path, charge_zone="+05:30", period_zone="Z")
    assert main(["reconcile", str(path), "--period", "2026-10", "--total", "310", "--currency", "USD"]) == 2
    err = capsys.readouterr().err
    assert "ChargePeriodStart" in err
    assert "2026-10-01T00:00:00+05:30" in err


def test_native_aws_export_with_offset_is_refused_too(tmp_path, capsys):
    path = write_csv(tmp_path / "cur.csv", AWS_COLS,
                     [aws_row(line_item_usage_start_date="2026-07-01T00:00:00-04:00")])
    assert main(["audit", str(path)]) == 2
    err = capsys.readouterr().err
    assert "cur.csv" in err and "line_item_usage_start_date" in err and "2026-07-01T00:00:00-04:00" in err


@pytest.mark.parametrize("zone", ["Z", "+00:00", " UTC"])
def test_utc_designators_are_accepted_and_keep_the_month(tmp_path, zone):
    path = focus_month(tmp_path, charge_zone=zone, period_zone=zone)
    out = tmp_path / "report.json"
    assert main(["doctor", "-q", "-o", str(out), str(path)]) in (0, 1)
    periods = json.loads(out.read_text())["periods"]
    assert {p["billing_period"] for p in periods} == {"2026-10"}
    assert all(p["days_covered"] == 31 for p in periods)


@pytest.mark.parametrize("column", ["period", "charge"])
def test_zone_names_ending_in_z_are_matched_exactly(tmp_path, capsys, column):
    """'NZ' is New Zealand time, not 'Z'. 2026-09-01 00:00 NZ is 2026-08-31 12:00 UTC: August."""
    zones = {"charge_zone": " NZ", "period_zone": "Z"} if column == "charge" else {"charge_zone": "Z",
                                                                                  "period_zone": " NZ"}
    path = focus_month(tmp_path, **zones)
    assert main(["doctor", str(path)]) == 2
    err = capsys.readouterr().err
    assert "non-UTC offset" in err and " NZ'" in err


@pytest.mark.parametrize("zone", ["Z", " UTC", " Etc/UTC", " GMT", "+00:00"])
def test_exact_utc_zones_are_accepted(tmp_path, zone):
    path = focus_month(tmp_path, charge_zone=zone, period_zone=zone)
    out = tmp_path / "report.json"
    assert main(["doctor", "-q", "-o", str(out), str(path)]) in (0, 1)
    periods = json.loads(out.read_text())["periods"]
    assert {p["billing_period"] for p in periods} == {"2026-10"}
