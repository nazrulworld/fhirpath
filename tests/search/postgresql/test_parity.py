# _*_ coding: utf-8 _*_
"""T057: Elasticsearch / PostgreSQL parity (FR-002, SC-002, SC-003).

Both engines get the same IPA fixture and the same calling code (only the engine
differs, SC-003). Where the Elasticsearch backend departs from the FHIR
specification, the case is listed below as a strict expected failure with the FHIR
section; the PostgreSQL results are checked against the specification by
test_ipa_patient.py / test_ipa_clinical.py. A strict xfail that starts passing
(Elasticsearch fixed) fails the suite, so this list stays accurate.
"""

import pytest

from ._helpers import search_ids
from .test_ipa_clinical import CASES as CLINICAL_CASES
from .test_ipa_patient import CASES as PATIENT_CASES

pytestmark = [pytest.mark.postgresql, pytest.mark.parity]

STRING = "https://hl7.org/fhir/R4/search.html#string"
DATE = "https://hl7.org/fhir/R4/search.html#date"
REFERENCE = "https://hl7.org/fhir/R4/search.html#reference"
TOKEN = "https://hl7.org/fhir/R4/search.html#token"
MODIFIERS = "https://hl7.org/fhir/R4/search.html#modifiers"

ES_STRING = (
    "ES matches strings as exact keywords, not case/accent-insensitive prefix "
    f"({STRING})"
)
ES_PARTIAL_DATE = f"ES cannot search year/month precision dates ({DATE})"
ES_SA_EB = f"ES fails on sa/eb date prefixes ({DATE})"

# (resource type, params) -> reason the ES backend differs from the specification
ES_DEVIATIONS = {
    ("Patient", (("family", "han"),)): ES_STRING,
    ("Patient", (("family", "HANS"),)): ES_STRING,
    ("Patient", (("family", "sorensen"),)): ES_STRING,
    ("Patient", (("family", "Sø"),)): ES_STRING,
    ("Patient", (("family", "STRASSE"),)): ES_STRING,
    ("Patient", (("given", "anne"),)): ES_STRING,
    ("Patient", (("name", "lena str"),)): ES_STRING,
    ("Patient", (("name", "berg"),)): ES_STRING,
    ("Patient", (("family", "han"), ("gender", "female"))): ES_STRING,
    ("Patient", (("birthdate", "1980-05-01"), ("family", "hansen"))): ES_STRING,
    ("Patient", (("gender", "female"), ("name", "lena"))): ES_STRING,
    ("Patient", (("given", "anne"), ("given", "marie"))): ES_STRING,
    ("Patient", (("birthdate", "1980-05"),)): ES_PARTIAL_DATE,
    ("Patient", (("birthdate", "ge1980"),)): ES_PARTIAL_DATE,
    ("Patient", (("birthdate", "lt1980-06"),)): ES_PARTIAL_DATE,
    ("Patient", (("birthdate", "1990"),)): ES_PARTIAL_DATE,
    ("Patient", (("birthdate", "1980-05"), ("name", "anne"))): ES_PARTIAL_DATE,
    ("Patient", (("birthdate", "sa1980-05-01"),)): ES_SA_EB,
    ("Patient", (("birthdate", "eb1980-05-15"),)): ES_SA_EB,
    ("Observation", (("date", "le2023"),)): ES_PARTIAL_DATE,
    ("Observation", (("date", "2024-01"),)): ES_PARTIAL_DATE,
    (
        "Observation",
        (("patient", "pa"), ("code", "8310-5"), ("date", "2024-03")),
    ): ES_PARTIAL_DATE,
    ("Condition", (("patient", "pa"), ("onset-date", "ge2019-06"))): ES_PARTIAL_DATE,
    ("Immunization", (("patient", "pa"), ("date", "2021-04"))): ES_PARTIAL_DATE,
    (
        "MedicationRequest",
        (("patient", "pa"), ("intent", "order"), ("authoredon", "ge2024")),
    ): ES_PARTIAL_DATE,
    (
        "Observation",
        (("patient", "http://example.org/fhir/Patient/pa"),),
    ): f"ES does not match absolute-URL references to relative ones ({REFERENCE})",
    (
        "Observation",
        (("category", "|vital-signs"),),
    ): f"ES ignores the 'no system' condition of |code inside nested codings ({TOKEN})",
    (
        "Condition",
        (("clinical-status:not", "resolved"),),
    ): f"ES :not excludes resources without the element ({MODIFIERS})",
    (
        "Condition",
        (("clinical-status:missing", "true"),),
    ): f"ES 'exists' does not work on a CodeableConcept object field ({MODIFIERS})",
    (
        "Condition",
        (("clinical-status:missing", "false"),),
    ): f"ES 'exists' does not work on a CodeableConcept object field ({MODIFIERS})",
    (
        "DocumentReference",
        (("patient", "pa"), ("contenttype", "application/pdf")),
    ): f"the ES Attachment mapping does not index contentType ({TOKEN})",
    (
        "DocumentReference",
        (("patient", "pa"), ("type", "34133-9"), ("period", "ge2024-01-03")),
    ): f"ES 'exists' on a Period object field breaks open-ended period logic ({DATE})",
}

CASES = [("Patient", params) for params, _ in PATIENT_CASES] + [
    (resource_type, params) for resource_type, params, _ in CLINICAL_CASES
]


def _param(resource_type, params):
    reason = ES_DEVIATIONS.get((resource_type, params))
    marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
    return pytest.param(resource_type, params, marks=marks)


def test_deviation_list_only_names_known_cases():
    assert set(ES_DEVIATIONS) <= set(CASES)


@pytest.mark.parametrize("resource_type, params", [_param(*case) for case in CASES])
def test_same_results(es_parity_engine, pg_engine, resource_type, params):
    # identical calling code; only the engine differs (SC-003)
    pg_ids, _ = search_ids(pg_engine, resource_type, params)
    es_ids, _ = search_ids(es_parity_engine, resource_type, params)
    assert es_ids == pg_ids
