"""Create the sample tables, install the search setup and load the sample data.

Run this once before the other PostgreSQL examples. Everything lives in the schema
``fhirpath_docs``, which the script drops and recreates, so it can run repeatedly and
never touches other schemas. In your own database you would normally use ``public``
(the default of ``PostgresSearchConfig``).

The order mirrors an existing database: resource rows are already stored when the
search setup is installed, and ``backfill()`` derives the search values for them.

FHIR release: R4. Backend: PostgreSQL 18.7+. Install: ``fhirpath[postgresql]`` and
``psycopg[binary]``. Server address: ``FHIRPATH_DOCS_PG_DSN``.
"""

import json
import os
import pathlib
from typing import Any, Dict, List

import yarl
from psycopg import sql
from psycopg.types.json import Jsonb

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.connectors import create_connection
from fhirpath.search.connectors.factory.postgresql import PostgresConnection
from fhirpath.search.engine.postgresql import (
    PostgresEngine,
    PostgresSearchConfig,
    backfill,
    setup,
)

DATA = pathlib.Path(__file__).resolve().parents[2] / "data" / "sample-data.json"
DSN = os.environ.get(
    "FHIRPATH_DOCS_PG_DSN", "postgresql://postgres@localhost:5432/fhir_db"
)
SCHEMA = "fhirpath_docs"
TYPES = [
    "Organization",
    "Practitioner",
    "Patient",
    "Encounter",
    "Observation",
    "Condition",
]

# [start:engine]
CONFIG = PostgresSearchConfig(schema=SCHEMA, resource_types=tuple(TYPES))


class Engine(PostgresEngine):
    def current_url(self) -> yarl.URL:
        """Base URL of your FHIR API; used for the links in the Bundle."""
        return yarl.URL("https://fhir.example.org/fhir/")


def make_engine(connection: PostgresConnection) -> Engine:
    return Engine(FHIR_VERSION.R4, lambda engine: connection, None, CONFIG)


# [end:engine]

# [start:tables]
# fhirbase layout: one table per resource type, the resource as jsonb.
TABLE_DDL = """
CREATE TABLE {table} (
  id            text PRIMARY KEY,
  txid          bigint NOT NULL,
  ts            timestamptz NOT NULL DEFAULT current_timestamp,
  resource_type text NOT NULL DEFAULT {resource_type},
  status        {schema}.resource_status NOT NULL,
  resource      jsonb NOT NULL
)
"""
# [end:tables]


def create_tables(connection: PostgresConnection) -> None:
    schema = sql.Identifier(SCHEMA)
    with connection.get_cursor(commit=True) as cursor:
        cursor.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(schema))
        cursor.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        cursor.execute(
            sql.SQL(
                "CREATE TYPE {}.resource_status AS ENUM "
                "('created', 'updated', 'deleted', 'recreated')"
            ).format(schema)
        )
        for resource_type in TYPES:
            cursor.execute(
                sql.SQL(TABLE_DDL).format(
                    table=sql.Identifier(SCHEMA, resource_type.lower()),
                    resource_type=sql.Literal(resource_type),
                    schema=schema,
                )
            )


# [start:insert]
def insert_resources(
    connection: PostgresConnection, resources: List[Dict[str, Any]]
) -> None:
    """Store resources the fhirbase way: ``id``, ``resourceType`` and
    ``meta.lastUpdated``/``versionId`` live in columns, not in the document."""
    with connection.get_cursor(commit=True) as cursor:
        for number, resource in enumerate(resources, start=1):
            document = dict(resource)
            resource_id = document.pop("id")
            resource_type = document.pop("resourceType")
            cursor.execute(
                sql.SQL(
                    "INSERT INTO {} (id, txid, ts, resource_type, status, resource) "
                    "VALUES (%s, %s, %s, %s, 'created', %s)"
                ).format(sql.Identifier(SCHEMA, resource_type.lower())),
                # fixed timestamps keep _lastUpdated examples reproducible
                [
                    resource_id,
                    number,
                    f"2024-06-01T12:{number:02d}:00Z",
                    resource_type,
                    Jsonb(document),
                ],
            )


# [end:insert]


def main() -> None:
    bundle = json.loads(DATA.read_text(encoding="utf-8"))
    resources = [entry["resource"] for entry in bundle["entry"]]
    connection = create_connection(DSN)
    try:
        create_tables(connection)
        insert_resources(connection, resources)
        # [start:setup]
        report = setup(connection, FHIR_VERSION.R4, CONFIG, TYPES)
        backfill(connection, TYPES, CONFIG)
        # [end:setup]
        print(f"PostgreSQL {report.server_version_num}; schema {SCHEMA}")
        print(f"Loaded {len(resources)} resources; search setup for {', '.join(TYPES)}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
