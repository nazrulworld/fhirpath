# _*_ coding: utf-8 _*_
"""T008: containment documents and jsonpath literals (compile rules 1, 2, 2a).

Token search: https://hl7.org/fhir/R4/search.html#token
"""

import json

import pytest

from fhirpath.search.dialects.postgres import (
    _deep_merge,
    _jsonpath_key,
    _jsonpath_literal,
    _NotMergeable,
)

from ._helpers import compile_search, sql_text


def _documents(compiled):
    return [p.obj for p in compiled.params if hasattr(p, "obj")]


def test_token_wraps_repeating_segments():
    compiled = compile_search("Observation", (("category", "vital-signs"),))
    assert _documents(compiled) == [
        {"category": [{"coding": [{"code": "vital-signs"}]}]}
    ]
    assert "@> %s" in sql_text(compiled)


def test_system_and_code_share_one_coding():
    """``system|code`` must match within the same Coding (same element)."""
    compiled = compile_search(
        "Observation",
        (
            (
                "category",
                "http://terminology.hl7.org/CodeSystem/observation-category|laboratory",
            ),
        ),
    )
    assert _documents(compiled) == [
        {
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/"
                            "observation-category",
                            "code": "laboratory",
                        }
                    ]
                }
            ]
        }
    ]


def test_identifier_system_value_same_element():
    compiled = compile_search("Patient", (("identifier", "http://a|1"),))
    assert _documents(compiled) == [
        {"identifier": [{"system": "http://a", "value": "1"}]}
    ]


def test_boolean_and_single_valued_code_types():
    compiled = compile_search("Patient", (("active", "true"), ("gender", "female")))
    assert {"active": True} in _documents(compiled)
    assert {"gender": "female"} in _documents(compiled)


def test_deep_merge_rules():
    a = {"identifier": [{"system": "s"}]}
    b = {"identifier": [{"value": "v"}]}
    assert _deep_merge(a, b) == {"identifier": [{"system": "s", "value": "v"}]}
    with pytest.raises(_NotMergeable):
        _deep_merge({"gender": "male"}, {"gender": "female"})


@pytest.mark.parametrize(
    "value",
    [
        'quote"inside',
        "back\\slash",
        "$.dollar",
        "@at",
        'paren")',
        "&& || !",
        "line\nbreak",
        "Sørensen Straße ✓",
    ],
)
def test_jsonpath_literal_is_json_encoded(value):
    literal = _jsonpath_literal(value)
    # a JSON string literal: decoding it gives the value back unchanged, so the
    # value cannot close the literal or add jsonpath syntax
    assert json.loads(literal) == value
    assert literal.startswith('"') and literal.endswith('"')


def test_jsonpath_literals_of_other_types():
    assert _jsonpath_literal(True) == "true"
    assert _jsonpath_literal(5) == "5"
    assert _jsonpath_literal(2.5) == "2.5"


def test_jsonpath_keys_are_quoted():
    assert _jsonpath_key("family") == '."family"'
    assert _jsonpath_key('we"ird') == '."we\\"ird"'
