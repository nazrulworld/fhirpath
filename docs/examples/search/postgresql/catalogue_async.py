"""The PostgreSQL search catalogue with asyncio.

Same searches and output as ``catalogue.py``; the engine is ``AsyncPostgresEngine``
on an asyncio connection, and ``fhir_search`` returns an awaitable. Run ``load.py``
first.

FHIR release: R4. Backend: PostgreSQL 18.7+. Install: ``fhirpath[postgresql]`` and
``psycopg[binary]``. Server address: ``FHIRPATH_DOCS_PG_DSN``.
"""

import asyncio
import pathlib
import sys

import yarl
from load import CONFIG, DSN

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.connectors.factory.postgresql import create_async
from fhirpath.search.engine.postgresql import AsyncPostgresEngine
from fhirpath.search.search import SearchContext, fhir_search

# appended, not prepended: this folder has packages named like the drivers
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
from searches import PG, for_backend, report  # noqa: E402  isort: skip


# [start:engine]
class AsyncEngine(AsyncPostgresEngine):
    def current_url(self) -> yarl.URL:
        return yarl.URL("https://fhir.example.org/fhir/")


async def main() -> None:
    connection = create_async(DSN)  # or create_connection(DSN + "?async=true")
    engine = AsyncEngine(FHIR_VERSION.R4, lambda engine: connection, None, CONFIG)
    try:
        for search in for_backend(PG):
            bundle = await fhir_search(
                SearchContext(engine, search.resource_type),
                params=search.params,
                response_as_dict=True,
            )
            report(search, bundle)
    finally:
        await connection.close()


# [end:engine]


if __name__ == "__main__":
    asyncio.run(main())
