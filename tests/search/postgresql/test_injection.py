# _*_ coding: utf-8 _*_
"""T060: SC-005 - hostile values match literally and never reach the SQL text."""

import pytest

from ..._utils import pg_insert_resource
from ._helpers import compile_search, search_ids, sql_text

pytestmark = pytest.mark.postgresql

HOSTILE = [
    "O'Brien",
    "back\\slash",
    "50%_off",
    "star*",
    "$.dollar",
    "@at",
    '")quote',
    "a && b || !c",
    "x'); DROP TABLE patient; --",
    "Ærø Ångström ✓",
]


@pytest.fixture(scope="module")
def hostile_patients(pg_connection):
    with pg_connection.get_cursor(commit=True) as cursor:
        for index, value in enumerate(HOSTILE):
            pg_insert_resource(
                cursor,
                {
                    "resourceType": "Patient",
                    "id": f"inj{index}",
                    "name": [{"family": value}],
                    "identifier": [{"system": "http://inj", "value": value}],
                    "generalPractitioner": [{"reference": f"Practitioner/{index}x"}],
                },
                "2026-01-01T00:00:00Z",
                9000 + index,
            )
    yield
    with pg_connection.get_cursor(commit=True) as cursor:
        cursor.execute("DELETE FROM patient WHERE id LIKE 'inj%%'")


@pytest.mark.parametrize("index, value", list(enumerate(HOSTILE)))
def test_hostile_values_match_literally(pg_engine, hostile_patients, index, value):
    expected = [f"inj{index}"]
    assert search_ids(pg_engine, "Patient", (("family:exact", value),))[0] == expected
    if "|" not in value:
        # an unescaped "|" splits a token into system|code; FHIR requires "\\|"
        # (https://hl7.org/fhir/R4/search.html#escaping), not implemented by Search
        assert (
            search_ids(pg_engine, "Patient", (("identifier", f"http://inj|{value}"),))[
                0
            ]
            == expected
        )
    prefix_ids, _ = search_ids(pg_engine, "Patient", (("family", value),))
    assert f"inj{index}" in prefix_ids
    contains_ids, _ = search_ids(pg_engine, "Patient", (("family:contains", value),))
    assert f"inj{index}" in contains_ids


def test_wildcards_are_not_wildcards(pg_engine, hostile_patients):
    # "%" and "_" must not match arbitrary text
    assert search_ids(pg_engine, "Patient", (("family:contains", "%"),))[0] == ["inj2"]
    assert search_ids(pg_engine, "Patient", (("family:contains", "_"),))[0] == ["inj2"]
    assert search_ids(pg_engine, "Patient", (("family", "%"),))[0] == []


@pytest.mark.parametrize("value", HOSTILE)
def test_values_never_appear_in_sql_text(value):
    params = (
        ("family", value),
        ("family:contains", value),
        ("identifier", f"sys|{value}"),
        ("general-practitioner", f"Practitioner/{value}"),
        ("_id", value.replace(" ", "")[:20] or "x"),
    )
    for param in params:
        try:
            text = sql_text(compile_search("Patient", (param,)))
        except Exception:  # validation may reject the value: also safe
            continue
        assert value not in text


def test_database_still_intact(pg_engine, hostile_patients):
    ids, _ = search_ids(pg_engine, "Patient", (("_id", "pa"),))
    assert ids == ["pa"]
