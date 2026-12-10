# _*_ coding: utf-8 _*_
"""T029: date search compilation (rule 6) and search spans.

https://hl7.org/fhir/R4/search.html#date - a date value is a range implied by its
precision; prefixes compare the search range with the resource range.
"""

import datetime
import zoneinfo

import pytest
from psycopg.types.range import Range

from fhirpath.search.dialects.postgres import search_span
from fhirpath.search.engine.postgresql.config import PostgresSearchConfig
from fhirpath.search.exceptions import ValidationError

from ._helpers import compile_search, sql_text

UTC = zoneinfo.ZoneInfo("UTC")
CPH = zoneinfo.ZoneInfo("Europe/Copenhagen")


def dt(*args, tz=UTC):
    return datetime.datetime(*args, tzinfo=tz)


@pytest.mark.parametrize(
    "raw, lo, hi",
    [
        ("2000", dt(2000, 1, 1), dt(2001, 1, 1)),
        ("2000-04", dt(2000, 4, 1), dt(2000, 5, 1)),
        ("2000-12", dt(2000, 12, 1), dt(2001, 1, 1)),
        ("2013-01-14", dt(2013, 1, 14), dt(2013, 1, 15)),
        ("2013-01-14T10:00", dt(2013, 1, 14, 10), dt(2013, 1, 14, 10, 1)),
        ("2013-01-14T10:00:00", dt(2013, 1, 14, 10), dt(2013, 1, 14, 10, 0, 1)),
        ("2013-01-14T10:00:00Z", dt(2013, 1, 14, 10), dt(2013, 1, 14, 10, 0, 1)),
        (
            "2013-01-14T10:00:00.5Z",
            dt(2013, 1, 14, 10, 0, 0, 500000),
            dt(2013, 1, 14, 10, 0, 0, 600000),
        ),
    ],
)
def test_search_span_precision(raw, lo, hi):
    assert search_span(raw, UTC) == (lo, hi)


def test_search_span_offsets_and_zone():
    lo, hi = search_span("2013-01-14T10:00:00+02:00", UTC)
    assert lo == dt(2013, 1, 14, 8) and hi - lo == datetime.timedelta(seconds=1)
    # zone-less values are read in the configured zone
    lo, hi = search_span("2013-01-14", CPH)
    assert lo == datetime.datetime(2013, 1, 14, tzinfo=CPH)
    assert lo.astimezone(UTC) == dt(2013, 1, 13, 23)


@pytest.mark.parametrize("raw", ["2013-13-01", "2013-02-30", "13-01-2013", "soon"])
def test_search_span_rejects_invalid_dates(raw):
    with pytest.raises(ValidationError):
        search_span(raw, UTC)


def _date_fragment(prefix):
    compiled = compile_search("Patient", (("birthdate", f"{prefix}1980-05-01"),))
    return sql_text(compiled), compiled.params


S = Range(dt(1980, 5, 1), dt(1980, 5, 2), "[)")
ABOVE = Range(dt(1980, 5, 2), None, "[)")
BELOW = Range(None, dt(1980, 5, 1), "[)")


@pytest.mark.parametrize(
    "prefix, fragment, params",
    [
        ("", "d.span <@ %s", [S]),
        ("eq", "d.span <@ %s", [S]),
        ("ne", "NOT (d.span <@ %s)", [S]),
        ("gt", "d.span && %s", [ABOVE]),
        ("lt", "d.span && %s", [BELOW]),
        ("ge", "(d.span && %s OR d.span <@ %s)", [ABOVE, S]),
        ("le", "(d.span && %s OR d.span <@ %s)", [BELOW, S]),
        ("sa", "d.span >> %s", [S]),
        ("eb", "d.span << %s", [S]),
    ],
)
def test_date_prefix_predicates(prefix, fragment, params):
    text, compiled_params = _date_fragment(prefix)
    assert 'EXISTS (SELECT 1 FROM "public"."patient__date" d' in text
    assert f"AND d.path = %s AND {fragment})" in text
    assert compiled_params[0] == "Patient.birthDate"
    assert compiled_params[1 : 1 + len(params)] == params


def test_configured_zone_shapes_the_search_range():
    compiled = compile_search(
        "Patient",
        (("birthdate", "1980-05-01"),),
        config=PostgresSearchConfig(default_zone="Europe/Copenhagen"),
    )
    span = compiled.params[1]
    assert span.lower == datetime.datetime(1980, 5, 1, tzinfo=CPH)


def test_unregistered_date_path_is_an_explicit_error():
    from fhirpath.search.fql import T_
    from fhirpath.search.query import Q_

    from ._helpers import make_unit_engine

    engine = make_unit_engine()
    # Patient.contact.period.start is not reachable from an R4 SearchParameter
    builder = Q_("Patient", engine).where(T_("Patient.contact.period.start") >= "2020")
    query = builder(unrestricted=True)._query
    with pytest.raises(NotImplementedError, match="extra_paths"):
        engine._compile(query, unrestricted=True)
