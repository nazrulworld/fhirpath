# _*_ coding: utf-8 _*_
"""unparse(): AST -> FHIRPath text, round-tripping through the parser."""

from decimal import Decimal

import pytest

from fhirpath.core import ast
from fhirpath.core.parser import parse
from fhirpath.core.types import Long, Quantity
from fhirpath.core.unparse import identifier, literal, unparse

#: every operator, at every precedence level, nested both ways
_OPERATORS = [
    "*", "/", "div", "mod", "+", "-", "&", "|", "<", ">", "<=", ">=",
    "=", "~", "!=", "!~", "in", "contains", "and", "or", "xor", "implies",
]  # fmt: skip


def test_conformance_expressions_round_trip():
    """The official suite is local only (git-ignored); skipped where it is missing."""
    suite = pytest.importorskip("tests.conformance.suite")
    expressions = []
    for case in suite.load_cases():
        try:
            parse(case.expression)
        except Exception:  # noqa: B902 - invalid on purpose
            continue
        expressions.append(case.expression)
    assert len(expressions) > 1000
    for expression in expressions:
        tree = parse(expression)
        assert parse(unparse(tree)) == tree, expression


@pytest.mark.parametrize("outer", _OPERATORS)
@pytest.mark.parametrize("inner", _OPERATORS)
def test_operator_precedence_round_trips(outer, inner):
    for expression in (
        "a %s b %s c" % (inner, outer),
        "a %s (b %s c)" % (outer, inner),
        "(a %s b) %s c" % (inner, outer),
        "(a %s b).f()" % inner,
        "-(a %s b)" % inner,
        "(a %s b) is Quantity" % inner,
    ):
        tree = parse(expression)
        assert parse(unparse(tree)) == tree, expression


@pytest.mark.parametrize(
    "expression",
    [
        "2 - -1",
        "(-1).abs()",
        "-(1 + 2)",
        "(1 + 2) * 3",
        "1 - (2 - 3)",
        "a implies (b implies c)",
        "(a | b).count()",
        "(x is Quantity).not()",
        "%`vs-administrative-gender`",
        "Patient.`class`.`div`",
        "name.sort(family desc, given)",
        "name.sort()",
        "@2020-01T",
        "@2020-01-02T10:00:00.123+01:00",
        "@T12:30",
        "4 days + 1 'mg'",
        "'it\\'s\\n'.length()",
        "{ }.empty()",
        "Quantity { value: 1, unit: 'mg' }",
        "$this[$index]",
        "5L + 2.50",
    ],
)
def test_edge_cases_round_trip(expression):
    tree = parse(expression)
    assert parse(unparse(tree)) == tree


def test_literals_and_identifiers():
    assert literal(Decimal("5")) == "5.0"
    assert literal(Long(3)) == "3L"
    assert literal(Quantity(2, "week")) == "2 week"
    assert literal(None) == "{ }"
    assert identifier("and") == "`and`"
    assert identifier("a b") == "`a b`"
    with pytest.raises(TypeError):
        literal(object())


def test_focus_is_rendered_for_reading():
    tree = ast.Focus(ast.Member("name"), parse("given.count()"))
    assert unparse(tree) == "name.evaluate('given.count()')"
