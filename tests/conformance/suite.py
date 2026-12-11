# _*_ coding: utf-8 _*_
"""Loader, engine adapter and result comparison for the official FHIRPath
conformance suite (``tests-fhir-r5.xml`` from FHIR/fhir-test-cases).

Kept free of pytest so it can be reused by scripts. Scoring rules:

* ``invalid="syntax"`` / ``invalid="execution"``: the engine must raise.
* ``invalid="semantic"``: these are static type-check errors, which the spec
  makes optional (the default run time is weakly typed). When outputs are listed,
  either an error or those (lenient) outputs is accepted. Without outputs an
  error or empty is accepted; when the engine returns a value instead, only a
  static type checker could reject the expression and the case is skipped.
* ``context="..."``: the expression is evaluated on each item the context
  expression selects from the input (``$this``), not on the resource itself.
* Only the engine's designated errors count as an expected error:
  ``EvaluationError`` and ANTLR ``RecognitionException``/``ParseCancellationException``
  (see ``spec_errors()``). Any other exception (``AttributeError``,
  ``NotImplementedError``, ``ValueError`` for an unknown function, ...) is an
  engine crash or missing feature and fails the case.
* ``predicate="true"``: the result is converted to a single Boolean first.
* Output order matters unless the test says ``ordered="false"``.
"""

import datetime
import functools
import json
import pathlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Tuple, Type

DATA_DIR = pathlib.Path(__file__).parent / "data"
TEST_FILE = DATA_DIR / "tests-fhir-r5.xml"
INPUT_DIR = DATA_DIR / "input"
KNOWN_FAILURES_FILE = DATA_DIR / "known_failures.txt"

_NS = "{http://hl7.org/fhirpath/tests}"
_FHIR_ROOT = re.compile(rb'<(\w+)\s[^>]*xmlns="http://hl7.org/fhir"')
_QUANTITY = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*(?:'([^']*)'|([A-Za-z]+))?\s*$")
_CALENDAR_UNITS = {
    "year",
    "month",
    "week",
    "day",
    "hour",
    "minute",
    "second",
    "millisecond",
}


@dataclass(frozen=True)
class ExpectedOutput:
    type: Optional[str]
    text: str


@dataclass(frozen=True)
class ConformanceCase:
    group: str
    name: str
    expression: str
    invalid: Optional[str]
    outputs: Tuple[ExpectedOutput, ...]
    inputfile: Optional[str]
    context: Optional[str]
    mode: Optional[str]
    predicate: bool
    ordered: bool
    description: Optional[str]

    def skip_reason(self) -> Optional[str]:
        """Why this case cannot be run against a FHIR-only engine, if at all."""
        if self.mode == "cda":
            return "CDA documents are out of scope for this FHIR engine"
        if self.mode == "tx":
            return "requires a terminology service (%terminologies)"
        if self.inputfile is not None:
            try:
                load_input(self.inputfile)
            except InputUnavailable as exc:
                return str(exc)
        return None


STATIC_CHECK_REQUIRED = "requires static type checking (optional in the specification)"


@dataclass
class Outcome:
    passed: bool
    detail: str = ""
    actual: List[Any] = field(default_factory=list)
    # set when the case cannot be scored against this engine
    skip: Optional[str] = None


class InputUnavailable(Exception):
    """The test's input resource cannot be loaded by the FHIR model layer."""


def load_cases(path: pathlib.Path = TEST_FILE) -> List[ConformanceCase]:
    root = ET.parse(str(path)).getroot()
    cases = []
    for group in root.iter(_NS + "group"):
        for test in group.iter(_NS + "test"):
            expression = test.find(_NS + "expression")
            if expression is None:
                raise ValueError("test %r has no expression" % test.get("name"))
            cases.append(
                ConformanceCase(
                    group=group.get("name", ""),
                    name=test.get("name", ""),
                    expression=(expression.text or "").strip(),
                    invalid=expression.get("invalid"),
                    outputs=tuple(
                        ExpectedOutput(o.get("type"), o.text or "")
                        for o in test.findall(_NS + "output")
                    ),
                    inputfile=test.get("inputfile"),
                    context=test.get("context"),
                    mode=test.get("mode"),
                    predicate=test.get("predicate") == "true",
                    ordered=test.get("ordered") != "false",
                    description=test.get("description"),
                )
            )
    return cases


