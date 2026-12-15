import pytest

from calgary_housing import load, transform
from tests.conftest import permit


@pytest.fixture
def conn():
    c = load.connect(":memory:")
    yield c
    c.close()


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_load_permits_is_idempotent(conn, raw_permits):
    clean, _ = transform.clean_permits(raw_permits)
    load.load_permits(conn, clean)
    load.load_permits(conn, clean)  # same batch again
    assert count(conn, "permits") == 3


def test_load_permits_updates_changed_rows(conn):
    first, _ = transform.clean_permits([permit("P1", statuscurrent="In Review")])
    load.load_permits(conn, first)
    later, _ = transform.clean_permits(
        [permit("P1", statuscurrent="Issued Permit", updated="2026-12-01T00:00:00.000Z")]
    )
    load.load_permits(conn, later)

    status = conn.execute("SELECT statuscurrent FROM permits WHERE permitnum='P1'").fetchone()[0]
    assert status == "Issued Permit"
    assert count(conn, "permits") == 1


def test_watermark_tracks_latest_update(conn, raw_permits):
    assert load.get_watermark(conn, "permits") is None
    clean, _ = transform.clean_permits(raw_permits)
    load.load_permits(conn, clean)
    assert load.get_watermark(conn, "permits") == "2026-11-02T10:00:00.000Z"


def test_empty_batch_keeps_previous_watermark(conn, raw_permits):
    clean, _ = transform.clean_permits(raw_permits)
    load.load_permits(conn, clean)
    load.load_permits(conn, clean.iloc[0:0])  # nothing new this run
    assert load.get_watermark(conn, "permits") == "2026-11-02T10:00:00.000Z"


def test_null_values_stored_as_sql_null(conn, raw_permits):
    clean, _ = transform.clean_permits(raw_permits)
    load.load_permits(conn, clean)
    cost = conn.execute(
        "SELECT estprojectcost FROM permits WHERE permitnum='BP2026-00003'"
    ).fetchone()[0]
    assert cost is None


def test_failed_load_rolls_back_data_and_watermark(conn, raw_permits):
    clean, _ = transform.clean_permits(raw_permits)
    broken = clean.copy()
    broken.loc[0, "applieddate"] = None  # violates NOT NULL -> whole batch fails
    with pytest.raises(Exception):
        load.load_permits(conn, broken)
    assert count(conn, "permits") == 0
    assert load.get_watermark(conn, "permits") is None


def test_load_rates_upsert(conn, raw_rates):
    clean, _ = transform.clean_rates(raw_rates)
    load.load_rates(conn, clean)
    load.load_rates(conn, clean)
    assert count(conn, "rates") == 6
    assert load.get_watermark(conn, "rates") == "2026-11-03"
