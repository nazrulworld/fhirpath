"""The search catalogue shown on the PostgreSQL and Elasticsearch example pages.

Every entry is one FHIR search over the sample data set
(``docs/examples/data/sample-data.json``, FHIR R4). ``params`` is exactly what you pass
to :func:`fhirpath.search.search.fhir_search`; ``url`` is the same search written as a
FHIR RESTful query string. ``backends`` lists the backends that support the search: a
search that one backend does not support (or answers differently from the FHIR
specification) is left out of that backend's examples.
"""

from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Tuple

PG = "postgresql"
ES = "elasticsearch"
BOTH = frozenset({PG, ES})
PG_ONLY = frozenset({PG})

TOPICS = (
    "token",
    "string",
    "date",
    "reference",
    "common",
    "modifier",
    "sort",
    "paging",
    "total",
    "include",
)


@dataclass(frozen=True)
class Search:
    name: str
    """Short slug, also the section anchor on the example pages."""
    resource_type: str
    params: Tuple[Tuple[str, str], ...]
    url: str
    topic: str
    backends: FrozenSet[str]
    summary: str


SEARCHES: Tuple[Search, ...] = (
    # [start:token-identifier]
    Search(
        name="token-identifier",
        resource_type="Patient",
        params=(("identifier", "http://example.org/mrn|MRN-002"),),
        url="Patient?identifier=http://example.org/mrn|MRN-002",
        topic="token",
        backends=BOTH,
        summary="Find a patient by identifier system and value.",
    ),
    # [end:token-identifier]
    # [start:token-code]
    Search(
        name="token-code",
        resource_type="Observation",
        params=(("code", "http://loinc.org|8867-4"),),
        url="Observation?code=http://loinc.org|8867-4",
        topic="token",
        backends=BOTH,
        summary="Observations coded with LOINC 8867-4 (heart rate).",
    ),
    # [end:token-code]
    # [start:token-patient-category]
    Search(
        name="token-patient-category",
        resource_type="Observation",
        params=(("patient", "pat-1"), ("category", "vital-signs")),
        url="Observation?patient=pat-1&category=vital-signs",
        topic="token",
        backends=BOTH,
        summary="A patient's vital signs: two parameters are combined with AND.",
    ),
    # [end:token-patient-category]
    # [start:token-not]
    Search(
        name="token-not",
        resource_type="Patient",
        params=(("gender:not", "male"),),
        url="Patient?gender:not=male",
        topic="modifier",
        backends=BOTH,
        summary="Patients whose gender is not male (:not modifier).",
    ),
    # [end:token-not]
    # [start:string-starts-with]
    Search(
        name="string-starts-with",
        resource_type="Patient",
        params=(("family", "sorensen"),),
        url="Patient?family=sorensen",
        topic="string",
        backends=PG_ONLY,
        summary="FHIR string search: case- and accent-insensitive 'starts with'.",
    ),
    # [end:string-starts-with]
    # [start:string-folding]
    Search(
        name="string-folding",
        resource_type="Patient",
        params=(("family", "MULLER"),),
        url="Patient?family=MULLER",
        topic="string",
        backends=PG_ONLY,
        summary="Upper case and no umlaut still finds 'Müller'.",
    ),
    # [end:string-folding]
    # [start:string-exact]
    Search(
        name="string-exact",
        resource_type="Patient",
        params=(("family:exact", "Müller"),),
        url="Patient?family:exact=Müller",
        topic="string",
        backends=BOTH,
        summary="Exact, case- and accent-sensitive match (:exact modifier).",
    ),
    # [end:string-exact]
    # [start:string-contains]
    Search(
        name="string-contains",
        resource_type="Patient",
        params=(("family:contains", "ll"),),
        url="Patient?family:contains=ll",
        topic="modifier",
        backends=BOTH,
        summary="Family names containing 'll' anywhere (:contains modifier).",
    ),
    # [end:string-contains]
    # [start:date-day]
    Search(
        name="date-day",
        resource_type="Patient",
        params=(("birthdate", "1974-12-25"),),
        url="Patient?birthdate=1974-12-25",
        topic="date",
        backends=BOTH,
        summary="Patients born on one day.",
    ),
    # [end:date-day]
    # [start:date-month]
    Search(
        name="date-month",
        resource_type="Observation",
        params=(("date", "2024-03"),),
        url="Observation?date=2024-03",
        topic="date",
        backends=PG_ONLY,
        summary="A month-precision search matches values of any precision inside it.",
    ),
    # [end:date-month]
    # [start:date-prefix]
    Search(
        name="date-prefix",
        resource_type="Encounter",
        params=(("date", "ge2024-04-01"),),
        url="Encounter?date=ge2024-04-01",
        topic="date",
        backends=BOTH,
        summary="Encounters on or after 1 April 2024 (ge prefix).",
    ),
    # [end:date-prefix]
    # [start:date-starts-after]
    Search(
        name="date-starts-after",
        resource_type="Observation",
        params=(("date", "sa2024-01-01"),),
        url="Observation?date=sa2024-01-01",
        topic="date",
        backends=PG_ONLY,
        summary="Observations that start after 1 January 2024 (sa prefix).",
    ),
    # [end:date-starts-after]
    # [start:reference-typed]
    Search(
        name="reference-typed",
        resource_type="Observation",
        params=(("subject", "Patient/pat-2"),),
        url="Observation?subject=Patient/pat-2",
        topic="reference",
        backends=BOTH,
        summary="Observations about one patient, by Type/id reference.",
    ),
    # [end:reference-typed]
    # [start:reference-id]
    Search(
        name="reference-id",
        resource_type="Patient",
        params=(("organization", "org-1"),),
        url="Patient?organization=org-1",
        topic="reference",
        backends=BOTH,
        summary="Patients managed by one organization, by plain id.",
    ),
    # [end:reference-id]
    # [start:reference-has]
    Search(
        name="reference-has",
        resource_type="Patient",
        params=(("_has:Observation:patient:code", "8867-4"),),
        url="Patient?_has:Observation:patient:code=8867-4",
        topic="reference",
        backends=BOTH,
        summary="Patients that have a heart-rate observation (reverse chaining).",
    ),
    # [end:reference-has]
    # [start:common-id]
    Search(
        name="common-id",
        resource_type="Observation",
        params=(("_id", "obs-1,obs-6"),),
        url="Observation?_id=obs-1,obs-6",
        topic="common",
        backends=BOTH,
        summary="Several resources by id: a comma means OR.",
    ),
    # [end:common-id]
    # [start:common-last-updated]
    Search(
        name="common-last-updated",
        resource_type="Patient",
        params=(("_lastUpdated", "ge2024-06-01T12:04:00Z"),),
        url="Patient?_lastUpdated=ge2024-06-01T12:04:00Z",
        topic="common",
        backends=BOTH,
        summary="Patients changed at or after a point in time.",
    ),
    # [end:common-last-updated]
    # [start:missing]
    Search(
        name="missing",
        resource_type="Patient",
        params=(("telecom:missing", "true"),),
        url="Patient?telecom:missing=true",
        topic="modifier",
        backends=BOTH,
        summary="Patients without any telecom (:missing modifier).",
    ),
    # [end:missing]
    # [start:sort]
    Search(
        name="sort",
        resource_type="Patient",
        params=(("_sort", "-birthdate"),),
        url="Patient?_sort=-birthdate",
        topic="sort",
        backends=BOTH,
        summary="Youngest patient first ('-' sorts descending).",
    ),
    # [end:sort]
    # [start:paging]
    Search(
        name="paging",
        resource_type="Observation",
        params=(("_count", "2"), ("_sort", "_id"), ("page", "2")),
        url="Observation?_count=2&_sort=_id&page=2",
        topic="paging",
        backends=BOTH,
        summary="The second page of two results; total counts all matches.",
    ),
    # [end:paging]
    # [start:summary-count]
    Search(
        name="summary-count",
        resource_type="Observation",
        params=(("patient", "pat-1"), ("_summary", "count")),
        url="Observation?patient=pat-1&_summary=count",
        topic="total",
        backends=BOTH,
        summary="Only the number of matches, no resources.",
    ),
    # [end:summary-count]
    # [start:total-none]
    Search(
        name="total-none",
        resource_type="Observation",
        params=(("category", "laboratory"), ("_total", "none")),
        url="Observation?category=laboratory&_total=none",
        topic="total",
        backends=PG_ONLY,
        summary="Skip counting: the Bundle has no total.",
    ),
    # [end:total-none]
    # [start:elements]
    Search(
        name="elements",
        resource_type="Patient",
        params=(("active", "true"), ("_elements", "name,gender")),
        url="Patient?active=true&_elements=name,gender",
        topic="include",
        backends=BOTH,
        summary="Return only some elements of each resource.",
    ),
    # [end:elements]
    # [start:include]
    Search(
        name="include",
        resource_type="Observation",
        params=(("_id", "obs-1"), ("_include", "Observation:encounter")),
        url="Observation?_id=obs-1&_include=Observation:encounter",
        topic="include",
        backends=BOTH,
        summary="Return the referenced encounter in the same Bundle.",
    ),
    # [end:include]
    # [start:revinclude]
    Search(
        name="revinclude",
        resource_type="Patient",
        params=(("_id", "pat-1"), ("_revinclude", "Observation:subject")),
        url="Patient?_id=pat-1&_revinclude=Observation:subject",
        topic="include",
        backends=BOTH,
        summary="Return the patient's observations in the same Bundle.",
    ),
    # [end:revinclude]
)


def for_backend(backend: str) -> Tuple[Search, ...]:
    """The catalogue entries a backend supports, in catalogue order."""
    return tuple(search for search in SEARCHES if backend in search.backends)


# [start:report]
def report(search: Search, bundle: Dict[str, Any]) -> None:
    """Print a searchset Bundle (as a dict) in the format the example pages show."""
    print(f"### {search.name}")
    print(f"GET {search.url}")
    total = bundle.get("total")
    print(f"total: {total if total is not None else '(not counted)'}")
    entries = bundle.get("entry", [])
    if "_sort" not in dict(search.params):
        # Without _sort the order is up to the backend: print a stable order.
        entries = sorted(entries, key=_entry_key)
    for entry in entries:
        resource = entry["resource"]
        mode = entry.get("search", {}).get("mode", "match")
        print(f"  {mode:<8} {resource['resourceType']}/{resource['id']}")
        if "_elements" in dict(search.params):
            print(f"           elements: {', '.join(sorted(resource))}")
    print()


def _entry_key(entry: Dict[str, Any]) -> Tuple[bool, str, str]:
    resource = entry["resource"]
    is_include = entry.get("search", {}).get("mode", "match") != "match"
    return (is_include, resource["resourceType"], resource["id"])


# [end:report]
