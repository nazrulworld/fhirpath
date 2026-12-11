"""Back ``memberOf()``, ``subsumes()`` and ``subsumedBy()`` with your own terminology,
called from the fluent API.

fhirpath has no terminology server built in. Implement ``fhirpath.core.Terminology``
and pass it to ``FHIRPath(..., terminology=...)``. Here a tiny in-memory service knows
one value set and one piece of the SNOMED CT hierarchy; a real one would call a FHIR
terminology server (``ValueSet/$validate-code``, ``CodeSystem/$subsumes``).

The same program written with expression strings is ``terminology.py``; both print
the same output.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib
from typing import Any, Dict, List, Optional, Tuple

from fhir.resources.R4B.coding import Coding

from fhirpath import FHIRPath
from fhirpath.core import EvaluationError, Terminology

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
VITAL_SIGNS = "http://example.org/fhir/ValueSet/vital-signs"


class LocalTerminology(Terminology):
    """An in-memory terminology service (the same as in ``terminology.py``)."""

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
    """``(system, code)`` pairs of what memberOf() received."""
    if isinstance(value, str):
        return [(None, value)]
    if value.type_name == "Coding":
        return [(value.get("system"), value.get("code"))]
    if value.type_name == "CodeableConcept":
        return [pair for coding in value.child("coding") for pair in codings(coding)]
    return []


def condition_with(system: str, code: str) -> Dict[str, Any]:
    return {
        "resourceType": "Condition",
        "code": {"coding": [{"system": system, "code": code}]},
    }


def main() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"), parse_float=decimal.Decimal)
    terminology = LocalTerminology()

    # [start:usage]
    bundle = FHIRPath(data, terminology=terminology)

    print("Vital-sign observations (memberOf)")
    for observation in bundle.entry.resource.ofType("Observation").each():
        if observation.code.memberOf(VITAL_SIGNS):
            print(f"  {observation.id.scalar()} {observation.code.text.scalar()}")

    print("Conditions that are a kind of diabetes (subsumedBy)")
    diabetes = Coding(system=SNOMED, code="73211009")  # a typed Coding argument
    for condition in bundle.entry.resource.ofType("Condition").each():
        if condition.code.subsumedBy(diabetes):
            print(f"  {condition.id.scalar()} {condition.code.text.scalar()}")
    # [end:usage]

    type_2 = FHIRPath(condition_with(SNOMED, "44054006"))
    print(
        "Diabetes subsumes type 2 diabetes:",
        FHIRPath(condition_with(SNOMED, "73211009"), terminology=terminology)
        .code.subsumes(type_2.code)
        .to_list(),
    )
    observation = FHIRPath(data["entry"][7]["resource"], terminology=terminology)
    print(
        "Unknown value set:",
        observation.code.memberOf("http://example.org/fhir/ValueSet/unknown").to_list(),
    )
    try:
        FHIRPath(data["entry"][7]["resource"]).code.memberOf(VITAL_SIGNS)
    except EvaluationError as error:
        print("Without a terminology service:", error.msg)


if __name__ == "__main__":
    main()
