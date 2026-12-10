# _*_ coding: utf-8 _*_
"""T052: User Story 4 - _include / _revinclude pairs of Appendix A.

https://hl7.org/fhir/R4/search.html#include
"""

import pytest

from ._helpers import async_search_ids, search_ids

pytestmark = pytest.mark.postgresql


def _included(bundle):
    return sorted(
        f"{e['resource']['resourceType']}/{e['resource']['id']}"
        for e in bundle.get("entry", [])
        if e["search"]["mode"] == "include"
    )


@pytest.mark.parametrize(
    "resource_type, params, matches, included",
    [
        (
            "MedicationRequest",
            (
                ("patient", "pa"),
                ("intent", "order"),
                ("_include", "MedicationRequest:medication"),
            ),
            ["mr1"],
            ["Medication/m1"],
        ),
        (
            "MedicationStatement",
            (("patient", "pa"), ("_include", "MedicationStatement:medication")),
            ["ms1"],
            ["Medication/m1"],
        ),
        (
            "PractitionerRole",
            (("_id", "prr1"), ("_include", "PractitionerRole:practitioner")),
            ["prr1"],
            ["Practitioner/pr1"],
        ),
        (
            "PractitionerRole",
            (("_id", "prr1"), ("_include", "PractitionerRole:endpoint")),
            ["prr1"],
            ["Endpoint/e1"],
        ),
        (
            "Condition",
            (("_id", "c1"), ("_revinclude", "Provenance:target")),
            ["c1"],
            ["Provenance/prov1"],
        ),
        # a match without the referenced resource includes nothing
        (
            "Condition",
            (("_id", "c2"), ("_revinclude", "Provenance:target")),
            ["c2"],
            [],
        ),
        # MedicationRequest with a CodeableConcept medication includes nothing
        (
            "MedicationRequest",
            (("_id", "mr2"), ("_include", "MedicationRequest:medication")),
            ["mr2"],
            [],
        ),
    ],
)
def test_include_pairs(pg_engine, resource_type, params, matches, included):
    ids, bundle = search_ids(pg_engine, resource_type, params)
    assert ids == matches
    assert _included(bundle) == included
    # included resources are not counted as matches
    assert bundle["total"] == len(matches)


@pytest.mark.asyncio
async def test_async_revinclude(async_pg_engine):
    ids, bundle = await async_search_ids(
        async_pg_engine,
        "Condition",
        (("_id", "c1"), ("_revinclude", "Provenance:target")),
    )
    assert ids == ["c1"]
    assert _included(bundle) == ["Provenance/prov1"]
