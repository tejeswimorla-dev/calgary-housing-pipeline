"""Transform: clean and validate raw API records.

Each cleaner returns two DataFrames: ``(clean, rejected)``. Rejected rows keep
a ``reject_reason`` so bad data is visible and countable instead of silently
dropped - the same idea as a reject file in a classic ETL job.
"""

from __future__ import annotations

import pandas as pd

from calgary_housing import config

DATE_COLUMNS = ["applieddate", "issueddate", "completeddate"]
NUMERIC_COLUMNS = ["housingunits", "estprojectcost", "totalsqft", "latitude", "longitude"]
TEXT_COLUMNS = [
    "permitnum",
    "statuscurrent",
    "permittype",
    "permitclassmapped",
    "workclassgroup",
    "communitycode",
    "communityname",
]


def _empty_to_na(series: pd.Series) -> pd.Series:
    """Trim whitespace and turn empty strings into missing values."""
    cleaned = series.astype("string").str.strip()
    return cleaned.mask(cleaned == "")


def clean_permits(records: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Clean raw permit records.

    Rules:
    * every expected column exists (missing keys in the JSON become NA)
    * text trimmed; empty strings -> NA; community names upper-cased
    * dates parsed to ISO ``YYYY-MM-DD`` strings; unparseable -> NA
    * numbers parsed; unparseable -> NA; housing units default to 0
    * reject rows with no permit number or no applied date
    * de-duplicate on permit number, keeping the most recently updated row
    """
    df = pd.DataFrame(records)
    for col in config.PERMIT_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA
    df = df[config.PERMIT_COLUMNS].rename(columns={":updated_at": "source_updated_at"})

    for col in TEXT_COLUMNS:
        df[col] = _empty_to_na(df[col])
    df["communityname"] = df["communityname"].str.upper()
    df["permitnum"] = df["permitnum"].str.upper()

    for col in DATE_COLUMNS:
        parsed = pd.to_datetime(df[col], errors="coerce")
        df[col] = parsed.dt.strftime("%Y-%m-%d").astype("string")

    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["housingunits"] = df["housingunits"].fillna(0).astype("int64")

    df["source_updated_at"] = _empty_to_na(df["source_updated_at"])

    reasons = pd.Series(pd.NA, index=df.index, dtype="string")
    reasons = reasons.mask(df["applieddate"].isna(), "missing applieddate")
    reasons = reasons.mask(df["permitnum"].isna(), "missing permitnum")
    rejected = df[reasons.notna()].assign(reject_reason=reasons[reasons.notna()])
    clean = df[reasons.isna()]

    clean = (
        clean.sort_values("source_updated_at", na_position="first")
        .drop_duplicates(subset="permitnum", keep="last")
        .reset_index(drop=True)
    )
    return clean, rejected.reset_index(drop=True)


def clean_rates(observations: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Reshape Bank of Canada observations into a long table.

    Input (wide, one dict per date):
        {"d": "2026-12-02", "V39079": {"v": "2.50"}, "V80691335": {"v": "6.19"}}
    Output (long, one row per date + series):
        obs_date | series_id | value
    """
    rows = []
    for obs in observations:
        for series_id in config.BOC_SERIES:
            if series_id in obs:
                rows.append(
                    {
                        "obs_date": obs.get("d"),
                        "series_id": series_id,
                        "raw_value": (obs[series_id] or {}).get("v"),
                    }
                )
    df = pd.DataFrame(rows, columns=["obs_date", "series_id", "raw_value"])

    parsed_dates = pd.to_datetime(df["obs_date"], errors="coerce")
    df["obs_date"] = parsed_dates.dt.strftime("%Y-%m-%d").astype("string")
    df["value"] = pd.to_numeric(df["raw_value"], errors="coerce")

    reasons = pd.Series(pd.NA, index=df.index, dtype="string")
    reasons = reasons.mask(df["value"].isna(), "non-numeric value")
    reasons = reasons.mask(df["obs_date"].isna(), "bad date")
    rejected = df[reasons.notna()].assign(reject_reason=reasons[reasons.notna()])

    clean = (
        df[reasons.isna()][["obs_date", "series_id", "value"]]
        .drop_duplicates(subset=["obs_date", "series_id"], keep="last")
        .reset_index(drop=True)
    )
    return clean, rejected.reset_index(drop=True)
