# _*_ coding: utf-8 _*_
"""T056: User Story 5 - FQL against PostgreSQL (FR-013) and searches across all
resource types (FR-008)."""

import pytest

from fhirpath.enums import GroupType, SortOrderType
from fhirpath.search.fql import G_, T_, exists_, in_, not_, not_exists_, sort_
from fhirpath.search.query import Q_

pytestmark = pytest.mark.postgresql


def _ids(result):
    return sorted(row[0]["id"] for row in result.body)


def test_coupled_identifier_must_match_one_element(pg_engine):
    """pb holds identifiers b|1 and a|2: system a AND value 1 exist, but not on
    the same identifier (spec User Story 5, scenario 1)."""
    coupled = G_(
        T_("Patient.identifier.system") == "http://a",
        T_("Patient.identifier.value") == "1",
        path="Patient.identifier",
        type_=GroupType.COUPLED,
    )
    result = Q_("Patient", pg_engine).where(coupled)(unrestricted=True).fetchall()
    assert _ids(result) == ["pa"]

    decoupled = G_(
        T_("Patient.identifier.system") == "http://a",
        T_("Patient.identifier.value") == "1",
        path="Patient.identifier",
        type_=GroupType.DECOUPLED,
    ).match_all()
    result = Q_("Patient", pg_engine).where(decoupled)(unrestricted=True).fetchall()
    assert _ids(result) == ["pa", "pb"]


def test_negation_includes_resources_without_the_element(pg_engine):
    """Spec User Story 5, scenario 2."""
    result = (
        Q_("Condition", pg_engine)
        .where(not_(T_("Condition.clinicalStatus.coding.code") == "resolved"))(
            unrestricted=True
        )
        .fetchall()
    )
    assert _ids(result) == ["c1", "c2"]


def test_in_exists_sort_limit(pg_engine):
    builder = (
        Q_("Patient", pg_engine)
        .where(in_("Patient.gender", ["female", "other"]), exists_("Patient.birthDate"))
        .sort(sort_("Patient.birthDate", SortOrderType.DESC))
        .limit(2)
    )
    result = builder(unrestricted=True).fetchall()
    assert [row[0]["id"] for row in result.body] == ["pc", "pd"]
    assert result.header.total == 3

    missing = (
        Q_("Patient", pg_engine)
        .where(not_exists_("Patient.active"))(unrestricted=True)
        .fetchall()
    )
    assert _ids(missing) == ["pd"]


def test_select_paths(pg_engine):
    result = (
        Q_("Patient", pg_engine)
        .select("Patient.name.count()", "Patient.gender")
        .where(T_("Patient.gender") == "female")
        .sort(sort_("Patient.birthDate", SortOrderType.ASC))(unrestricted=True)
        .fetchall()
    )
    assert [list(row) for row in result.body] == [
        [1, "female"],
        [2, "female"],
        [1, "female"],
    ]


def test_stream_without_limit_and_count(pg_engine):
    query_result = Q_("Observation", pg_engine)(unrestricted=True)
    result = query_result.fetchall()
    assert len(result.body) == result.header.total >= 4
    assert query_result.count() == result.header.total


def test_first_and_single(pg_engine):
    single = (
        Q_("Patient", pg_engine).where(T_("Patient.gender") == "male")(
            unrestricted=True
        )
    ).single()
    assert single[0]["id"] == "pb"


@pytest.mark.parametrize(
    "params, expected",
    [
        ((("_id", "pa"),), ["Patient/pa"]),
        ((("_id", "c1,m1"),), ["Condition/c1", "Medication/m1"]),
        ((("_lastUpdated", "lt2025-01-02"),), ["Patient/pa"]),
    ],
)
def test_search_across_all_resource_types(pg_engine, params, expected):
    from fhirpath.search.search import SearchContext, fhir_search

    bundle = fhir_search(
        SearchContext(pg_engine, None), params=params, response_as_dict=True
    )
    found = sorted(
        f"{e['resource']['resourceType']}/{e['resource']['id']}"
        for e in bundle["entry"]
    )
    assert found == expected
    assert bundle["total"] == len(expected)
