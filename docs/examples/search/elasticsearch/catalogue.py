"""Run every catalogue search that the Elasticsearch backend supports.

The searches are defined once in ``docs/examples/search/searches.py`` and run on both
backends. Run ``load.py`` first.

FHIR release: R4. Backend: Elasticsearch 7.17. Install: ``fhirpath`` and
``elasticsearch[async]>=7.17,<8``. Server address: ``FHIRPATH_DOCS_ES_URL``.
"""

import pathlib
import sys

from engine import make_engine

from fhirpath.search.search import SearchContext, fhir_search

# appended, not prepended: this folder has packages named like the drivers
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
from searches import ES, for_backend, report  # noqa: E402  isort: skip


def main() -> None:
    engine = make_engine()
    try:
        # [start:run]
        for search in for_backend(ES):
            bundle = fhir_search(
                SearchContext(engine, search.resource_type),
                params=search.params,
                response_as_dict=True,
            )
            report(search, bundle)
        # [end:run]
    finally:
        engine.connection.raw_connection.close()


if __name__ == "__main__":
    main()
