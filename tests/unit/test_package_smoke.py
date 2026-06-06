"""Smoke tests for the initial Python package layout."""

from importlib import import_module

import dtm_sr


def test_package_exposes_version() -> None:
    assert dtm_sr.__version__ == "0.1.0"


def test_initial_package_boundaries_are_importable() -> None:
    package_names = [
        "dtm_sr.domain",
        "dtm_sr.application",
        "dtm_sr.infrastructure",
        "dtm_sr.interfaces",
        "dtm_sr.ml",
    ]

    for package_name in package_names:
        module = import_module(package_name)
        assert module.__name__ == package_name
