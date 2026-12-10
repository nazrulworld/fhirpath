"""A first FHIR search on Elasticsearch: one patient's vital signs.

The same search, and the same calling code, as the PostgreSQL first search; only the
engine differs. Run ``load.py`` first.

FHIR release: R4. Backend: Elasticsearch 7.17. Install: ``fhirpath`` and
``elasticsearch[async]>=7.17,<8``. Server address: ``FHIRPATH_DOCS_ES_URL``.
"""

from engine import make_engine

from fhirpath.search.search import SearchContext, fhir_search


def main() -> None:
    engine = make_engine()
    # [start:search]
    bundle = fhir_search(
        SearchContext(engine, "Observation"),
        params=(("patient", "pat-1"), ("category", "vital-signs")),
        response_as_dict=True,
    )
    # [end:search]
    print("GET Observation?patient=pat-1&category=vital-signs")
    print(f"total: {bundle['total']}")
    for entry in sorted(bundle["entry"], key=lambda e: e["resource"]["id"]):
        observation = entry["resource"]
        quantity = observation["valueQuantity"]
        print(
            f"  Observation/{observation['id']:<6} {observation['code']['text']:<12} "
            f"{quantity['value']} {quantity['unit']}"
        )
    engine.connection.raw_connection.close()


if __name__ == "__main__":
    main()
