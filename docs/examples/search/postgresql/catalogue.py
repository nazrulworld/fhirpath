"""Run every catalogue search that PostgreSQL supports and print the results.

The searches are defined once in ``docs/examples/search/searches.py`` and run on both
backends. Run ``load.py`` first.

FHIR release: R4. Backend: PostgreSQL 18.7+. Install: ``fhirpath[postgresql]`` and
``psycopg[binary]``. Server address: ``FHIRPATH_DOCS_PG_DSN``.
"""

import pathlib
import sys

from load import DSN, make_engine

from fhirpath.search.connectors import create_connection
from fhirpath.search.search import SearchContext, fhir_search

# appended, not prepended: this folder has packages named like the drivers
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
from searches import PG, for_backend, report  # noqa: E402  isort: skip


def main() -> None:
    connection = create_connection(DSN)
    engine = make_engine(connection)
    try:
        # [start:run]
        for search in for_backend(PG):
            bundle = fhir_search(
                SearchContext(engine, search.resource_type),
                params=search.params,
                response_as_dict=True,
            )
            report(search, bundle)
        # [end:run]
    finally:
        connection.close()


if __name__ == "__main__":
    main()
