"""The Elasticsearch search catalogue with asyncio.

Same searches and output as ``catalogue.py``; the engine is
``AsyncElasticsearchEngine`` on an ``AsyncElasticsearch`` client, and ``fhir_search``
returns an awaitable. Run ``load.py`` first.

FHIR release: R4. Backend: Elasticsearch 7.17. Install: ``fhirpath`` and
``elasticsearch[async]>=7.17,<8``. Server address: ``FHIRPATH_DOCS_ES_URL``.
"""

import asyncio
import pathlib
import sys

from engine import make_async_engine

from fhirpath.search.search import SearchContext, fhir_search

# appended, not prepended: this folder has packages named like the drivers
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
from searches import ES, for_backend, report  # noqa: E402  isort: skip


# [start:engine]
async def main() -> None:
    engine = make_async_engine()  # AsyncElasticsearchEngine, AsyncElasticsearch client
    try:
        for search in for_backend(ES):
            bundle = await fhir_search(
                SearchContext(engine, search.resource_type),
                params=search.params,
                response_as_dict=True,
            )
            report(search, bundle)
    finally:
        await engine.connection.raw_connection.close()


# [end:engine]


if __name__ == "__main__":
    asyncio.run(main())
