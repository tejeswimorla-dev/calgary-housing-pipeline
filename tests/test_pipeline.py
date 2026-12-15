"""End-to-end tests: full pipeline runs against fake fetchers and a temp DB."""

import pandas as pd

from calgary_housing import load, pipeline, report, transform
from tests.conftest import permit


class FakeSource:
    """Stands in for the extract functions and records what it was asked for."""

    def __init__(self, batches):
        self.batches = list(batches)
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return self.batches.pop(0)


def test_incremental_second_run(tmp_path, raw_permits, raw_rates):
    db = tmp_path / "test.db"
    permits_src = FakeSource([
        raw_permits,
        [permit("BP2026-00099", applied="2026-11-20T00:00:00.000",
                updated="2026-12-01T09:00:00.000Z")],
    ])
    rates_src = FakeSource([raw_rates, []])

    first = pipeline.run(db, tmp_path / "rep", "2024-01-01", "2026-11",
                         fetch_permits=permits_src, fetch_rates=rates_src)
    second = pipeline.run(db, tmp_path / "rep", "2024-01-01", "2026-11",
                          fetch_permits=permits_src, fetch_rates=rates_src)

    # first run: no watermark; second run: asks only for changes since last run
    assert permits_src.calls[0]["watermark"] is None
    assert permits_src.calls[1]["watermark"] == "2026-11-02T10:00:00.000Z"
    # rates re-read a 30-day lookback window to catch late-published values
    assert rates_src.calls[1]["start_date"] == "2026-10-04"

    assert first["permits_loaded"] == 3 and first["permits_rejected"] == 2
    assert second["permits_loaded"] == 1
    assert second["permits_total"] == 4


def test_report_outputs(tmp_path, raw_permits, raw_rates):
    db = tmp_path / "test.db"
    stats = pipeline.run(db, tmp_path / "rep", "2024-01-01", "2026-11",
                         fetch_permits=FakeSource([raw_permits]),
                         fetch_rates=FakeSource([raw_rates]))

    summary = pd.read_csv(tmp_path / "rep" / "monthly_summary.csv")
    oct_row = summary[summary.month == "2026-10"].iloc[0]
    assert oct_row.permits == 3
    assert oct_row.housing_units == 1 + 4 + 0
    assert oct_row.overnight_rate == 2.75
    assert oct_row.prime_rate == 4.95

    md = (tmp_path / "rep" / "monthly_summary.md").read_text()
    assert "through 2026-11" in md
    assert stats["report"].endswith("monthly_summary.md")


def test_report_excludes_months_after_cutoff():
    conn = load.connect(":memory:")
    clean, _ = transform.clean_permits([
        permit("A", applied="2026-11-15"), permit("B", applied="2026-12-02"),
    ])
    load.load_permits(conn, clean)
    summary, _ = report.build_report(conn, "2026-11")
    assert list(summary["month"]) == ["2026-11"]  # partial December excluded
    conn.close()


def test_previous_month():
    assert report.previous_month(pd.Timestamp("2026-12-14")) == "2026-11"
    assert report.previous_month(pd.Timestamp("2027-01-03")) == "2026-12"