_INPUT_CACHE: Dict[str, Any] = {}


def load_input(filename: str) -> Any:
    """Load an input resource: JSON as a plain dict (decimals kept exact), XML
    through the fhir.resources R5 models (the suite targets FHIR R5)."""
    if filename not in _INPUT_CACHE:
        _INPUT_CACHE[filename] = _parse_input(filename)
    result = _INPUT_CACHE[filename]
    if isinstance(result, InputUnavailable):
        raise result
    return result


def _parse_input(filename: str) -> Any:
    raw = (INPUT_DIR / filename).read_bytes()
    if filename.endswith(".json"):
        return json.loads(raw, parse_float=Decimal)
    match = _FHIR_ROOT.search(raw)
    if match is None:
        return InputUnavailable("input %s is not a FHIR resource" % filename)
    try:
        from fhir.resources import get_fhir_model_class

        klass = get_fhir_model_class(match.group(1).decode())
        return klass.model_validate_xml(raw)
    except Exception as exc:  # noqa: B902 - any model error means "unavailable"
        first_line = str(exc).strip().splitlines()[0] if str(exc).strip() else ""
        return InputUnavailable(
            "input %s cannot be loaded as FHIR R5 (%s: %s)"
            % (filename, type(exc).__name__, first_line)
        )


def evaluate(
    resource: Any, expression: str, context: Optional[str] = None
) -> List[Any]:
    """Engine adapter - the single place to change when the public API moves.

    With a ``context`` expression, ``expression`` is evaluated on each node the
    context selects (keeping its place in the resource, for ``%resource``)."""
    from fhirpath.core import FPDate, FPDateTime, FPTime
    from fhirpath.core import compile as fhirpath_compile

    def adapt(value: Any) -> Any:
        if isinstance(value, (FPDate, FPDateTime, FPTime)):
            return value.isoformat()
        return value

    compiled = fhirpath_compile(expression)
    roots = (
        fhirpath_compile(context).evaluate(resource, nodes=True)
        if context
        else [resource]
    )
    return [adapt(item) for root in roots for item in compiled.evaluate(root)]


def spec_errors() -> Tuple[Type[BaseException], ...]:
    """Exceptions with which the engine signals a FHIRPath error."""
    from antlr4.error.Errors import ParseCancellationException, RecognitionException

    from fhirpath.core.evaluation import EvaluationError

    return (EvaluationError, RecognitionException, ParseCancellationException)


def run_case(case: ConformanceCase) -> Outcome:
    resource = load_input(case.inputfile) if case.inputfile else None
    try:
        actual = evaluate(resource, case.expression, case.context)
    except spec_errors() as exc:
        if case.invalid:
            return Outcome(True, "raised %s as expected" % type(exc).__name__)
        return Outcome(False, "unexpected error %s: %s" % (type(exc).__name__, exc))
    except Exception as exc:  # noqa: B902 - anything else is an engine crash
        return Outcome(False, "engine crash %s: %s" % (type(exc).__name__, exc))

    if case.invalid in ("syntax", "execution"):
        return Outcome(
            False, "expected a %s error, got %s" % (case.invalid, _show(actual)), actual
        )
    if case.invalid == "semantic" and not case.outputs and actual:
        return Outcome(False, skip=STATIC_CHECK_REQUIRED, actual=actual)
    if case.predicate:
        actual = [_as_predicate(actual)]
    if _outputs_match(case.outputs, actual, case.ordered):
        return Outcome(True, actual=actual)
    expected = ", ".join(_show_expected(o) for o in case.outputs) or "{ }"
    return Outcome(False, "expected [%s], got %s" % (expected, _show(actual)), actual)


def _as_predicate(values: List[Any]) -> bool:
    if len(values) == 1 and isinstance(values[0], bool):
        return values[0]
    return len(values) > 0


