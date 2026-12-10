# _*_ coding: utf-8 _*_
"""T045: sort keys, result window and total statements (FR-011, FR-011a, FR-011b)."""

import pytest

from fhirpath.search.engine.postgresql.config import PostgresSearchConfig
from fhirpath.search.exceptions import ValidationError

from ._helpers import compile_search, sql_text


def test_sort_on_registered_date_uses_derived_rows():
    asc = sql_text(compile_search("Observation", (("_sort", "date"),)))
    assert '(SELECT min(lower(d.span)) FROM "public"."observation__date" d' in asc
    assert 'ORDER BY "s0" ASC NULLS LAST, rid ASC' in asc
    desc = sql_text(compile_search("Observation", (("_sort", "-date"),)))
    assert "max(upper(d.span))" in desc
    assert 'ORDER BY "s0" DESC NULLS LAST, rid DESC' in desc


def test_sort_on_column_and_string_and_document_paths():
    assert 'r."ts" AS "s0"' in sql_text(
        compile_search("Patient", (("_sort", "_lastUpdated"),))
    )
    assert "min(s.skey)" in sql_text(compile_search("Patient", (("_sort", "family"),)))
    compiled = compile_search("Patient", (("_sort", "gender"),))
    assert '(r."resource" #>> %s::text[]) AS "s0"' in sql_text(compiled)
    assert compiled.params[0] == ["gender"]


def test_multiple_sort_keys():
    text = sql_text(compile_search("Patient", (("_sort", "family,-birthdate"),)))
    assert 'ORDER BY "s0" ASC NULLS LAST, "s1" DESC NULLS LAST, rid ASC' in text


@pytest.mark.parametrize("count, page", [(100, 101), (10_000, 2), (5_001, 2)])
def test_result_window(count, page):
    with pytest.raises(ValidationError, match="max_result_window=10000"):
        compile_search("Patient", (("_count", str(count)), ("page", str(page))))


def test_result_window_is_configurable_and_inclusive():
    compile_search("Patient", (("_count", "100"), ("page", "100")))  # 9,900 + 100
    config = PostgresSearchConfig(max_result_window=50)
    with pytest.raises(ValidationError, match="max_result_window=50"):
        compile_search("Patient", (("_count", "30"), ("page", "2")), config=config)


def test_count_and_estimate_statements():
    compiled = compile_search("Patient", (("family", "han"),))
    count = compiled.count_sql.as_string()
    assert count.startswith('SELECT (SELECT count(*) FROM "public"."patient" r WHERE')
    assert "ORDER BY" not in count and "LIMIT" not in count
    base = compiled.base_sql.as_string()
    assert base.startswith('SELECT 1 FROM "public"."patient" r WHERE')
    assert compiled.count_params == compiled.params[: len(compiled.count_params)]
