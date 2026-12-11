"""Extract, filter and reshape data from a FHIR Bundle with the fluent API.

``FHIRPath(bundle)`` wraps the Bundle; attribute access navigates, method calls run
FHIRPath functions. ``each()`` walks a collection item by item, and every item is
still a ``FHIRPath`` object; ``first_value()`` takes a plain value out.

The same program written with expression strings is ``bundle_extraction.py``; both
print the same output.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

import decimal
import json
import pathlib

from fhirpath import FHIRPath

DATA = pathlib.Path(__file__).resolve().parents[1] / "data" / "sample-data.json"

LOINC = "http://loinc.org"


def main() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"), parse_float=decimal.Decimal)
    bundle = FHIRPath(data)

    # [start:patients]
    print("Patients")
    for patient in bundle.entry.resource.ofType("Patient").each():
        full_name = patient.name.where("use = 'official'").select(
            "given.first() + ' ' + family"
        )
        row = (
            f"  {patient.id.first_value()!s:<7}{full_name.first_value()!s:<16}"
            f"{patient.gender.first_value()!s:<8}"
            f"{patient.birthDate.first_value()!s:<12}"
            f"{patient.address.city.first_value('')}"
        )
        deceased = patient.deceased.ofType("dateTime")
        if deceased:
            row += f" (deceased {deceased.first_value()})"
        print(row)
    # [end:patients]

    # [start:vital-signs]
    print("Vital signs")
    vital_signs = bundle.entry.resource.ofType("Observation").where(
        "category.coding.where(code = 'vital-signs').exists()"
    )
    for observation in vital_signs.each():
        patient_id = observation.subject.reference.replace("Patient/", "")
        value = observation.value.ofType("Quantity").select(
            "value.toString() + ' ' + unit"
        )
        effective = observation.effective.select(
            "iif($this is Period,"
            " start.toString() + ' .. ' + end.toString(), $this.toString())"
        )
        print(
            f"  {observation.id.first_value()!s:<7}{patient_id.first_value()!s:<7}"
            f"{observation.code.text.first_value()!s:<18}"
            f"{value.first_value('')!s:<14}{effective.first_value('')}"
        )
    # [end:vital-signs]

    # [start:aggregates]
    heart_rate = (
        bundle.entry.resource.ofType("Observation")
        .where(f"code.coding.where(system = '{LOINC}' and code = '8867-4').exists()")
        .value.ofType("Quantity")
        .value.avg()
    )
    print(f"Average heart rate: {heart_rate.first_value()} beats/min")

    active_conditions = (
        bundle.entry.resource.ofType("Condition")
        .where("clinicalStatus.coding.code = 'active'")
        .select("subject.reference.replace('Patient/', '') + ' ' + code.text")
    )
    print("Active conditions: " + ", ".join(active_conditions))
    # [end:aggregates]


if __name__ == "__main__":
    main()
