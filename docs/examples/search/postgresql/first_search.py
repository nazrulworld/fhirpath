"""A first FHIR search on PostgreSQL: one patient's vital signs.

Run ``load.py`` first. This script is self-contained: an engine, a connection and one
``fhir_search`` call.

FHIR release: R4. Backend: PostgreSQL 18.7+. Install: ``fhirpath[postgresql]`` and
``psycopg[binary]``. Server address: ``FHIRPATH_DOCS_PG_DSN``.
"""

import os

import yarl

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.connectors import create_connection
from fhirpath.search.engine.postgresql import PostgresEngine, PostgresSearchConfig
from fhirpath.search.search import SearchContext, fhir_search

DSN = os.environ.get(
    "FHIRPATH_DOCS_PG_DSN", "postgresql://postgres@localhost:5432/fhir_db"
)


class Engine(PostgresEngine):
    def current_url(self) -> yarl.URL:
        return yarl.URL("https://fhir.example.org/fhir/")  # your FHIR base URL


def main() -> None:
    # [start:readme]
    connection = create_connection(DSN)  # "postgresql://user:password@host/db"
    config = PostgresSearchConfig(schema="fhirpath_docs")  # default schema: public
    engine = Engine(FHIR_VERSION.R4, lambda engine: connection, None, config)

    bundle = fhir_search(
        SearchContext(engine, "Observation"),
        params=(("patient", "pat-1"), ("category", "vital-signs")),
        response_as_dict=True,
    )
    # [end:readme]
    print("GET Observation?patient=pat-1&category=vital-signs")
    print(f"total: {bundle['total']}")
    for entry in bundle["entry"]:
        observation = entry["resource"]
        quantity = observation["valueQuantity"]
        print(
            f"  Observation/{observation['id']:<6} {observation['code']['text']:<12} "
            f"{quantity['value']} {quantity['unit']}"
        )
    connection.close()


if __name__ == "__main__":
    main()
