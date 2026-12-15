"""Shared test fixtures: fake HTTP session and sample API payloads.

Tests never call the real APIs. The sample records below mirror the real
response shapes (checked against the live APIs) including their messiness:
numbers as strings, blank fields, missing keys, duplicates.
"""

import pytest


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    """Returns queued payloads in order and records every request made."""

    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": dict(params or {})})
        return FakeResponse(self.payloads.pop(0))


def permit(num, applied="2026-10-05T00:00:00.000", community="BELTLINE",
           updated="2026-11-01T10:00:00.000Z", **extra):
    rec = {
        "permitnum": num,
        "statuscurrent": "Issued Permit",
        "applieddate": applied,
        "permittype": "Residential Improvement Project",
        "permitclassmapped": "Residential",
        "workclassgroup": "New",
        "housingunits": "1",
        "estprojectcost": "250000.00",
        "communitycode": "BLN",
        "communityname": community,
        ":updated_at": updated,
    }
    rec.update(extra)
    return rec


@pytest.fixture
def raw_permits():
    return [
        permit("BP2026-00001"),
        permit("BP2026-00002", community="  bridgeland/riverside ", housingunits="4"),
        # duplicate of 00001 with a newer update -> should win
        permit("BP2026-00001", updated="2026-11-02T10:00:00.000Z", statuscurrent="Completed"),
        # messy values: blank cost, non-numeric units, missing community key
        {**permit("BP2026-00003", estprojectcost="", housingunits="n/a"), "communityname": ""},
        # rejects
        permit("", applied="2026-10-07T00:00:00.000"),
        permit("BP2026-00004", applied="not-a-date"),
    ]


@pytest.fixture
def raw_rates():
    return [
        {"d": "2026-10-01", "V39079": {"v": "2.75"}, "V80691335": {"v": "6.30"}},
        {"d": "2026-10-02", "V39079": {"v": "2.75"}, "V80691311": {"v": "4.95"}},
        {"d": "2026-11-03", "V39079": {"v": "2.50"}, "V80691335": {"v": "6.20"}},
        {"d": "2026-11-04", "V39079": {"v": ""}},  # bad value -> rejected
    ]
