# _*_ coding: utf-8 _*_
"""Shared helpers for the PostgreSQL search tests.

Integration tests are selected with ``-m postgresql`` (or deselected with
``-m "not postgresql"``). When the psycopg driver is not installed, the whole
integration group is skipped instead of erroring, so the unit tests still run.
"""

import importlib.util

import pytest

from ._helpers import make_unit_engine

HAS_PSYCOPG = importlib.util.find_spec("psycopg") is not None


def pytest_collection_modifyitems(config, items):
    if HAS_PSYCOPG:
        return
    skip = pytest.mark.skip(reason="psycopg (fhirpath[postgresql]) is not installed")
    for item in items:
        if "postgresql" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def unit_engine():
    return make_unit_engine()
