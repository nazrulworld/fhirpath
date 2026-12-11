"""Validate resources with invariants written in the fluent API.

Each invariant is built once from ``P_``, an unbound chain that is not tied to a
resource, and compiled. Python operators and the ``and_``/``or_``/``implies`` methods
build the FHIRPath operators; ``P_`` inside ``where()`` and ``all()`` refers to each
item. ``CompiledExpression.test()`` then evaluates the rule as a predicate against
every resource of its type.

The data is FHIR R4, so each resource is first parsed into a ``fhir.resources.R4B``
model. Plain dicts are typed with the package's default (R5) models, where some R4
elements, such as ``Encounter.period``, no longer exist and would evaluate to nothing.

The same program written with expression strings is ``invariants.py``; both print
the same output.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from fhir.resources.R4B import get_fhir_model_class

from fhirpath import P_, FHIRPath
from fhirpath.core import CompiledExpression

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

Resource = Dict[str, Any]


# [start:invariants]
@dataclass(frozen=True)
class Invariant:
    key: str
    resource_type: str
    human: str
    rule: CompiledExpression


def invariant(key: str, resource_type: str, human: str, chain: FHIRPath) -> Invariant:
    """Compile the chain once; it is evaluated many times later."""
    return Invariant(key, resource_type, human, chain.compile())


INVARIANTS = [
    # FHIR R4 core: Observation obs-6
    invariant(
        "obs-6",
        "Observation",
        "dataAbsentReason SHALL only be present if value[x] is absent",
        P_.dataAbsentReason.empty().or_(P_.value.empty()),
    ),
    # FHIR R4 core: Period per-1, applied to Encounter.period
    invariant(
        "per-1",
        "Encounter",
        "If present, start SHALL have a lower value than end",
        P_.period.all(
            P_.start.hasValue()
            .not_()
            .or_(P_.end.hasValue().not_())
            .or_(P_.start <= P_.end)
        ),
    ),
    # Local rules of this example
    invariant(
        "vs-1",
        "Observation",
        "Vital signs need an effective time",
        P_.category.coding.where(P_.code == "vital-signs")
        .exists()
        .implies(P_.effective.exists()),
    ),
    invariant(
        "mrn-1",
        "Patient",
        "Every patient has an identifier with system and value",
        P_.identifier.where(P_.system.exists().and_(P_.value.exists())).exists(),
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
        for invariant_ in INVARIANTS:
            if invariant_.resource_type != resource["resourceType"]:
                continue
            if not invariant_.rule.test(model):
                reference = f"{resource['resourceType']}/{resource['id']}"
                failures.append((reference, invariant_.key, invariant_.human))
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
