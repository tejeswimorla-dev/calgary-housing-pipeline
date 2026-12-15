"""Extract: pull raw records from the two public APIs.

Both functions accept an optional ``session`` (anything with a ``get`` method
that returns a requests-like response). Production code passes nothing and
gets a real ``requests.Session``; tests pass a fake, so no test ever touches
the network.
"""

from __future__ import annotations

import logging

import requests

from calgary_housing import config

log = logging.getLogger(__name__)


def build_permits_where(start_date: str, watermark: str | None) -> str:
    """Build the SoQL WHERE clause for an incremental permits pull.

    First run (no watermark): everything applied on/after ``start_date``.
    Later runs: only rows the City changed since our last run (``:updated_at``),
    still limited to the same date window.

    We use ``>=`` rather than ``>`` on the watermark: re-reading the handful of
    rows that share the boundary timestamp is harmless because the load step
    upserts, while ``>`` could silently skip rows written in the same instant.
    """
    clause = f"applieddate >= '{start_date}'"
    if watermark:
        clause += f" AND :updated_at >= '{watermark}'"
    return clause


def fetch_permits(
    start_date: str,
    watermark: str | None = None,
    session=None,
    page_size: int = config.PERMITS_PAGE_SIZE,
) -> list[dict]:
    """Fetch building permits, paging until the API returns a short page."""
    session = session or requests.Session()
    params = {
        "$select": ",".join(config.PERMIT_COLUMNS),
        "$where": build_permits_where(start_date, watermark),
        "$order": ":id",  # stable order so offset paging never skips/repeats
        "$limit": page_size,
    }
    records: list[dict] = []
    offset = 0
    while True:
        params["$offset"] = offset
        resp = session.get(
            config.PERMITS_URL, params=params, timeout=config.HTTP_TIMEOUT_SECONDS
        )
        resp.raise_for_status()
        page = resp.json()
        records.extend(page)
        log.info("permits: fetched %d rows at offset %d", len(page), offset)
        if len(page) < page_size:
            break
        offset += page_size
    return records


def fetch_rates(start_date: str, session=None) -> list[dict]:
    """Fetch daily/weekly observations for all configured Bank of Canada series.

    Returns the raw ``observations`` list, e.g.
    ``[{"d": "2026-12-02", "V39079": {"v": "2.50"}, ...}, ...]``.
    Series published on different days simply omit their key on other dates.
    """
    session = session or requests.Session()
    url = config.BOC_URL.format(series=",".join(config.BOC_SERIES))
    resp = session.get(
        url, params={"start_date": start_date}, timeout=config.HTTP_TIMEOUT_SECONDS
    )
    resp.raise_for_status()
    observations = resp.json().get("observations", [])
    log.info("rates: fetched %d observation dates", len(observations))
    return observations
