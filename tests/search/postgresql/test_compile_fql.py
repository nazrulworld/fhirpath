# _*_ coding: utf-8 _*_
"""T055: FQL constructs beyond FHIR search (rules 14-16, all resource types)."""

import pytest

from fhirpath.search.engine.postgresql.config import PostgresSearchConfig
from fhirpath.search.exceptions import ValidationError
from fhirpath.search.fql import T_, V_, exists_, in_, not_, not_exists_
from fhirpath.search.fql.types import NonFhirTerm
from fhirpath.search.query import Q_
from fhirpath.search.search import Search, SearchContext

from ._helpers import make_unit_engine, sql_text


def _compile(builder, engine):
    return engine._compile(builder(unrestricted=True)._query, True)


@pytest.mark.parametrize(
    "operator, symbol",
    [("==", "=="), ("!=", "!="), (">", ">"), ("<", "<"), (">=", ">="), ("<=", "<=")],
)
def test_numbers_use_jsonpath(operator, symbol):
    engine = make_unit_engine()

    def term():
        return T_("Observation.valueQuantity.value")

    expressions = {
        "==": lambda: term() == V_(5.2),
        "!=": lambda: term() != V_(5.2),
        ">": lambda: term() > V_(5.2),
        "<": lambda: term() < V_(5.2),
        ">=": lambda: term() >= V_(5.2),
        "<=": lambda: term() <= V_(5.2),
    }
    compiled = _compile(
        Q_("Observation", engine).where(expressions[operator]()), engine
    )
    assert compiled.params[0] == f'$."valueQuantity"."value" ? (@ {symbol} 5.2)'
    assert '(r."resource" @? %s::jsonpath)' in sql_text(compiled)


def test_in_not_in_and_exists():
    engine = make_unit_engine()
    compiled = _compile(
        Q_("Patient", engine).where(
            in_("Patient.gender", ["male", "female"]),
            exists_("Patient.birthDate"),
            not_exists_("Patient.deceasedBoolean"),
        ),
        engine,
    )
    text = sql_text(compiled)
    assert '((r."resource" @> %s) OR (r."resource" @> %s))' in text
    assert '(r."resource" @? %s::jsonpath)' in text
    assert 'NOT (r."resource" @? %s::jsonpath)' in text
    assert (
        '$."birthDate"' in compiled.params and '$."deceasedBoolean"' in compiled.params
    )


def test_negated_term():
    engine = make_unit_engine()
    compiled = _compile(
        Q_("Patient", engine).where(not_(T_("Patient.gender") == "male")), engine
    )
    assert 'NOT (r."resource" @> %s)' in sql_text(compiled)


def test_non_fhir_term():
    """Rule 16 (``QueryBuilder.where`` only takes FHIR terms; non-FHIR terms come
    from integrations that build the where clause themselves)."""
    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.dialects.postgres import _Compiler, _TypeContext

    config = PostgresSearchConfig()
    compiler = _Compiler(
        _TypeContext("Patient", config.table("Patient"), {}, config, FHIR_VERSION.R4)
    )
    term = NonFhirTerm("id", "pa")
    term.finalize(None)
    fragment, params = compiler.term(term)
    assert fragment.as_string() == 'r."id" = %s'
    assert params == ["pa"]


def test_unregistered_string_prefix_is_explicit():
    from fhirpath.search.fql import sa_

    engine = make_unit_engine()
    builder = Q_("Patient", engine).where(sa_(T_("Patient.contact.name.family"), "x"))
    with pytest.raises(NotImplementedError, match="extra_paths"):
        _compile(builder, engine)


def test_all_resource_types():
    engine = make_unit_engine(
        PostgresSearchConfig(resource_types=("Patient", "Observation"))
    )
    search = Search(SearchContext(engine, None), params=(("_id", "pa"),))
    search.chained_references = []
    compiled = engine._compile(search.build()._query, True)
    text = sql_text(compiled)
    assert text.count("UNION ALL") == 1
    assert "'Patient' AS rtype" in text and "'Observation' AS rtype" in text
    assert compiled.params[:2] == ["pa", "pa"]


def test_all_resource_types_needs_configuration():
    engine = make_unit_engine()
    search = Search(SearchContext(engine, None), params=(("_id", "pa"),))
    search.chained_references = []
    with pytest.raises(ValidationError, match="installed types"):
        engine._compile(search.build()._query, True)
