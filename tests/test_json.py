"""Tests for fhirpath.json.json_default (Decimal handling)."""

import math
from decimal import Decimal

import pytest

from fhirpath.json import json_default


@pytest.mark.parametrize(
    "value, expected",
    [("1E+2", 100), ("7", 7), ("1.0", 1.0), ("1.5", 1.5)],
)
def test_json_default_decimal(value: str, expected: float) -> None:
    result = json_default(Decimal(value))
    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize("value", ["Infinity", "-Infinity"])
def test_json_default_infinite_decimal(value: str) -> None:
    """Regression: an infinite Decimal's exponent is 'F', which raised TypeError."""
    result = json_default(Decimal(value))
    assert isinstance(result, float) and math.isinf(result)


def test_json_default_nan_decimal() -> None:
    assert math.isnan(json_default(Decimal("NaN")))
