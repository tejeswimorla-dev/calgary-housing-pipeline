"""Load: write clean data into SQLite with upserts and a high-water mark.

Design:
* ``permits`` keyed by ``permitnum``; ``rates`` keyed by (series_id, obs_date)
* ``INSERT ... ON CONFLICT DO UPDATE`` (upsert) makes every load idempotent:
  re-running the same batch changes nothing, and a changed permit is updated
* ``load_state`` stores the watermark per source. Data rows and the new
  watermark are written in ONE transaction, so a crash can never leave the
  watermark ahead of the data (which would lose records forever).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS permits (
    permitnum          TEXT PRIMARY KEY,
    statuscurrent      TEXT,
    applieddate        TEXT NOT NULL,
    issueddate         TEXT,
    completeddate      TEXT,
    permittype         TEXT,
    permitclassmapped  TEXT,
    workclassgroup     TEXT,
    housingunits       INTEGER NOT NULL DEFAULT 0,
    estprojectcost     REAL,
    totalsqft          REAL,
    communitycode      TEXT,
    communityname      TEXT,
    latitude           REAL,
    longitude          REAL,
    source_updated_at  TEXT,
    loaded_at          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_permits_applied ON permits (applieddate);
CREATE INDEX IF NOT EXISTS idx_permits_community ON permits (communityname);

CREATE TABLE IF NOT EXISTS rates (
    series_id  TEXT NOT NULL,
    obs_date   TEXT NOT NULL,
    value      REAL NOT NULL,
    loaded_at  TEXT NOT NULL,
    PRIMARY KEY (series_id, obs_date)
);

CREATE TABLE IF NOT EXISTS load_state (
    source       TEXT PRIMARY KEY,
    watermark    TEXT,
    last_run_at  TEXT NOT NULL,
    rows_loaded  INTEGER NOT NULL
);
"""


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open (creating if needed) the database and ensure the schema exists."""
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    return conn


def get_watermark(conn: sqlite3.Connection, source: str) -> str | None:
    row = conn.execute(
        "SELECT watermark FROM load_state WHERE source = ?", (source,)
    ).fetchone()
    return row[0] if row else None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _records(df: pd.DataFrame, columns: list[str]) -> list[tuple]:
    """Convert a DataFrame to plain tuples, turning pandas NA/NaN into None."""
    subset = df[columns].astype(object)
    return [tuple(row) for row in subset.where(subset.notna(), None).itertuples(index=False)]


def _upsert(conn, table: str, key: list[str], df: pd.DataFrame) -> int:
    columns = list(df.columns) + ["loaded_at"]
    df = df.assign(loaded_at=_now())
    placeholders = ", ".join("?" for _ in columns)
    updates = ", ".join(f"{c} = excluded.{c}" for c in columns if c not in key)
    sql = (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({', '.join(key)}) DO UPDATE SET {updates}"
    )
    rows = _records(df, columns)
    conn.executemany(sql, rows)
    return len(rows)


def _set_state(conn, source: str, watermark: str | None, rows: int) -> None:
    conn.execute(
        "INSERT INTO load_state (source, watermark, last_run_at, rows_loaded) "
        "VALUES (?, ?, ?, ?) "
        "ON CONFLICT (source) DO UPDATE SET "
        "watermark = COALESCE(excluded.watermark, load_state.watermark), "
        "last_run_at = excluded.last_run_at, rows_loaded = excluded.rows_loaded",
        (source, watermark, _now(), rows),
    )


def load_permits(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    """Upsert permits and advance the permits watermark atomically."""
    new_watermark = df["source_updated_at"].max() if len(df) else None
    if pd.isna(new_watermark):
        new_watermark = None
    with conn:  # one transaction: commit both, or roll back both
        n = _upsert(conn, "permits", ["permitnum"], df) if len(df) else 0
        _set_state(conn, "permits", new_watermark, n)
    return n


def load_rates(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    """Upsert rate observations; the watermark is the latest observation date."""
    new_watermark = df["obs_date"].max() if len(df) else None
    if pd.isna(new_watermark):
        new_watermark = None
    with conn:
        n = _upsert(conn, "rates", ["series_id", "obs_date"], df) if len(df) else 0
        _set_state(conn, "rates", new_watermark, n)
    return n
