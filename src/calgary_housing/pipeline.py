"""Orchestration: extract -> transform -> load -> report, plus the CLI.

Run it with:
    python -m calgary_housing run            # incremental load + report
    python -m calgary_housing report         # report only, from existing DB
"""

from __future__ import annotations

import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

from calgary_housing import config, extract, load, report, transform

log = logging.getLogger("calgary_housing")

RATES_LOOKBACK_DAYS = 30


def rates_lookback_start(watermark: str) -> str:
    """Start date for the next rates pull: the watermark minus the lookback."""
    return (date.fromisoformat(watermark) - timedelta(days=RATES_LOOKBACK_DAYS)).isoformat()


def run(
    db_path: Path | str = config.DEFAULT_DB_PATH,
    report_dir: Path | str = config.DEFAULT_REPORT_DIR,
    start_date: str = config.DEFAULT_START_DATE,
    last_month: str | None = None,
    fetch_permits=extract.fetch_permits,
    fetch_rates=extract.fetch_rates,
) -> dict:
    """Run the full pipeline once and return run statistics.

    The fetch functions are parameters so tests can swap in fakes.
    """
    conn = load.connect(db_path)
    try:
        # --- Permits: only rows changed since the last run ---
        permits_wm = load.get_watermark(conn, "permits")
        log.info("permits watermark: %s", permits_wm or "none (first run)")
        raw_permits = fetch_permits(start_date=start_date, watermark=permits_wm)
        permits, permit_rejects = transform.clean_permits(raw_permits)
        n_permits = load.load_permits(conn, permits)

        # --- Rates: re-read a lookback window before the last observation ---
        # Weekly series are published a few days late; the lookback catches
        # those late arrivals, and the upsert makes the overlap harmless.
        rates_wm = load.get_watermark(conn, "rates")
        rates_start = rates_lookback_start(rates_wm) if rates_wm else start_date
        raw_rates = fetch_rates(start_date=rates_start)
        rates, rate_rejects = transform.clean_rates(raw_rates)
        n_rates = load.load_rates(conn, rates)

        # --- Report ---
        last_month = last_month or report.previous_month()
        md_path = report.write_report(conn, report_dir, last_month)

        stats = {
            "permits_fetched": len(raw_permits),
            "permits_loaded": n_permits,
            "permits_rejected": len(permit_rejects),
            "rates_loaded": n_rates,
            "rates_rejected": len(rate_rejects),
            "permits_total": conn.execute("SELECT COUNT(*) FROM permits").fetchone()[0],
            "report": str(md_path),
        }
        log.info("run complete: %s", stats)
        return stats
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="calgary_housing", description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=str(config.DEFAULT_DB_PATH), help="SQLite file path")
    parser.add_argument("--report-dir", default=str(config.DEFAULT_REPORT_DIR))
    parser.add_argument("--month", help="last month to report, YYYY-MM (default: previous month)")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="incremental extract + load, then report")
    run_p.add_argument("--start-date", default=config.DEFAULT_START_DATE,
                       help="backfill window start used on the first run (YYYY-MM-DD)")
    sub.add_parser("report", help="rebuild the report from the existing database")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.command == "run":
        run(args.db, args.report_dir, args.start_date, args.month)
    else:
        conn = load.connect(args.db)
        try:
            path = report.write_report(conn, args.report_dir, args.month or report.previous_month())
            log.info("report written to %s", path)
        finally:
            conn.close()
