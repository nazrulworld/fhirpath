"""Extract, filter and reshape data from a FHIR Bundle with FHIRPath.

The expressions are compiled once at import time and evaluated per resource; the
aggregate and the condition list run over the whole Bundle in one expression.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib
from typing import Any, Dict, List

from fhirpath.core import compile

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

Resource = Dict[str, Any]

# [start:expressions]
PATIENTS = compile("entry.resource.ofType(Patient)")
FULL_NAME = compile("name.where(use = 'official').select(given.first() + ' ' + family)")
CITY = compile("address.city.first()")
DECEASED = compile("deceased.ofType(dateTime)")

VITAL_SIGNS = compile(
    "entry.resource.ofType(Observation)"
    ".where(category.coding.where(code = 'vital-signs').exists())"
)
PATIENT_ID = compile("subject.reference.replace('Patient/', '')")
VALUE = compile("value.ofType(Quantity).select(value.toString() + ' ' + unit)")
EFFECTIVE = compile(
    "effective.select(iif($this is Period,"
    " start.toString() + ' .. ' + end.toString(), $this.toString()))"
)

AVERAGE_HEART_RATE = compile(
    "entry.resource.ofType(Observation)"
    ".where(code.coding.where(system = 'http://loinc.org' and code = '8867-4').exists())"
    ".value.ofType(Quantity).value.avg()"
)
ACTIVE_CONDITIONS = compile(
    "entry.resource.ofType(Condition)"
    ".where(clinicalStatus.coding.code = 'active')"
    ".select(subject.reference.replace('Patient/', '') + ' ' + code.text)"
)
# [end:expressions]


def text(values: List[Any]) -> str:
    """A FHIRPath result is a list; show its first item as text ('' if empty)."""
    return str(values[0]) if values else ""


def main() -> None:
    bundle = json.loads(DATA.read_text(encoding="utf-8"), parse_float=decimal.Decimal)

    # [start:rows]
    print("Patients")
    for patient in PATIENTS.evaluate(bundle):
        row = (
            f"  {patient['id']:<7}{text(FULL_NAME.evaluate(patient)):<16}"
            f"{patient['gender']:<8}{patient['birthDate']:<12}"
            f"{text(CITY.evaluate(patient))}"
        )
        deceased = DECEASED.evaluate(patient)
        if deceased:
            row += f" (deceased {deceased[0]})"
        print(row)

    print("Vital signs")
    for observation in VITAL_SIGNS.evaluate(bundle):
        print(
            f"  {observation['id']:<7}{text(PATIENT_ID.evaluate(observation)):<7}"
            f"{observation['code']['text']:<18}{text(VALUE.evaluate(observation)):<14}"
            f"{text(EFFECTIVE.evaluate(observation))}"
        )
    # [end:rows]

    print(f"Average heart rate: {text(AVERAGE_HEART_RATE.evaluate(bundle))} beats/min")
    print("Active conditions: " + ", ".join(ACTIVE_CONDITIONS.evaluate(bundle)))


if __name__ == "__main__":
    main()
