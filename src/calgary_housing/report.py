"""Report: monthly permit activity alongside interest-rate trends.

All aggregation is plain SQL against the SQLite database, so the same queries
port almost unchanged to PostgreSQL or BigQuery.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

# Monthly city-wide totals joined to the monthly average of each rate series.
MONTHLY_SUMMARY_SQL = """
WITH permits_m AS (
    SELECT substr(applieddate, 1, 7)          AS month,
           COUNT(*)                           AS permits,
           SUM(permitclassmapped = 'Residential') AS residential_permits,
           SUM(housingunits)                  AS housing_units,
           ROUND(SUM(estprojectcost) / 1e6, 1) AS est_cost_millions
    FROM permits
    GROUP BY month
),
rates_m AS (
    SELECT substr(obs_date, 1, 7) AS month,
           ROUND(AVG(CASE WHEN series_id = 'V39079'    THEN value END), 2) AS overnight_rate,
           ROUND(AVG(CASE WHEN series_id = 'V80691311' THEN value END), 2) AS prime_rate,
           ROUND(AVG(CASE WHEN series_id = 'V80691335' THEN value END), 2) AS mortgage_5yr
    FROM rates
    GROUP BY month
)
SELECT p.month, p.permits, p.residential_permits, p.housing_units, p.est_cost_millions,
       r.overnight_rate, r.prime_rate, r.mortgage_5yr
FROM permits_m p
LEFT JOIN rates_m r USING (month)
WHERE p.month <= :last_month
ORDER BY p.month
"""

# Permit counts per community per month.
COMMUNITY_MONTHLY_SQL = """
SELECT substr(applieddate, 1, 7)    AS month,
       COALESCE(communityname, 'UNKNOWN') AS community,
       COUNT(*)                     AS permits,
       SUM(housingunits)            AS housing_units
FROM permits
WHERE substr(applieddate, 1, 7) <= :last_month
GROUP BY month, community
ORDER BY month, permits DESC, community
"""


def previous_month(today: pd.Timestamp | None = None) -> str:
    """The most recent *complete* month, e.g. '2026-11' when run in December."""
    today = today or pd.Timestamp.today()
    return (today.to_period("M") - 1).strftime("%Y-%m")


def build_report(conn: sqlite3.Connection, last_month: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    params = {"last_month": last_month}
    summary = pd.read_sql_query(MONTHLY_SUMMARY_SQL, conn, params=params)
    community = pd.read_sql_query(COMMUNITY_MONTHLY_SQL, conn, params=params)
    return summary, community


def _markdown_table(df: pd.DataFrame) -> str:
    """Render a small DataFrame as a GitHub Markdown table (no extra deps)."""
    header = "| " + " | ".join(df.columns) + " |"
    divider = "|" + "|".join("---" for _ in df.columns) + "|"
    body = [
        "| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |"
        for row in df.itertuples(index=False)
    ]
    return "\n".join([header, divider, *body])


def render_markdown(summary: pd.DataFrame, community: pd.DataFrame, last_month: str) -> str:
    recent = summary.tail(12)
    top = community[community["month"] == last_month].head(10)
    return "\n".join(
        [
            f"# Calgary building permits vs. interest rates (through {last_month})",
            "",
            "## Last 12 months, city-wide",
            "",
            "Rates are monthly averages, in percent. Cost is estimated project cost in $ millions.",
            "",
            _markdown_table(recent),
            "",
            f"## Top 10 communities by permits applied, {last_month}",
            "",
            _markdown_table(top) if len(top) else "_No permits for this month._",
            "",
        ]
    )


def write_report(conn: sqlite3.Connection, report_dir: Path | str, last_month: str) -> Path:
    """Write CSVs + a Markdown summary; return the Markdown path."""
    report_dir = Path(report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    summary, community = build_report(conn, last_month)
    summary.to_csv(report_dir / "monthly_summary.csv", index=False)
    community.to_csv(report_dir / "community_monthly.csv", index=False)
    md_path = report_dir / "monthly_summary.md"
    md_path.write_text(render_markdown(summary, community, last_month), encoding="utf-8")
    return md_path
