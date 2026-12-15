from calgary_housing import extract
from tests.conftest import FakeSession, permit


def test_where_clause_first_run_has_no_watermark():
    assert extract.build_permits_where("2024-01-01", None) == "applieddate >= '2024-01-01'"


def test_where_clause_incremental_uses_updated_at():
    clause = extract.build_permits_where("2024-01-01", "2026-11-01T10:00:00.000Z")
    assert ":updated_at >= '2026-11-01T10:00:00.000Z'" in clause
    assert "applieddate >= '2024-01-01'" in clause


def test_fetch_permits_pages_until_short_page():
    pages = [
        [permit("A"), permit("B")],  # full page (page_size=2)
        [permit("C"), permit("D")],  # full page
        [permit("E")],               # short page -> stop
    ]
    session = FakeSession(pages)
    rows = extract.fetch_permits("2024-01-01", session=session, page_size=2)

    assert [r["permitnum"] for r in rows] == ["A", "B", "C", "D", "E"]
    assert [c["params"]["$offset"] for c in session.calls] == [0, 2, 4]
    assert session.calls[0]["params"]["$order"] == ":id"


def test_fetch_permits_empty_result_makes_one_call():
    session = FakeSession([[]])
    assert extract.fetch_permits("2024-01-01", session=session, page_size=2) == []
    assert len(session.calls) == 1


def test_fetch_rates_requests_all_series(raw_rates):
    session = FakeSession([{"observations": raw_rates}])
    obs = extract.fetch_rates("2026-10-01", session=session)

    assert obs == raw_rates
    url = session.calls[0]["url"]
    assert "V39079,V80691311,V80691335" in url
    assert session.calls[0]["params"] == {"start_date": "2026-10-01"}
