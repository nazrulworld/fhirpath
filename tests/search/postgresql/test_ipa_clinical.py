# _*_ coding: utf-8 _*_
"""T037: User Story 2 - patient-compartment clinical searches (spec Appendix A).

Fixture (tests/_static/FHIR/ipa/ipa_fixtures.json), patient pa unless noted:
o1 vital-signs (system), 8867-4, final, effectivePeriod 2024-01-01..2024-01-31
o2 laboratory, 2339-0, preliminary, effectiveDateTime 2023-06-01T10:00+02:00
o3 (pb) vital-signs, 8867-4, final, 2024-02-01
o4 vital-signs WITHOUT system, 8310-5, final, 2024-03-01T08:30Z
c1 active/confirmed problem-list-item 38341003 onset 2020-01-01
c2 no clinicalStatus, provisional, encounter-diagnosis, onsetPeriod 2019-01..2019-06-30
c3 (pb) resolved/confirmed problem-list-item 38341003 onset 2015-03-10
"""

import pytest

from ._helpers import async_search_ids, search_ids

pytestmark = pytest.mark.postgresql

OBS_CAT = "http://terminology.hl7.org/CodeSystem/observation-category"

CASES = [
    # Observation (SHALL: patient+category, patient+code, patient+category+date)
    ("Observation", (("patient", "pa"),), ["o1", "o2", "o4"]),
    ("Observation", (("patient", "Patient/pa"),), ["o1", "o2", "o4"]),
    ("Observation", (("subject", "Patient/pa"),), ["o1", "o2", "o4"]),
    (
        "Observation",
        (("patient", "http://example.org/fhir/Patient/pa"),),
        ["o1", "o2", "o4"],
    ),
    ("Observation", (("patient", "pa"), ("category", "vital-signs")), ["o1", "o4"]),
    ("Observation", (("patient", "pa"), ("category", f"{OBS_CAT}|laboratory")), ["o2"]),
    ("Observation", (("category", f"{OBS_CAT}|vital-signs"),), ["o1", "o3"]),
    ("Observation", (("category", "|vital-signs"),), ["o4"]),  # no system (R17)
    ("Observation", (("patient", "pa"), ("code", "http://loinc.org|8867-4")), ["o1"]),
    (
        "Observation",
        (("patient", "pa"), ("category", "vital-signs"), ("date", "ge2024-01-15")),
        ["o1", "o4"],
    ),
    ("Observation", (("date", "ge2024-01-15"),), ["o1", "o3", "o4"]),
    ("Observation", (("date", "le2023"),), ["o2"]),
    ("Observation", (("date", "2024-01"),), ["o1"]),
    # 10:00:00+02:00 is 08:00:00Z: same instant and precision -> match
    ("Observation", (("date", "2023-06-01T08:00:00Z"),), ["o2"]),
    ("Observation", (("date", "2023-06-01T08:00:01Z"),), []),
    (
        "Observation",
        (("patient", "pa"), ("code", "8310-5"), ("date", "2024-03")),
        ["o4"],
    ),
    (
        "Observation",
        (("patient", "pa"), ("category", "vital-signs"), ("status", "final")),
        ["o1", "o4"],
    ),
    ("Observation", (("patient", "pb"),), ["o3"]),
    # Condition
    ("Condition", (("patient", "pa"),), ["c1", "c2"]),
    ("Condition", (("patient", "pa"), ("clinical-status", "active")), ["c1"]),
    ("Condition", (("clinical-status", "active,recurrence"),), ["c1"]),
    ("Condition", (("clinical-status:not", "resolved"),), ["c1", "c2"]),
    ("Condition", (("clinical-status:missing", "true"),), ["c2"]),
    ("Condition", (("clinical-status:missing", "false"),), ["c1", "c3"]),
    ("Condition", (("patient", "pa"), ("category", "problem-list-item")), ["c1"]),
    (
        "Condition",
        (
            ("patient", "pa"),
            ("category", "problem-list-item"),
            ("clinical-status", "active"),
        ),
        ["c1"],
    ),
    (
        "Condition",
        (("patient", "pa"), ("code", "http://snomed.info/sct|38341003")),
        ["c1"],
    ),
    ("Condition", (("patient", "pa"), ("onset-date", "ge2019-06")), ["c1", "c2"]),
    ("Condition", (("patient", "pa"), ("onset-date", "lt2019-01-02")), ["c2"]),
    ("Condition", (("patient", "pa"), ("verification-status", "confirmed")), ["c1"]),
    # AllergyIntolerance
    ("AllergyIntolerance", (("patient", "pa"),), ["a1"]),
    ("AllergyIntolerance", (("patient", "pa"), ("clinical-status", "active")), ["a1"]),
    ("AllergyIntolerance", (("patient", "pb"), ("clinical-status", "active")), []),
    # DocumentReference (SHALL: patient+category, patient+category+date, patient+type)
    ("DocumentReference", (("_id", "d1"),), ["d1"]),
    ("DocumentReference", (("patient", "pa"), ("category", "clinical-note")), ["d1"]),
    (
        "DocumentReference",
        (("patient", "pa"), ("category", "clinical-note"), ("date", "ge2024-01-01")),
        ["d1"],
    ),
    (
        "DocumentReference",
        (("patient", "pa"), ("type", "http://loinc.org|34133-9")),
        ["d1"],
    ),
    (
        "DocumentReference",
        (("patient", "pa"), ("contenttype", "application/pdf")),
        ["d1"],
    ),
    ("DocumentReference", (("patient", "pb"), ("contenttype", "application/pdf")), []),
    ("DocumentReference", (("patient", "pa"), ("status", "current")), ["d1"]),
    (
        "DocumentReference",
        (("patient", "pa"), ("type", "34133-9"), ("date", "2024-01-10")),
        ["d1"],
    ),
    (
        "DocumentReference",
        (("patient", "pa"), ("type", "34133-9"), ("period", "ge2024-01-03")),
        ["d1"],
    ),
    # the period 2024-01-01..05 is not inside the single day 2024-01-03
    ("DocumentReference", (("patient", "pa"), ("period", "2024-01-03")), []),
    # Immunization
    ("Immunization", (("patient", "pa"),), ["i1"]),
    ("Immunization", (("patient", "pa"), ("date", "2021-04")), ["i1"]),
    ("Immunization", (("patient", "pa"), ("status", "completed")), ["i1"]),
    ("Immunization", (("patient", "pb"), ("status", "completed")), []),
    # MedicationRequest
    ("MedicationRequest", (("patient", "pa"), ("intent", "order")), ["mr1"]),
    (
        "MedicationRequest",
        (("patient", "pa"), ("intent", "order"), ("authoredon", "ge2024")),
        ["mr1"],
    ),
    (
        "MedicationRequest",
        (("patient", "pa"), ("intent", "plan"), ("status", "stopped")),
        ["mr2"],
    ),
    ("MedicationRequest", (("patient", "pa"), ("category", "outpatient")), ["mr1"]),
    ("MedicationRequest", (("patient", "pa"), ("code", "1049221")), ["mr2"]),
    # MedicationStatement
    ("MedicationStatement", (("patient", "pa"),), ["ms1"]),
    ("MedicationStatement", (("patient", "pa"), ("status", "active")), ["ms1"]),
    ("MedicationStatement", (("patient", "pb"), ("status", "active")), []),
    # _id-only rows of Appendix A (Medication, Practitioner, PractitionerRole,
    # OperationDefinition)
    ("Medication", (("_id", "m1"),), ["m1"]),
    ("Practitioner", (("_id", "pr1"),), ["pr1"]),
    ("PractitionerRole", (("_id", "prr1"),), ["prr1"]),
    ("OperationDefinition", (("_id", "od1"),), ["od1"]),
    # repeated parameters are ANDed (FR-009)
    ("Observation", (("category", "vital-signs"), ("category", "laboratory")), []),
]


@pytest.mark.parametrize(
    "resource_type, params, expected",
    CASES,
    ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)],
)
def test_clinical_search(pg_engine, resource_type, params, expected):
    ids, bundle = search_ids(pg_engine, resource_type, params)
    assert ids == expected
    assert bundle["total"] == len(expected)


@pytest.mark.asyncio
@pytest.mark.parametrize("resource_type, params, expected", CASES[::5])
async def test_clinical_search_async(async_pg_engine, resource_type, params, expected):
    ids, _ = await async_search_ids(async_pg_engine, resource_type, params)
    assert ids == expected
