"""Back ``memberOf()``, ``subsumes()`` and ``subsumedBy()`` with your own terminology.

fhirpath has no terminology server built in. Implement ``fhirpath.core.Terminology``
and pass it as ``terminology=``. Here a tiny in-memory service knows one value set and
one piece of the SNOMED CT hierarchy; a real one would call a FHIR terminology server
(``ValueSet/$validate-code``, ``CodeSystem/$subsumes``).

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib
from typing import Any, Dict, List, Optional, Tuple

from fhir.resources.R4B.coding import Coding

from fhirpath.core import EvaluationError, Terminology, compile, evaluate

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
VITAL_SIGNS = "http://example.org/fhir/ValueSet/vital-signs"


# [start:service]
class LocalTerminology(Terminology):
    """An in-memory terminology service."""

    value_sets = {
        VITAL_SIGNS: {(LOINC, "8867-4"), (LOINC, "29463-7"), (LOINC, "8310-5")},
    }
    # (system, parent code) -> child codes, transitively closed
    descendants = {
        (SNOMED, "73211009"): {"44054006", "46635009"},  # diabetes mellitus: T2, T1
    }

    def member_of(self, value: Any, valueset: str) -> Optional[bool]:
        members = self.value_sets.get(valueset)
        if members is None:
            return None  # unknown value set: memberOf() returns empty
        return any(coding in members for coding in codings(value))

    def subsumes(self, system: str, code_a: str, code_b: str) -> Optional[bool]:
        """Does code_a subsume code_b (is b equal to a or one of its descendants)?"""
        return code_a == code_b or code_b in self.descendants.get((system, code_a), ())


def codings(value: Any) -> List[Tuple[Optional[str], Optional[str]]]:
    """``(system, code)`` pairs of what memberOf() received.

    A ``code`` arrives as a ``str``; a Coding or CodeableConcept arrives as the
    engine's node, which knows its FHIR type and gives access to its children.
    """
    if isinstance(value, str):
        return [(None, value)]
    if value.type_name == "Coding":
        return [(value.get("system"), value.get("code"))]
    if value.type_name == "CodeableConcept":
        return [pair for coding in value.child("coding") for pair in codings(coding)]
    return []


# [end:service]


def condition_with(system: str, code: str) -> Dict[str, Any]:
    return {
        "resourceType": "Condition",
        "code": {"coding": [{"system": system, "code": code}]},
    }


def main() -> None:
    bundle = json.loads(DATA.read_text(encoding="utf-8"), parse_float=decimal.Decimal)
    terminology = LocalTerminology()

    # [start:usage]
    print("Vital-sign observations (memberOf)")
    is_vital_sign = compile(f"code.memberOf('{VITAL_SIGNS}')")
    for observation in evaluate(bundle, "entry.resource.ofType(Observation)"):
        if is_vital_sign.test(observation, terminology=terminology):
            print(f"  {observation['id']} {observation['code']['text']}")

    print("Conditions that are a kind of diabetes (subsumedBy)")
    diabetes = Coding(system=SNOMED, code="73211009")  # a typed Coding variable
    is_diabetes = compile("code.subsumedBy(%diabetes)")
    for condition in evaluate(bundle, "entry.resource.ofType(Condition)"):
        if is_diabetes.test(condition, {"diabetes": diabetes}, terminology=terminology):
            print(f"  {condition['id']} {condition['code']['text']}")
    # [end:usage]

    print(
        "Diabetes subsumes type 2 diabetes:",
        evaluate(
            condition_with(SNOMED, "73211009"),
            "code.subsumes(%other.code)",
            {"other": condition_with(SNOMED, "44054006")},
            terminology=terminology,
        ),
    )
    print(
        "Unknown value set:",
        evaluate(
            bundle["entry"][7]["resource"],
            "code.memberOf('http://example.org/fhir/ValueSet/unknown')",
            terminology=terminology,
        ),
    )
    try:
        evaluate(bundle["entry"][7]["resource"], f"code.memberOf('{VITAL_SIGNS}')")
    except EvaluationError as error:
        print("Without a terminology service:", error.msg)


if __name__ == "__main__":
    main()
