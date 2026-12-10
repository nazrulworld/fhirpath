# _*_ coding: utf-8 _*_
"""T010: search path registry (data-model.md §4)."""

import pytest

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.engine.postgresql.config import PostgresSearchConfig, TableRef
from fhirpath.search.engine.postgresql.paths import build_search_path_map
from fhirpath.search.exceptions import ValidationError


def test_patient_r4_paths():
    paths = build_search_path_map("Patient", FHIR_VERSION.R4)
    assert paths["Patient.birthDate"].kind == "date"
    assert paths["Patient.birthDate"].segments == (("birthDate", False),)
    assert paths["Patient.deceasedDateTime"].kind == "date"
    # HumanName expands to the parts the Search layer queries
    for part in ("family", "given", "text", "prefix", "suffix"):
        assert paths[f"Patient.name.{part}"].kind == "string"
    assert paths["Patient.name.given"].segments == (("name", True), ("given", True))
    assert paths["Patient.name.given"].repeating_depth == 2
    assert paths["Patient.name.family"].repeating_depth == 1
    assert paths["Patient.address.city"].kind == "string"
    # token / reference parameters are not registered (containment)
    assert "Patient.gender" not in paths
    assert "Patient.identifier.value" not in paths
    assert "Patient.generalPractitioner.reference" not in paths
    # column-mapped with the fhirbase TableRef
    assert "Patient.meta.lastUpdated" not in paths
    assert "Patient.id" not in paths


def test_observation_choice_and_period_leaves():
    paths = build_search_path_map("Observation", FHIR_VERSION.R4)
    assert paths["Observation.effectiveDateTime"].kind == "date"
    assert paths["Observation.effectiveInstant"].kind == "date"
    assert paths["Observation.effectivePeriod.start"].kind == "date"
    assert paths["Observation.effectivePeriod.end"].kind == "date"
    assert paths["Observation.effectiveTiming.event"].segments == (
        ("effectiveTiming", False),
        ("event", True),
    )
    assert paths["Observation.valueString"].kind == "string"


def test_last_updated_registered_without_column():
    config = PostgresSearchConfig(
        table_map={
            "Patient": TableRef(
                schema="public", table="patients", last_updated_column=None
            )
        }
    )
    paths = build_search_path_map("Patient", FHIR_VERSION.R4, config)
    assert paths["Patient.meta.lastUpdated"].kind == "date"
    assert paths["Patient.meta.lastUpdated"].segments == (
        ("meta", False),
        ("lastUpdated", False),
    )


def test_extra_paths():
    config = PostgresSearchConfig(
        extra_paths={"Patient": ("Patient.contact.period", "Patient.contact.name")}
    )
    paths = build_search_path_map("Patient", FHIR_VERSION.R4, config)
    assert paths["Patient.contact.period.start"].kind == "date"
    assert paths["Patient.contact.name.family"].kind == "string"


@pytest.mark.parametrize("extra", ["Patient.nonsense", "Patient.gender"])
def test_extra_paths_validation(extra):
    config = PostgresSearchConfig(extra_paths={"Patient": (extra,)})
    with pytest.raises(ValidationError, match=extra):
        build_search_path_map("Patient", FHIR_VERSION.R4, config)


def test_release_specific_paths():
    """FR-003: the registry follows the configured release. DocumentReference
    ``period`` moved from ``context.period`` (R4) to ``period`` (R5)."""
    r4 = build_search_path_map("DocumentReference", FHIR_VERSION.R4)
    r5 = build_search_path_map("DocumentReference", FHIR_VERSION.R5)
    assert "DocumentReference.context.period.start" in r4
    assert "DocumentReference.context.period.start" not in r5
    assert "DocumentReference.period.start" in r5
    assert "DocumentReference.period.start" not in r4
