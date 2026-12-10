"""Validate resources with FHIRPath invariants and report every failure.

Each invariant is compiled once and then tested against every resource of its type
with ``CompiledExpression.test()``, which treats the expression as a predicate. The
input is the documentation sample data plus three resources that break a rule.

The data is FHIR R4, so each resource is first parsed into a ``fhir.resources.R4B``
model. Plain dicts are typed with the package's default (R5) models, where some R4
elements, such as ``Encounter.period``, no longer exist and would evaluate to nothing.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from fhir.resources.R4B import get_fhir_model_class

from fhirpath.core import CompiledExpression, compile

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

Resource = Dict[str, Any]


# [start:invariants]
@dataclass(frozen=True)
class Invariant:
    key: str
    resource_type: str
    human: str
    expression: CompiledExpression


def invariant(key: str, resource_type: str, human: str, expression: str) -> Invariant:
    """Parse the expression once; it is evaluated many times later."""
    return Invariant(key, resource_type, human, compile(expression))


INVARIANTS = [
    # FHIR R4 core: Observation obs-6
    invariant(
        "obs-6",
        "Observation",
        "dataAbsentReason SHALL only be present if value[x] is absent",
        "dataAbsentReason.empty() or value.empty()",
    ),
    # FHIR R4 core: Period per-1, applied to Encounter.period
    invariant(
        "per-1",
        "Encounter",
        "If present, start SHALL have a lower value than end",
        "period.all(start.hasValue().not() or end.hasValue().not() or (start <= end))",
    ),
    # Local rules of this example
    invariant(
        "vs-1",
        "Observation",
        "Vital signs need an effective time",
        "category.coding.where(code = 'vital-signs').exists() implies effective.exists()",
    ),
    invariant(
        "mrn-1",
        "Patient",
        "Every patient has an identifier with system and value",
        "identifier.where(system.exists() and value.exists()).exists()",
    ),
]
# [end:invariants]

BROKEN: List[Resource] = [
    {
        "resourceType": "Observation",
        "id": "obs-broken",
        "status": "final",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/"
                        "observation-category",
                        "code": "vital-signs",
                    }
                ]
            }
        ],
        "code": {"text": "Heart rate"},
        "valueQuantity": {"value": 70, "unit": "beats/min"},
        "dataAbsentReason": {"text": "not measured"},
    },
    {
        "resourceType": "Encounter",
        "id": "enc-broken",
        "status": "finished",
        "class": {"code": "AMB"},
        "period": {"start": "2024-05-02T10:00:00Z", "end": "2024-05-02T09:00:00Z"},
    },
    {"resourceType": "Patient", "id": "pat-broken", "name": [{"family": "Doe"}]},
]


# [start:check]
def check(resources: List[Resource]) -> List[Tuple[str, str, str]]:
    """``(reference, invariant key, message)`` for every failed invariant."""
    failures = []
    for resource in resources:
        # R4 data: type it with the R4B models (same structure as R4 for these types)
        model = get_fhir_model_class(resource["resourceType"]).model_validate(resource)
        for rule in INVARIANTS:
            if rule.resource_type != resource["resourceType"]:
                continue
            if not rule.expression.test(model):
                reference = f"{resource['resourceType']}/{resource['id']}"
                failures.append((reference, rule.key, rule.human))
    return sorted(failures)


# [end:check]


def main() -> None:
    # parse_float=Decimal keeps decimal precision, as FHIRPath requires
    bundle = json.loads(DATA.read_text(encoding="utf-8"), parse_float=decimal.Decimal)
    resources = [entry["resource"] for entry in bundle["entry"]] + BROKEN
    failures = check(resources)
    print(f"Checked {len(resources)} resources against {len(INVARIANTS)} invariants.")
    for reference, key, human in failures:
        print(f"FAIL  {reference:<24}{key:<7}{human}")
    print(f"{len(failures)} failures.")


if __name__ == "__main__":
    main()
