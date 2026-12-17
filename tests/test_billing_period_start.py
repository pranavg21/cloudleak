"""A billing period starts at 00:00 UTC on its first day.

A start on the last day of a month at another time is what a local midnight looks like after conversion to
UTC: 2026-10-01T00:00:00+05:30 becomes 2026-09-30T18:30:00Z. The month taken from it is wrong, so the run
exits 2. Any other non-midnight start keeps the month of its UTC date and is reported as INFO: Google-style
FOCUS views state periods in Los Angeles time, so 07:00 or 08:00 UTC on the 1st is the right month.
"""

from __future__ import annotations

import json

import duckdb
import pytest

from cloudleak.cli import main
from tests.conftest import aws_row, write_csv

PROVIDERS = {
    "aws": ("bill_billing_period_start_date",
            aws_row(line_item_usage_start_date="2026-10-05T00:00:00Z", bill_invoice_id="INV-10")),
    "azure": ("BillingPeriodStartDate",
              {"SubscriptionId": "S-1", "CostInBillingCurrency": "70", "MeterCategory": "Compute",
               "ChargeType": "Usage", "BillingCurrency": "EUR", "Date": "2026-10-05"}),
    "focus": ("BillingPeriodStart",
              {"BilledCost": "10", "EffectiveCost": "10", "ChargePeriodStart": "2026-10-05T00:00:00Z",
               "ChargePeriodEnd": "2026-10-06T00:00:00Z", "BillingPeriodEnd": "2026-11-01T00:00:00Z",
               "ChargeCategory": "Usage", "BillingCurrency": "USD", "ServiceName": "Compute",
               "InvoiceId": "I-1", "BillingAccountId": "B-1"}),
}


def export(tmp_path, provider: str, fmt: str, period: str):
    """fmt "csv" writes the period as text; "parquet" writes it as a TIMESTAMPTZ column."""
    column, row = PROVIDERS[provider]
    header = list(dict.fromkeys([*row, column]))
    source = write_csv(tmp_path / f"{provider}-src.csv", header, [{**row, column: period}])
    if fmt == "csv":
        return source
    target = tmp_path / f"{provider}.parquet"
    con = duckdb.connect()
    columns = ", ".join(f'CAST("{name}" AS TIMESTAMPTZ) AS "{name}"' if name == column else f'"{name}"'
                        for name in header)
    con.sql(f"SELECT {columns} FROM read_csv('{source.as_posix()}', all_varchar=true, header=true)"
            ).write_parquet(str(target))
    con.close()
    source.unlink()
    return target


def doctor(tmp_path, path) -> tuple[int, dict]:
    out = tmp_path / "doctor.json"
    code = main(["doctor", "-q", "--fail-on", "never", "-o", str(out), str(path)])
    return code, json.loads(out.read_text(encoding="utf-8")) if code != 2 else {}


def period_infos(report: dict) -> list[dict]:
    return [r for r in report["doctor"]["results"] if r["check_id"] == "CL-ING-006" and r["status"] == "INFO"]


@pytest.mark.parametrize("provider", sorted(PROVIDERS))
@pytest.mark.parametrize(("fmt", "period", "shown"), [
    ("csv", "2026-09-30T18:30:00Z", "2026-09-30T18:30:00Z"),
    ("parquet", "2026-10-01 00:00:00 Asia/Kolkata", "2026-09-30 18:30:00+00"),
])
def test_period_start_shifted_onto_the_previous_month_exits_2(tmp_path, capsys, provider, fmt, period, shown):
    path = export(tmp_path, provider, fmt, period)
    assert main(["doctor", str(path)]) == 2
    err = capsys.readouterr().err
    assert path.name in err and PROVIDERS[provider][0] in err and shown in err
    assert "00:00 UTC on its first day" in err


@pytest.mark.parametrize("provider", sorted(PROVIDERS))
@pytest.mark.parametrize(("fmt", "period"), [
    ("csv", "2026-10-01T07:00:00Z"),
    ("parquet", "2026-10-01 00:00:00 America/Los_Angeles"),
])
def test_los_angeles_midnight_keeps_the_month_and_is_reported_as_info(tmp_path, provider, fmt, period):
    code, report = doctor(tmp_path, export(tmp_path, provider, fmt, period))
    assert code != 2
    assert {p["billing_period"] for p in report["periods"]} == {"2026-10"}
    infos = period_infos(report)
    assert len(infos) == 1 and PROVIDERS[provider][0] in infos[0]["message"]
    assert "07:00:00" in infos[0]["message"]


@pytest.mark.parametrize("provider", sorted(PROVIDERS))
@pytest.mark.parametrize(("fmt", "period"), [("csv", "2026-10-01T00:00:00Z"), ("parquet", "2026-10-01 00:00:00 UTC")])
def test_midnight_utc_start_is_accepted_without_a_message(tmp_path, provider, fmt, period):
    code, report = doctor(tmp_path, export(tmp_path, provider, fmt, period))
    assert code != 2
    assert {p["billing_period"] for p in report["periods"]} == {"2026-10"}
    assert period_infos(report) == []


def test_non_utc_offset_hint_says_converting_local_midnight_is_not_a_fix(tmp_path, capsys):
    path = export(tmp_path, "focus", "csv", "2026-10-01T00:00:00+05:30")
    assert main(["doctor", str(path)]) == 2
    err = capsys.readouterr().err
    assert "00:00 UTC on its first day" in err and "not a fix" in err