def _outputs_match(
    expected: Tuple[ExpectedOutput, ...], actual: List[Any], ordered: bool
) -> bool:
    if len(expected) != len(actual):
        return False
    if ordered:
        return all(_item_matches(e, a) for e, a in zip(expected, actual))
    remaining = list(actual)
    for exp in expected:
        for index, candidate in enumerate(remaining):
            if _item_matches(exp, candidate):
                del remaining[index]
                break
        else:
            return False
    return True


def _item_matches(expected: ExpectedOutput, actual: Any) -> bool:
    kind, text = expected.type, expected.text.strip()
    try:
        if kind == "boolean":
            return isinstance(actual, bool) and actual == (text == "true")
        if kind == "integer":
            return (
                isinstance(actual, int)
                and not isinstance(actual, bool)
                and actual == int(text)
            )
        if kind == "decimal":
            return _is_number(actual) and Decimal(str(actual)) == Decimal(text)
        if kind in ("string", "code", "id", None):
            return isinstance(actual, str) and actual == expected.text
        if kind == "date":
            return _date_matches(text, actual)
        if kind == "dateTime":
            return _datetime_matches(text, actual)
        if kind == "time":
            return _time_matches(text, actual)
        if kind == "Quantity":
            return _quantity_matches(text, actual)
    except ValueError, InvalidOperation:
        return False
    return False


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def _strip_at(text: str) -> str:
    return text[1:] if text.startswith("@") else text


def _normalize_zone(text: str) -> str:
    return text[:-1] + "+00:00" if text.endswith("Z") else text


def _date_matches(text: str, actual: Any) -> bool:
    text = _strip_at(text)
    if isinstance(actual, str):
        return actual == text
    return (
        isinstance(actual, datetime.date)
        and not isinstance(actual, datetime.datetime)
        and len(text) == 10
        and actual == datetime.date.fromisoformat(text)
    )


def _datetime_matches(text: str, actual: Any) -> bool:
    text = _normalize_zone(_strip_at(text))
    if isinstance(actual, str):
        return _normalize_zone(actual) == text
    if not isinstance(actual, datetime.datetime):
        return False
    # A Python datetime always carries full precision, so it can only match an
    # expected value given to (at least) seconds.
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", text):
        return False
    expected = datetime.datetime.fromisoformat(text)
    return (expected.tzinfo is None) == (actual.tzinfo is None) and expected == actual


def _time_matches(text: str, actual: Any) -> bool:
    text = text[2:] if text.startswith("@T") else text
    if isinstance(actual, str):
        return actual.lstrip("T") == text
    if not isinstance(actual, datetime.time) or len(text) < 8:
        return False
    return actual.replace(tzinfo=None) == datetime.time.fromisoformat(text)


def _quantity_matches(text: str, actual: Any) -> bool:
    match = _QUANTITY.match(text)
    if match is None:
        return False
    value = getattr(actual, "value", None)
    unit = getattr(actual, "unit", None) or getattr(actual, "code", None)
    if not _is_number(value):
        return False
    expected_unit = match.group(2) if match.group(2) is not None else match.group(3)
    return Decimal(str(value)) == Decimal(match.group(1)) and _unit_key(
        unit
    ) == _unit_key(expected_unit)


def _unit_key(unit: Optional[str]) -> Optional[str]:
    if unit and unit.endswith("s") and unit[:-1] in _CALENDAR_UNITS:
        return unit[:-1]
    return unit


def _show(values: List[Any]) -> str:
    return "{ }" if not values else "[%s]" % ", ".join(repr(v) for v in values)


def _show_expected(output: ExpectedOutput) -> str:
    return "%s %s" % (output.type, output.text) if output.type else output.text


@functools.lru_cache(maxsize=1)
def known_failures() -> frozenset:
    if not KNOWN_FAILURES_FILE.exists():
        return frozenset()
    lines = KNOWN_FAILURES_FILE.read_text(encoding="utf-8").splitlines()
    names = (line.split("#", 1)[0].strip() for line in lines)
    return frozenset(name for name in names if name)
