# _*_ coding: utf-8 _*_
"""T036: references, ``|code`` (rule 2a), Period groups (rule 11), choice types and
``:missing`` (rules 12-13)."""

from fhirpath.enums import GroupType
from fhirpath.search.fql import G_, T_
from fhirpath.search.query import Q_
from fhirpath.search.search import Search, SearchContext

from ._helpers import compile_search, make_unit_engine, sql_text


def _docs(compiled):
    return [p.obj for p in compiled.params if hasattr(p, "obj")]


def test_bare_patient_id_is_typed_and_indexed():
    """``patient=pa`` targets Patient only: ``Patient/pa`` by containment
    (https://hl7.org/fhir/R4/search.html#reference)."""
    compiled = compile_search("Observation", (("patient", "pa"),))
    assert "like_regex" not in sql_text(compiled)
    assert _docs(compiled) == [{"subject": {"reference": "Patient/pa"}}]


def test_reference_forms():
    typed = compile_search("Observation", (("patient", "Patient/pa"),))
    assert _docs(typed) == [{"subject": {"reference": "Patient/pa"}}]
    absolute = compile_search(
        "Observation", (("patient", "http://example.org/fhir/Patient/pa"),)
    )
    assert _docs(absolute) == [
        {"subject": {"reference": "http://example.org/fhir/Patient/pa"}},
        {"subject": {"reference": "Patient/pa"}},
    ]
    multi = compile_search("MedicationRequest", (("subject", "pa"),))
    references = sorted(d["subject"]["reference"] for d in _docs(multi))
    assert references == ["Group/pa", "Patient/pa"]


def test_code_without_system_is_a_jsonpath_filter():
    compiled = compile_search("Observation", (("category", "|vital-signs"),))
    assert compiled.params[0] == (
        '$."category"."coding" ? (@."code" == "vital-signs" && !exists(@."system"))'
    )
    assert "@? %s::jsonpath" in sql_text(compiled)


def test_search_emits_no_system_condition():
    """R17: ``|code`` = code with no system, for Coding and Identifier."""
    engine = make_unit_engine()
    for resource_type, param, leaf in (
        (
            "Observation",
            ("category", "|vital-signs"),
            "Observation.category.coding.system",
        ),
        ("Patient", ("identifier", "|1"), "Patient.identifier.system"),
    ):
        search = Search(SearchContext(engine, resource_type), params=(param,))
        search.chained_references = []
        group = list(search.build()._query.get_where())[0]
        assert group.type == GroupType.COUPLED
        exists = [t for t in group.terms if not hasattr(t, "comparison_operator")]
        assert [str(t.path) for t in exists] == [leaf]


def test_choice_type_date_covers_every_variant():
    text = sql_text(compile_search("Observation", (("date", "ge2024-01-15"),)))
    assert text.count('"public"."observation__date"') >= 3
    compiled = compile_search("Observation", (("date", "ge2024-01-15"),))
    assert "Observation.effectiveDateTime" in compiled.params
    assert "Observation.effectiveInstant" in compiled.params
    assert "Observation.effectivePeriod.end" in compiled.params
    # an open-ended Period only counts when the Period exists
    assert '$."effectivePeriod" ? (!exists(@."end"))' in compiled.params


def test_coupled_period_bounds_join_on_occurrence():
    """Rule 11: COUPLED date leaves under a repeating element share ``ord``."""
    group = G_(
        T_("Patient.name.period.start") >= "2000",
        T_("Patient.name.period.end") <= "2010",
        path="Patient.name.period",
        type_=GroupType.COUPLED,
    )
    from fhirpath.search.engine.postgresql.config import PostgresSearchConfig

    config = PostgresSearchConfig(extra_paths={"Patient": ("Patient.name.period",)})
    engine = make_unit_engine(config)
    query = Q_("Patient", engine).where(group)(unrestricted=True)._query
    text = sql_text(engine._compile(query, True))
    assert (
        'JOIN "public"."patient__date" "d1" ON "d1".resource_id = d0.resource_id'
        in text
    )
    assert '"d1".ord[1:1] = d0.ord[1:1]' in text


def test_missing_modifier():
    present = compile_search("Condition", (("clinical-status:missing", "false"),))
    assert present.params[0] == '$."clinicalStatus"'
    assert 'NOT (r."resource" @? %s::jsonpath)' not in sql_text(present)
    absent = compile_search("Condition", (("clinical-status:missing", "true"),))
    assert 'NOT (r."resource" @? %s::jsonpath)' in sql_text(absent)


def test_token_not_includes_resources_without_the_element():
    text = sql_text(compile_search("Condition", (("clinical-status:not", "resolved"),)))
    assert 'NOT (r."resource" @> %s)' in text


def test_unsupported_modifier_never_compiles():
    """FR-010: ``gender:foo=female`` used to compile to plain equality; it must
    fail instead (https://hl7.org/fhir/R4/search.html#modifiers)."""
    import pytest

    from fhirpath.search.exceptions import ValidationError

    for params in (
        (("gender:foo", "female"),),
        (("code:in", "http://example.org/vs"),),
        (("birthdate:exact", "1980"),),
    ):
        with pytest.raises(ValidationError, match="modifier"):
            compile_search(
                "Observation" if "code" in params[0][0] else "Patient", params
            )
