# _*_ coding: utf-8 _*_
"""T031: User Story 1 - Patient lookup (spec Appendix A, IPA Patient searches).

Fixture patients (tests/_static/FHIR/ipa/ipa_fixtures.json):
pa Hansen/Anne Marie, female, 1980-05-01, identifiers a|1, b|2
pb Sørensen/Jens, male, 1975-12-24, identifiers b|1, a|2
pc Straße/Lena (text "Lena Straße"), female, 1990
pd Hanssen/Bo + Berg/Anne, female, 1980-05-15
"""

import pytest

from ._helpers import async_search_ids, search_ids

pytestmark = pytest.mark.postgresql

GENDER = "http://hl7.org/fhir/administrative-gender"

CASES = [
    # scenario 1: system|value on the same identifier (pb has a|2 and b|1)
    ((("identifier", "http://a|1"),), ["pa"]),
    ((("identifier", "http://b|1"),), ["pb"]),
    # scenario 2: case/accent-insensitive "starts with"; :exact is exact
    ((("family", "han"),), ["pa", "pd"]),
    ((("family", "HANS"),), ["pa", "pd"]),
    ((("family", "sorensen"),), ["pb"]),
    ((("family", "Sø"),), ["pb"]),
    ((("family", "STRASSE"),), ["pc"]),
    ((("family:exact", "Hansen"),), ["pa"]),
    ((("family:exact", "hansen"),), []),
    ((("family:contains", "nsse"),), ["pd"]),
    ((("given", "anne"),), ["pa", "pd"]),
    ((("name", "lena str"),), ["pc"]),
    ((("name", "berg"),), ["pd"]),
    # scenario 3: date precision and prefixes (https://hl7.org/fhir/R4/search.html#date)
    ((("birthdate", "1980-05-01"),), ["pa"]),
    ((("birthdate", "1980-05"),), ["pa", "pd"]),
    ((("birthdate", "ge1980"),), ["pa", "pc", "pd"]),
    ((("birthdate", "lt1980-06"),), ["pa", "pb", "pd"]),
    ((("birthdate", "gt1980-05-01"),), ["pc", "pd"]),
    ((("birthdate", "1990-06-01"),), []),  # pc's birthDate "1990" is not inside one day
    ((("birthdate", "1990"),), ["pc"]),
    ((("birthdate", "sa1980-05-01"),), ["pc", "pd"]),
    ((("birthdate", "eb1980-05-15"),), ["pa", "pb"]),
    # scenario 4: gender as code and as system|code
    ((("gender", "female"),), ["pa", "pc", "pd"]),
    ((("gender", f"{GENDER}|female"),), ["pa", "pc", "pd"]),
    ((("gender", "male,other"),), ["pb"]),
    # scenario 5: IPA combinations
    ((("family", "han"), ("gender", "female")), ["pa", "pd"]),
    ((("birthdate", "1980-05-01"), ("family", "hansen")), ["pa"]),
    ((("birthdate", "1980-05"), ("name", "anne")), ["pa", "pd"]),
    ((("gender", "female"), ("name", "lena")), ["pc"]),
    # common parameters and AND of repeated parameters (FR-008, FR-009)
    ((("_id", "pb"),), ["pb"]),
    ((("_id", "pa,pc"),), ["pa", "pc"]),
    ((("_lastUpdated", "ge2025-01-02"),), ["pb", "pc", "pd"]),
    ((("_lastUpdated", "lt2025-01-02"),), ["pa"]),
    ((("given", "anne"), ("given", "marie")), ["pa"]),
    ((("active", "true"),), ["pa", "pb"]),
]


@pytest.mark.parametrize("params, expected", CASES)
def test_patient_search(pg_engine, params, expected):
    ids, bundle = search_ids(pg_engine, "Patient", params)
    assert ids == expected
    assert bundle["total"] == len(expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("params, expected", CASES[::4])
async def test_patient_search_async(async_pg_engine, params, expected):
    ids, bundle = await async_search_ids(async_pg_engine, "Patient", params)
    assert ids == expected


def test_returned_resources_carry_column_values(pg_engine):
    """fhirbase stores id/resourceType/meta in columns (FR-008)."""
    _, bundle = search_ids(pg_engine, "Patient", (("_id", "pa"),))
    resource = bundle["entry"][0]["resource"]
    assert resource["resourceType"] == "Patient"
    assert resource["id"] == "pa"
    assert resource["meta"]["versionId"] == "1000"
    assert resource["meta"]["lastUpdated"].startswith("2025-01-01T00:00:00")
    assert resource["name"][0]["family"] == "Hansen"
