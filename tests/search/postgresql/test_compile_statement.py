# _*_ coding: utf-8 _*_
"""T009: statement shape, column-mapped paths (rule 0) and groups (rules 3-5)."""

import datetime

from psycopg.types.range import Range

from fhirpath.search.engine.postgresql.config import PostgresSearchConfig, TableRef

from ._helpers import compile_search, sql_text

UTC = datetime.timezone.utc


def test_document_is_assembled_like_fhirbase():
    """fhirbase keeps id/resourceType/meta in columns (data-model §1, FR-008)."""
    compiled = compile_search("Patient", ())
    text = sql_text(compiled)
    assert "jsonb_build_object('resourceType', 'Patient', 'id', r.\"id\"" in text
    assert "'lastUpdated', r.\"ts\"" in text
    assert "'versionId', r.\"txid\"::text" in text
    assert '"public"."patient" r' in text
    assert "(r.status <> 'deleted')" in text
    assert text.endswith("ORDER BY rid ASC LIMIT %s OFFSET %s")
    assert compiled.params == [100, 0]
    assert compiled.count_sql.as_string().startswith("SELECT (SELECT count(*)")


def test_document_without_optional_columns():
    config = PostgresSearchConfig(
        table_map={
            "Patient": TableRef(
                schema="fhir",
                table="patients",
                resource_type_column=None,
                last_updated_column=None,
                version_column=None,
                deleted_predicate=None,
            )
        }
    )
    text = sql_text(compile_search("Patient", (), config=config))
    assert "'meta'" not in text
    assert "deleted" not in text
    assert '"fhir"."patients" r' in text


def test_id_uses_the_id_column():
    compiled = compile_search("Patient", (("_id", "pa"),))
    assert 'r."id" = %s' in sql_text(compiled)
    assert compiled.params[:1] == ["pa"]


def test_id_list_is_one_any_lookup():
    """T053: ``_id`` lists (include/revinclude follow-ups) use one index scan."""
    compiled = compile_search("Patient", (("_id", "pa,pb"),))
    text = sql_text(compiled)
    assert 'r."id" = ANY(%s)' in text
    assert compiled.params[0] == ["pa", "pb"]


def test_last_updated_point_in_range_predicates():
    """``_lastUpdated`` (a point) against the search range [lo, hi)
    (https://hl7.org/fhir/R4/search.html#date)."""
    lo = datetime.datetime(2024, 1, 1, tzinfo=UTC)
    hi = datetime.datetime(2024, 1, 2, tzinfo=UTC)
    cases = {
        "2024-01-01": ('(r."ts" >= %s AND r."ts" < %s)', [lo, hi]),
        "ne2024-01-01": ('NOT (r."ts" >= %s AND r."ts" < %s)', [lo, hi]),
        "gt2024-01-01": ('r."ts" >= %s', [hi]),
        "sa2024-01-01": ('r."ts" >= %s', [hi]),
        "lt2024-01-01": ('r."ts" < %s', [lo]),
        "eb2024-01-01": ('r."ts" < %s', [lo]),
        "ge2024-01-01": ('r."ts" >= %s', [lo]),
        "le2024-01-01": ('r."ts" < %s', [hi]),
    }
    for value, (fragment, params) in cases.items():
        compiled = compile_search("Patient", (("_lastUpdated", value),))
        assert fragment in sql_text(compiled), value
        assert compiled.params[: len(params)] == params, value


def test_decoupled_any_is_or_and_not_is_negated():
    compiled = compile_search("Patient", (("gender", "male,female"),))
    text = sql_text(compiled)
    assert "@> %s) OR (" in text
    negated = compile_search("Patient", (("gender:not", "male"),))
    assert "NOT " in sql_text(negated)


def test_values_never_appear_in_sql_text():
    compiled = compile_search(
        "Patient", (("family", "O'Brien\\%_"), ("identifier", "x|y'; DROP TABLE p"))
    )
    text = sql_text(compiled)
    assert "O'Brien" not in text
    assert "DROP TABLE" not in text


def test_date_search_value_is_a_bound_range():
    compiled = compile_search("Patient", (("birthdate", "1980-05"),))
    spans = [p for p in compiled.params if isinstance(p, Range)]
    assert spans == [
        Range(
            datetime.datetime(1980, 5, 1, tzinfo=datetime.timezone.utc).replace(
                tzinfo=spans[0].lower.tzinfo
            ),
            datetime.datetime(1980, 6, 1).replace(tzinfo=spans[0].lower.tzinfo),
            "[)",
        )
    ]


def test_multiple_resource_types_union_all():
    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.query import Q_

    from ._helpers import make_unit_engine

    engine = make_unit_engine()
    query = Q_(["Patient", "Practitioner"], engine).limit(10)(unrestricted=True)._query
    compiled = engine._compile(query, unrestricted=True)
    text = sql_text(compiled)
    assert text.count("UNION ALL") == 1
    assert "'Practitioner' AS rtype" in text
    assert "ORDER BY rtype ASC, rid ASC" in text
    assert FHIR_VERSION.R4  # engine release
