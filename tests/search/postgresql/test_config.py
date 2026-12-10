# _*_ coding: utf-8 _*_
"""T006: PostgresSearchConfig / TableRef (data-model.md §1, §8)."""

import pytest

from fhirpath.search.engine.postgresql.config import (
    PathInfo,
    PostgresSearchConfig,
    TableRef,
)
from fhirpath.search.exceptions import ConfigurationError, ValidationError


def test_fhirbase_defaults():
    ref = TableRef.fhirbase("Patient")
    assert (ref.schema, ref.table) == ("public", "patient")
    assert ref.id_column == "id"
    assert ref.document_column == "resource"
    assert ref.resource_type_column == "resource_type"
    assert ref.last_updated_column == "ts"
    assert ref.version_column == "txid"
    assert ref.deleted_predicate == "r.status <> 'deleted'"
    assert ref.derived_table("date") == "patient__date"
    assert ref.derived_table("string") == "patient__string"


def test_optional_columns_may_be_none():
    ref = TableRef(
        schema="fhir",
        table="obs",
        resource_type_column=None,
        last_updated_column=None,
        version_column=None,
        deleted_predicate=None,
    )
    assert ref.last_updated_column is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"schema": "public; drop table x", "table": "patient"},
        {"schema": "public", "table": 'pa"tient'},
        {"schema": "public", "table": "patient", "id_column": "id--"},
        {"schema": "public", "table": "x" * 64},
    ],
)
def test_table_ref_rejects_unsafe_identifiers(kwargs):
    with pytest.raises(ConfigurationError):
        TableRef(**kwargs)


def test_config_defaults_and_table_lookup():
    custom = TableRef(schema="fhir", table="observations")
    config = PostgresSearchConfig(table_map={"Observation": custom})
    assert config.default_zone == "UTC"
    assert config.max_result_window == 10_000
    assert config.statement_timeout == "30s"
    assert config.exclude_deleted is True
    assert config.table("Observation") is custom
    assert config.table("Patient") == TableRef.fhirbase("Patient")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"default_zone": "Mars/Olympus"},
        {"max_result_window": 0},
        {"max_result_window": -5},
        {"statement_timeout": "30 seconds; reset all"},
        {"schema": "bad schema"},
    ],
)
def test_config_validation(kwargs):
    with pytest.raises(ConfigurationError) as exc:
        PostgresSearchConfig(**kwargs)
    # ConfigurationError belongs to the project's search error hierarchy (FR-019)
    assert isinstance(exc.value, ValidationError)


def test_path_info_repeating_depth():
    info = PathInfo("Patient.name.given", "string", (("name", True), ("given", True)))
    assert info.repeating_depth == 2
    assert (
        PathInfo("Patient.birthDate", "date", (("birthDate", False),)).repeating_depth
        == 0
    )
