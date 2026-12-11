# _*_ coding: utf-8 _*_
"""Render :mod:`fhirpath.core.ast` trees as FHIRPath text.

``parse(unparse(tree)) == tree`` for every tree the parser builds. The fluent API
uses it to show a chain as an expression (``FHIRPath.to_fhirpath()``).

Two node kinds have no FHIRPath syntax and are rendered for reading only:
:class:`~fhirpath.core.ast.Focus` (``left.evaluate('expression')``) and variables
whose name is not an identifier (the fluent API's hidden arguments, shown with a
delimited identifier, which does parse).
"""

import re
from decimal import Decimal

from . import ast
from .types import FPDate, FPDateTime, FPTime, Long, Quantity, format_decimal

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
#: words that cannot be used as a plain identifier
_RESERVED = {
    "and",
    "or",
    "xor",
    "implies",
    "div",
    "mod",
    "true",
    "false",
    # date/time precision keywords start quantity units after a number
    "year",
    "years",
    "month",
    "months",
    "week",
    "weeks",
    "day",
    "days",
    "hour",
    "hours",
    "minute",
    "minutes",
    "second",
    "seconds",
    "millisecond",
    "milliseconds",
}

#: binary operator -> precedence level (lower binds tighter), from the specification
_PRECEDENCE = {
    "*": 4,
    "/": 4,
    "div": 4,
    "mod": 4,
    "+": 5,
    "-": 5,
    "&": 5,
    "is": 6,
    "as": 6,
    "|": 7,
    "<": 8,
    ">": 8,
    "<=": 8,
    ">=": 8,
    "=": 9,
    "~": 9,
    "!=": 9,
    "!~": 9,
    "in": 10,
    "contains": 10,
    "and": 11,
    "or": 12,
    "xor": 12,
    "implies": 13,
}
_UNARY = 3
_ATOM = 0

_ESCAPES = {
    "\\": "\\\\",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
    "\f": "\\f",
}


def unparse(node: ast.Node) -> str:
    """FHIRPath text of an expression tree."""
    return _text(node)


def identifier(name: str) -> str:
    """``name`` as an identifier, delimited with backticks when needed."""
    if _IDENTIFIER.match(name) and name not in _RESERVED:
        return name
    return "`%s`" % _escape(name, "`")


def literal(value) -> str:
    """FHIRPath literal text of a System value (``None`` is the empty collection)."""
    if value is None:
        return "{ }"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Long):
        return "%dL" % value
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        text = format_decimal(value)
        return text if "." in text else text + ".0"
    if isinstance(value, str):
        return "'%s'" % _escape(value, "'")
    if isinstance(value, FPDateTime):
        return value.literal()
    if isinstance(value, FPDate):
        return "@" + value.isoformat()
    if isinstance(value, FPTime):
        return "@T" + value.isoformat()
    if isinstance(value, Quantity):
        number = format_decimal(value.value)
        if value.is_calendar:
            return "%s %s" % (number, value.unit)
        return "%s '%s'" % (number, _escape(value.unit, "'"))
    raise TypeError("no FHIRPath literal for %r" % (value,))


def _escape(text: str, quote: str) -> str:
    out = []
    for char in text:
        if char in _ESCAPES:
            out.append(_ESCAPES[char])
        elif char == quote:
            out.append("\\" + quote)
        else:
            out.append(char)
    return "".join(out)


def _level(node: ast.Node) -> int:
    if isinstance(node, ast.Binary):
        return _PRECEDENCE[node.op]
    if isinstance(node, ast.TypeOperation):
        return _PRECEDENCE[node.op]
    if isinstance(node, ast.Unary):
        return _UNARY
    if isinstance(node, ast.Literal) and _is_negative(node.value):
        return _UNARY  # rendered with a leading '-'
    return _ATOM


def _is_negative(value) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, Decimal)):
        return value < 0 or (isinstance(value, Decimal) and value.is_signed())
    if isinstance(value, Quantity):
        return value.value < 0 or value.value.is_signed()
    return False


def _wrapped(node: ast.Node, limit: int) -> str:
    """Text of ``node``, parenthesized unless it binds tighter than ``limit``."""
    text = _text(node)
    return text if _level(node) < limit else "(%s)" % text


def _text(node: ast.Node) -> str:
    if isinstance(node, ast.Literal):
        return literal(node.value)
    if isinstance(node, ast.ExternalConstant):
        return "%" + identifier(node.name)
    if isinstance(node, ast.Member):
        return identifier(node.name)
    if isinstance(node, ast.This):
        return "$this"
    if isinstance(node, ast.Index):
        return "$index"
    if isinstance(node, ast.Total):
        return "$total"
    if isinstance(node, ast.Function):
        return "%s(%s)" % (identifier(node.name), ", ".join(map(_text, node.args)))
    if isinstance(node, ast.SortArgument):
        text = _text(node.expression)
        return text + " desc" if node.descending else text
    if isinstance(node, ast.Invocation):
        return "%s.%s" % (_wrapped(node.left, 1), _text(node.right))
    if isinstance(node, ast.Indexer):
        return "%s[%s]" % (_wrapped(node.left, 1), _text(node.index))
    if isinstance(node, ast.Unary):
        return node.op + _wrapped(node.operand, _UNARY + 1)
    if isinstance(node, ast.Binary):
        level = _PRECEDENCE[node.op]
        # left associative: an equal level on the right needs parentheses
        return "%s %s %s" % (
            _wrapped(node.left, level + 1),
            node.op,
            _wrapped(node.right, level),
        )
    if isinstance(node, ast.TypeOperation):
        level = _PRECEDENCE[node.op]
        return "%s %s %s" % (
            _wrapped(node.left, level + 1),
            node.op,
            _type(node.type_specifier),
        )
    if isinstance(node, ast.InstanceSelector):
        elements = ", ".join(
            "%s: %s" % (identifier(name), _text(value)) for name, value in node.elements
        )
        return "%s { %s }" % (_type(node.type_specifier), elements)
    if isinstance(node, ast.Focus):
        return "%s.evaluate(%s)" % (
            _wrapped(node.left, 1),
            literal(_text(node.expression)),
        )
    raise TypeError("cannot render %s" % type(node).__name__)


def _type(specifier) -> str:
    parts = (specifier.namespace.split(".") if specifier.namespace else []) + [
        specifier.name
    ]
    return ".".join(identifier(part) for part in parts)


__all__ = ["unparse", "identifier", "literal"]
