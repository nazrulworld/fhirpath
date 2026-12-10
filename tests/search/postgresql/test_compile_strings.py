# _*_ coding: utf-8 _*_
"""T030: string search compilation (rules 7-10).

https://hl7.org/fhir/R4/search.html#string - default: case- and accent-insensitive
"starts with"; ``:exact``: exact match; ``:contains``: substring.
"""

from fhirpath.search.fql import T_, contains_, eb_, sa_
from fhirpath.search.query import Q_

from ._helpers import compile_search, make_unit_engine, sql_text

STRING_TABLE = 'EXISTS (SELECT 1 FROM "public"."patient__string" s'


def test_default_is_folded_prefix():
    compiled = compile_search("Patient", (("family", "Sør"),))
    text = sql_text(compiled)
    assert STRING_TABLE in text
    assert 's.skey ^@ (%s || "public"."fhirpath_fold"(%s))' in text
    assert compiled.params[:2] == ["Patient.name.family\x1f", "Sør"]


def test_name_searches_every_human_name_part():
    text = sql_text(compile_search("Patient", (("name", "anne"),)))
    assert text.count(STRING_TABLE) == 5  # text, family, given, prefix, suffix


def test_exact_uses_containment():
    compiled = compile_search("Patient", (("family:exact", "Hansen"),))
    text = sql_text(compiled)
    assert STRING_TABLE not in text
    assert '(r."resource" @> %s)' in text
    assert compiled.params[0].obj == {"name": [{"family": "Hansen"}]}


def test_contains_is_an_escaped_trigram_like():
    compiled = compile_search("Patient", (("family:contains", "50%_off\\"),))
    text = sql_text(compiled)
    assert (
        's.skey LIKE (%s || "public"."fhirpath_like_escape"('
        "\"public\".\"fhirpath_fold\"(%s)) || '%%') ESCAPE '\\'"
    ) in text
    assert compiled.params[:2] == ["Patient.name.family\x1f%", "50%_off\\"]


def test_fql_starts_and_ends_with():
    engine = make_unit_engine()
    prefix = Q_("Patient", engine).where(sa_(T_("Patient.name.family"), "Han"))
    suffix = Q_("Patient", engine).where(eb_(T_("Patient.name.family"), "sen"))
    contains = Q_("Patient", engine).where(contains_(T_("Patient.name.family"), "ans"))
    for builder, fragment in (
        (prefix, "s.skey ^@"),
        (suffix, 's.skey LIKE (%s || "public"."fhirpath_like_escape"('),
        (contains, "|| '%%') ESCAPE"),
    ):
        compiled = engine._compile(builder(unrestricted=True)._query, True)
        assert fragment in sql_text(compiled)


def test_token_parameter_on_string_element_is_exact():
    """``identifier`` is a token parameter on the string ``Identifier.value``."""
    compiled = compile_search("Patient", (("identifier", "12345"),))
    assert STRING_TABLE not in sql_text(compiled)
    assert compiled.params[0].obj == {"identifier": [{"value": "12345"}]}
