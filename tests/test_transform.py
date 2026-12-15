import pandas as pd

from calgary_housing import transform


def test_clean_permits_dedupes_keeping_latest(raw_permits):
    clean, _ = transform.clean_permits(raw_permits)
    assert clean["permitnum"].is_unique
    row = clean.set_index("permitnum").loc["BP2026-00001"]
    assert row["statuscurrent"] == "Completed"


def test_clean_permits_rejects_missing_keys_and_bad_dates(raw_permits):
    clean, rejected = transform.clean_permits(raw_permits)
    assert set(rejected["reject_reason"]) == {"missing permitnum", "missing applieddate"}
    assert "BP2026-00004" not in set(clean["permitnum"])
    assert len(clean) == 3


def test_clean_permits_types_and_text(raw_permits):
    clean, _ = transform.clean_permits(raw_permits)
    by_num = clean.set_index("permitnum")

    assert by_num.loc["BP2026-00002", "communityname"] == "BRIDGELAND/RIVERSIDE"
    assert by_num.loc["BP2026-00002", "housingunits"] == 4
    assert by_num.loc["BP2026-00001", "applieddate"] == "2026-10-05"
    assert by_num.loc["BP2026-00001", "estprojectcost"] == 250000.0

    messy = by_num.loc["BP2026-00003"]
    assert pd.isna(messy["communityname"])  # "" -> missing
    assert pd.isna(messy["estprojectcost"])  # "" -> missing
    assert messy["housingunits"] == 0        # "n/a" -> default 0


def test_clean_permits_adds_missing_columns():
    clean, _ = transform.clean_permits([{"permitnum": "X1", "applieddate": "2026-01-01"}])
    assert "issueddate" in clean.columns
    assert "source_updated_at" in clean.columns


def test_clean_rates_reshapes_to_long(raw_rates):
    clean, rejected = transform.clean_rates(raw_rates)
    assert list(clean.columns) == ["obs_date", "series_id", "value"]
    assert len(clean) == 6
    assert len(rejected) == 1
    oct1 = clean[(clean.obs_date == "2026-10-01") & (clean.series_id == "V80691335")]
    assert oct1["value"].item() == 6.30
