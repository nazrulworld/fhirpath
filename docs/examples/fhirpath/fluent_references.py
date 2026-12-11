"""Follow references with ``resolve()`` in the fluent API.

``resolve()`` finds Bundle entries and contained resources by itself. Any other
reference (``Patient/123``, an absolute URL) is handed to the ``resolver`` passed to
``FHIRPath()``, typically a lookup in your own database; here a dict plays that role.

The same program written with expression strings is ``references.py``; both print
the same output.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib
from typing import Any, Dict, Optional

from fhirpath import FHIRPath

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

Resource = Dict[str, Any]


def show(label: str, values: FHIRPath) -> None:
    print(f"  {label:<26}-> {values.to_list()}")


def main() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"), parse_float=decimal.Decimal)

    # [start:bundle]
    print("Inside the Bundle (no resolver needed)")
    bundle = FHIRPath(data)
    obs_1 = bundle.entry.resource.ofType("Observation").where("id = 'obs-1'")
    show("obs-1 subject", obs_1.subject.resolve().name.family)
    show("obs-1 encounter status", obs_1.encounter.resolve().status)
    pat_1 = bundle.entry.resource.ofType("Patient").where("id = 'pat-1'")
    show("pat-1 generalPractitioner", pat_1.generalPractitioner.resolve().name.family)
    # [end:bundle]

    # [start:contained]
    print("Contained resource")
    observation = {
        "resourceType": "Observation",
        "id": "obs-contained",
        "status": "final",
        "code": {"text": "Heart rate"},
        "contained": [
            {"resourceType": "Practitioner", "id": "p1", "name": [{"family": "Jensen"}]}
        ],
        "performer": [{"reference": "#p1"}],
    }
    show(
        "obs-contained performer",
        FHIRPath(observation).performer.resolve().name.family,
    )
    # [end:contained]

    # [start:resolver]
    # Your own store: here every sample resource, keyed by "Type/id".
    store = {
        f"{entry['resource']['resourceType']}/{entry['resource']['id']}": entry[
            "resource"
        ]
        for entry in data["entry"]
    }

    def resolver(reference: str, origin: Any) -> Optional[Resource]:
        """Return the resource (a dict or a model instance), or None if unknown."""
        print(f"  resolver asked for {reference}")
        return store.get(reference)

    print("With a resolver (your own store)")
    new = {
        "resourceType": "Observation",
        "id": "obs-new",
        "status": "final",
        "code": {"text": "Heart rate"},
        "subject": {"reference": "Patient/pat-2"},
    }
    show(
        "obs-new subject",
        FHIRPath(new, resolver=resolver)
        .subject.resolve()
        .name.select("given.first() + ' ' + family"),
    )
    lost = dict(new, id="obs-lost", subject={"reference": "Patient/unknown"})
    show("obs-lost subject", FHIRPath(lost, resolver=resolver).subject.resolve())
    # [end:resolver]


if __name__ == "__main__":
    main()
