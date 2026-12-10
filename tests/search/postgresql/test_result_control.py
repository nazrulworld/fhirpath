# _*_ coding: utf-8 _*_
"""T046: User Story 3 - sort, paging, totals, _summary, _elements (FR-011*)."""

import datetime

import pytest

from fhirpath.search.exceptions import ValidationError

from ..._utils import pg_insert_resource
from ._helpers import async_search_ids

pytestmark = pytest.mark.postgresql

PATIENT = "pz"
COUNT = 25


def _observation(index):
    # days 1..25 of 2022-03, with two ties (days 10 and 20 appear twice)
    day = {11: 10, 21: 20}.get(index, index)
    return {
        "resourceType": "Observation",
        "id": f"z{index:02d}",
        "status": "final" if index % 2 else "amended",
        "subject": {"reference": f"Patient/{PATIENT}"},
        "code": {"coding": [{"system": "http://loinc.org", "code": "8867-4"}]},
        "effectiveDateTime": f"2022-03-{day:02d}",
    }


@pytest.fixture(scope="module")
def observations(pg_connection):
    rows = [_observation(i) for i in range(1, COUNT + 1)]
    with pg_connection.get_cursor(commit=True) as cursor:
        for i, resource in enumerate(rows, start=1):
            ts = datetime.datetime(2025, 6, 1, tzinfo=datetime.timezone.utc) + (
                datetime.timedelta(minutes=(i * 7) % COUNT)
            )
            pg_insert_resource(cursor, resource, ts, 5000 + i)
    yield rows
    with pg_connection.get_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM observation WHERE id LIKE 'z%%'")


def _expected_by_date(rows, descending):
    key = lambda r: (r["effectiveDateTime"], r["id"])  # noqa: E731
    return [r["id"] for r in sorted(rows, key=key, reverse=descending)]


def _page_ids(engine, params):
    from fhirpath.search.search import SearchContext, fhir_search

    bundle = fhir_search(
        SearchContext(engine, "Observation"), params=params, response_as_dict=True
    )
    return [e["resource"]["id"] for e in bundle.get("entry", [])], bundle


def test_pages_cover_all_matches_once(pg_engine, observations):
    seen = []
    for page in (1, 2, 3):
        ids, bundle = _page_ids(
            pg_engine,
            (
                ("patient", PATIENT),
                ("_count", "10"),
                ("page", str(page)),
                ("_sort", "date"),
            ),
        )
        assert bundle["total"] == COUNT
        seen.extend(ids)
    assert [len(seen[i : i + 10]) for i in (0, 10, 20)] == [10, 10, 5]
    assert sorted(seen) == sorted(r["id"] for r in observations)
    assert seen == _expected_by_date(observations, descending=False)


def test_sort_descending_with_deterministic_ties(pg_engine, observations):
    ids, _ = _page_ids(
        pg_engine, (("patient", PATIENT), ("_sort", "-date"), ("_count", "100"))
    )
    assert ids == _expected_by_date(observations, descending=True)


def test_sort_by_last_updated(pg_engine, observations):
    ids, bundle = _page_ids(
        pg_engine, (("patient", PATIENT), ("_sort", "_lastUpdated"), ("_count", "100"))
    )
    stamps = [e["resource"]["meta"]["lastUpdated"] for e in bundle["entry"]]
    assert stamps == sorted(stamps)
    assert len(ids) == COUNT


def test_total_modes(pg_engine, observations):
    _, exact = _page_ids(pg_engine, (("patient", PATIENT), ("_count", "10")))
    assert exact["total"] == COUNT
    _, accurate = _page_ids(
        pg_engine, (("patient", PATIENT), ("_count", "10"), ("_total", "accurate"))
    )
    assert accurate["total"] == COUNT
    ids, none = _page_ids(
        pg_engine, (("patient", PATIENT), ("_count", "10"), ("_total", "none"))
    )
    assert "total" not in none and len(ids) == 10
    assert none["link"][0]["relation"] == "self"
    _, estimate = _page_ids(
        pg_engine, (("patient", PATIENT), ("_count", "10"), ("_total", "estimate"))
    )
    assert isinstance(estimate["total"], int) and estimate["total"] >= 0


def test_summary_count(pg_engine, observations):
    ids, bundle = _page_ids(pg_engine, (("patient", PATIENT), ("_summary", "count")))
    assert ids == [] and bundle["total"] == COUNT


def test_elements(pg_engine, observations):
    _, bundle = _page_ids(
        pg_engine, (("patient", PATIENT), ("_elements", "status"), ("_count", "3"))
    )
    for entry in bundle["entry"]:
        assert set(entry["resource"]) == {"resourceType", "id", "status"}


def test_result_window(pg_engine, observations):
    with pytest.raises(ValidationError, match="max_result_window=10000"):
        _page_ids(pg_engine, (("patient", PATIENT), ("_count", "100"), ("page", "101")))


@pytest.mark.asyncio
async def test_async_paging_and_total(async_pg_engine, observations):
    ids, bundle = await async_search_ids(
        async_pg_engine,
        "Observation",
        (("patient", PATIENT), ("_count", "10"), ("page", "3"), ("_sort", "date")),
    )
    assert bundle["total"] == COUNT
    assert ids == sorted(_expected_by_date(observations, descending=False)[20:])
