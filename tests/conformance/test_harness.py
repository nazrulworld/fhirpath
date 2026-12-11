# _*_ coding: utf-8 _*_
"""Unit tests for the conformance harness's own comparison rules."""

import datetime
from decimal import Decimal

import pytest

from fhirpath.core.types import Quantity
from tests.conformance.suite import (
    ExpectedOutput,
    _as_predicate,
    _item_matches,
    _outputs_match,
)

UTC_PLUS_10 = datetime.timezone(datetime.timedelta(hours=10))


@pytest.mark.parametrize(
    "type_,text,actual,expected",
    [
        ("boolean", "true", True, True),
        ("boolean", "true", 1, False),
        ("integer", "1", 1, True),
        ("integer", "1", True, False),
        ("integer", "1", Decimal("1"), False),
        ("decimal", "1.58650000", Decimal("1.5865"), True),
        ("decimal", "0.5", 0.5, True),
        ("decimal", "1", True, False),
        ("string", "Peter", "Peter", True),
        ("code", "home", "Home", False),
        ("date", "@1974-12-25", datetime.date(1974, 12, 25), True),
        ("date", "@1974-12", datetime.date(1974, 12, 1), False),
        ("date", "@1974-12", "1974-12", True),
        (
            "dateTime",
            "@1974-01-01T00:00:00.000+10:00",
            datetime.datetime(1974, 1, 1, tzinfo=UTC_PLUS_10),
            True,
        ),
        (
            "dateTime",
            "@1974-01-01T00:00:00.000+10:00",
            datetime.datetime(1974, 1, 1),
            False,
        ),
        ("dateTime", "@2014-01", datetime.datetime(2014, 1, 1), False),
        ("dateTime", "@2015-02-04T14:34:28Z", "2015-02-04T14:34:28+00:00", True),
        ("time", "@T10:30:59.999", datetime.time(10, 30, 59, 999000), True),
        ("time", "@T10:30", datetime.time(10, 30), False),
        (
            "Quantity",
            "1.58650000 'cm'",
            Quantity(Decimal("1.5865"), "cm"),
            True,
        ),
        ("Quantity", "4 days", Quantity(4, "day"), True),
        ("Quantity", "1 'wk'", Quantity(1, "week"), False),
    ],
)
def test_item_matches(type_, text, actual, expected):
    assert _item_matches(ExpectedOutput(type_, text), actual) is expected


def test_outputs_order():
    expected = (ExpectedOutput("integer", "1"), ExpectedOutput("integer", "2"))
    assert _outputs_match(expected, [1, 2], ordered=True)
    assert not _outputs_match(expected, [2, 1], ordered=True)
    assert _outputs_match(expected, [2, 1], ordered=False)
    assert not _outputs_match(expected, [1, 1], ordered=False)
    assert not _outputs_match(expected, [1], ordered=False)
    assert _outputs_match((), [], ordered=True)


@pytest.mark.parametrize(
    "values,expected",
    [([], False), ([False], False), ([True], True), (["x"], True), ([1, 2], True)],
)
def test_as_predicate(values, expected):
    assert _as_predicate(values) is expected
