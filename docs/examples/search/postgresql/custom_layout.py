"""Search an existing table with its own layout, described with ``TableRef``.

Your application may already store FHIR resources in a table that is not laid out like
fhirbase. Describe where the id, the document and the last-updated time are, and the
search setup works on that table unchanged: setup() only adds indexes, derived-value
tables and triggers next to it.

This example uses its own schema ``fhirpath_docs_custom`` (dropped and recreated), so
it does not depend on ``load.py``.

FHIR release: R4. Backend: PostgreSQL 18.7+. Install: ``fhirpath[postgresql]`` and
``psycopg[binary]``. Server address: ``FHIRPATH_DOCS_PG_DSN``.
"""

import json
import os
import pathlib
import sys

import yarl
from psycopg import sql
from psycopg.types.json import Jsonb

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.connectors import create_connection
from fhirpath.search.engine.postgresql import (
    PostgresEngine,
    PostgresSearchConfig,
    TableRef,
    backfill,
    setup,
)
from fhirpath.search.search import SearchContext, fhir_search

# appended, not prepended: this folder has packages named like the drivers
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
from searches import PG_ONLY, Search, report  # noqa: E402  isort: skip

DATA = pathlib.Path(__file__).resolve().parents[2] / "data" / "sample-data.json"
DSN = os.environ.get(
    "FHIRPATH_DOCS_PG_DSN", "postgresql://postgres@localhost:5432/fhir_db"
)
SCHEMA = "fhirpath_docs_custom"

# [start:table]
# An application table: whole resource in "doc", no fhirbase columns.
TABLE_DDL = """
CREATE TABLE {table} (
  pid      text PRIMARY KEY,
  doc      jsonb NOT NULL,
  modified timestamptz NOT NULL
)
"""
# [end:table]

# [start:config]
PATIENTS = TableRef(
    schema=SCHEMA,
    table="patients",
    id_column="pid",
    document_column="doc",
    resource_type_column=None,  # resourceType is in the document
    last_updated_column="modified",  # _lastUpdated
    version_column=None,  # no version column
    deleted_predicate=None,  # rows are deleted, not flagged
)
CONFIG = PostgresSearchConfig(schema=SCHEMA, table_map={"Patient": PATIENTS})
# [end:config]


class Engine(PostgresEngine):
    def current_url(self) -> yarl.URL:
        return yarl.URL("https://fhir.example.org/fhir/")


SEARCHES = (
    Search(
        name="custom-family",
        resource_type="Patient",
        params=(("family", "sorensen"),),
        url="Patient?family=sorensen",
        topic="string",
        backends=PG_ONLY,
        summary="String search on the custom table.",
    ),
    Search(
        name="custom-birthdate",
        resource_type="Patient",
        params=(("birthdate", "lt1980"),),
        url="Patient?birthdate=lt1980",
        topic="date",
        backends=PG_ONLY,
        summary="Date search on the custom table.",
    ),
    Search(
        name="custom-last-updated",
        resource_type="Patient",
        params=(("_lastUpdated", "ge2024-06-02"),),
        url="Patient?_lastUpdated=ge2024-06-02",
        topic="common",
        backends=PG_ONLY,
        summary="_lastUpdated reads the 'modified' column.",
    ),
)


def main() -> None:
    bundle = json.loads(DATA.read_text(encoding="utf-8"))
    patients = [
        entry["resource"]
        for entry in bundle["entry"]
        if entry["resource"]["resourceType"] == "Patient"
    ]
    connection = create_connection(DSN)
    try:
        with connection.get_cursor(commit=True) as cursor:
            schema = sql.Identifier(SCHEMA)
            cursor.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(schema))
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            table = sql.Identifier(SCHEMA, "patients")
            cursor.execute(sql.SQL(TABLE_DDL).format(table=table))
            for day, patient in enumerate(patients, start=1):
                cursor.execute(
                    sql.SQL("INSERT INTO {} VALUES (%s, %s, %s)").format(table),
                    [patient["id"], Jsonb(patient), f"2024-06-{day:02d}T12:00:00Z"],
                )
        # [start:setup]
        setup(connection, FHIR_VERSION.R4, CONFIG, ["Patient"])
        backfill(connection, ["Patient"], CONFIG)
        engine = Engine(FHIR_VERSION.R4, lambda engine: connection, None, CONFIG)
        # [end:setup]
        print(f"Patients stored in {SCHEMA}.patients (pid, doc, modified)")
        for search in SEARCHES:
            result = fhir_search(
                SearchContext(engine, search.resource_type),
                params=search.params,
                response_as_dict=True,
            )
            report(search, result)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
