"""Smoke test: proves the package installs and pytest is wired up."""

import calgary_housing


def test_package_has_version():
    assert calgary_housing.__version__ == "0.1.0"
