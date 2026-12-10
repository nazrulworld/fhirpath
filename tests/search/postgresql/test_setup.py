# _*_ coding: utf-8 _*_
"""T011/T012: setup SQL and lifecycle (FR-015, FR-015a, FR-015b).

Lifecycle tests use the ``Basic`` and ``Device`` tables, which the shared IPA
fixture does not touch.
"""

import hashlib
import json

import pytest

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.engine.postgresql import (
    async_backfill,
    async_setup,
    async_teardown,
    backfill,
    generate_setup_sql,
    setup,
    teardown,
)
from fhirpath.search.engine.postgresql.schema import check_server
from fhirpath.search.exceptions import ConfigurationError

from ..._utils import pg_insert_resource

TYPES = ("Basic", "Device")


# --- T011: generated SQL (no database) -------------------------------------------


def test_generated_setup_sql():
    script = generate_setup_sql(FHIR_VERSION.R4, resource_types=["Patient"])
    for expected in (
        "CREATE EXTENSION IF NOT EXISTS unaccent",
        "CREATE EXTENSION IF NOT EXISTS pg_trgm",
        "CREATE EXTENSION IF NOT EXISTS btree_gist",
        'FUNCTION "public".fhirpath_fold(t text)',
        'FUNCTION "public".fhirpath_like_escape(t text)',
        'FUNCTION "public".fhirpath_date_span(v text, zone text)',
        "RAISE WARNING",
        'CREATE TABLE IF NOT EXISTS "public"."patient__date"',
        "CHECK (NOT isempty(span))",
        'CREATE TABLE IF NOT EXISTS "public"."patient__string"',
        "USING gist (path, span)",
        "USING spgist (skey)",
        "USING gin (skey gin_trgm_ops)",
        'USING gin ("resource" jsonb_path_ops)',
        '("ts", "id")',
        "WITH ORDINALITY",
        'left("public"."fhirpath_fold"(x.raw), 1024)',
        'AFTER INSERT OR UPDATE OF "resource", "id" OR DELETE ON "public"."patient"',
        'AFTER TRUNCATE ON "public"."patient"',
        "'Patient.name.family'",
        "'Patient.birthDate'",
    ):
        assert expected in script, expected
    # no B-tree on unbounded string values (data-model §3)
    assert "(path, value)" not in script


@pytest.mark.parametrize(
    "version_num, encoding",
    [(180006, "UTF8"), (170005, "UTF8"), (190000, "UTF8"), (180007, "LATIN1")],
)
def test_check_server_rejects(version_num, encoding):
    with pytest.raises(ConfigurationError):
        check_server(version_num, encoding)


@pytest.mark.parametrize("version_num", [180007, 180009, 189999])
def test_check_server_accepts(version_num):
    check_server(version_num, "UTF8")


def test_unknown_resource_type_is_rejected():
    with pytest.raises(ConfigurationError):
        generate_setup_sql(FHIR_VERSION.R4, resource_types=["patient; drop"])


# --- T012: lifecycle on a live server ------------------------------------------------


def _rows(connection, query, params=None):
    with connection.get_cursor() as cursor:
        cursor.execute(query, params)
        return cursor.fetchall()


def _checksum(connection, table):
    rows = _rows(
        connection,
        f"SELECT id, resource_type, txid, ts::text, status::text, resource::text "
        f"FROM public.{table} ORDER BY id",
    )
    return len(rows), hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def _clean(connection):
    teardown(connection, resource_types=TYPES)
    with connection.get_cursor(commit=True) as cursor:
        cursor.execute("TRUNCATE public.basic, public.device")


BASIC_BEFORE = {"resourceType": "Basic", "id": "b-before", "created": "2020-02"}
BASIC = {"resourceType": "Basic", "id": "b1", "created": "2021-03-04"}
BAD_DATE = {"resourceType": "Basic", "id": "b-bad", "created": "2021-13-45"}
DEVICE = {
    "resourceType": "Device",
    "id": "dev1",
    "deviceName": [{"name": "Ångström Pump", "type": "user-friendly-name"}],
}


@pytest.mark.postgresql
def test_setup_lifecycle(pg_connection):
    connection = pg_connection
    _clean(connection)
    try:
        with connection.get_cursor(commit=True) as cursor:
            pg_insert_resource(cursor, BASIC_BEFORE, "2025-01-01T00:00:00Z", 1)
            pg_insert_resource(cursor, BAD_DATE, "2025-01-01T00:00:00Z", 2)

        report = setup(connection, FHIR_VERSION.R4, resource_types=TYPES)
        assert report.changed == list(TYPES)
        assert report.server_version_num >= 180007
        again = setup(connection, FHIR_VERSION.R4, resource_types=TYPES)
        assert again.no_changes and again.unchanged == list(TYPES)

        # rows stored before setup have no derived values until backfill
        assert _rows(connection, "SELECT count(*) FROM basic__date") == [(0,)]
        reports = {r.resource_type: r for r in backfill(connection, TYPES)}
        assert reports["Basic"].rows == 2
        assert reports["Basic"].unparseable_dates == 1  # never fails the write
        assert _rows(connection, "SELECT resource_id, path, ord FROM basic__date") == [
            ("b-before", "Basic.created", [])
        ]
        assert _rows(
            connection,
            "SELECT backfilled_at IS NOT NULL FROM fhirpath_setup "
            "WHERE resource_type = 'Basic'",
        ) == [(True,)]

        # INSERT: derived rows exist inside the writer's transaction
        with connection.get_cursor(commit=True) as cursor:
            pg_insert_resource(cursor, BASIC, "2025-01-02T00:00:00Z", 3)
            pg_insert_resource(cursor, DEVICE, "2025-01-02T00:00:00Z", 4)
            cursor.execute("SELECT count(*) FROM basic__date WHERE resource_id = 'b1'")
            assert cursor.fetchone() == (1,)
        assert _rows(
            connection,
            "SELECT path, value, replace(skey, chr(31), '|') FROM device__string",
        ) == [
            (
                "Device.deviceName.name",
                "Ångström Pump",
                "Device.deviceName.name|angstrom pump",
            )
        ]

        # UPDATE of another column leaves derived rows alone
        before = _rows(
            connection, "SELECT ctid::text FROM basic__date WHERE resource_id = 'b1'"
        )
        with connection.get_cursor(commit=True) as cursor:
            cursor.execute("UPDATE basic SET status = 'updated' WHERE id = 'b1'")
        assert (
            _rows(
                connection,
                "SELECT ctid::text FROM basic__date WHERE resource_id = 'b1'",
            )
            == before
        )

        # UPDATE of the document replaces derived rows
        with connection.get_cursor(commit=True) as cursor:
            cursor.execute(
                'UPDATE basic SET resource = resource || \'{"created": "1999"}\' '
                "WHERE id = 'b1'"
            )
        assert _rows(
            connection,
            "SELECT lower(span)::date::text, upper(span)::date::text FROM basic__date "
            "WHERE resource_id = 'b1'",
        ) == [("1999-01-01", "2000-01-01")]

        # DELETE removes them
        with connection.get_cursor(commit=True) as cursor:
            cursor.execute("DELETE FROM basic WHERE id = 'b1'")
        assert _rows(
            connection, "SELECT count(*) FROM basic__date WHERE resource_id = 'b1'"
        ) == [(0,)]

        # TRUNCATE is mirrored
        resource_checksum = _checksum(connection, "device")
        with connection.get_cursor(commit=True) as cursor:
            cursor.execute("TRUNCATE device__string")  # simulate drift
            cursor.execute("TRUNCATE basic")
        assert _rows(connection, "SELECT count(*) FROM basic__date") == [(0,)]

        # teardown removes every object; resource rows stay identical
        teardown(connection, resource_types=TYPES)
        assert _checksum(connection, "device") == resource_checksum
        assert _rows(
            connection,
            "SELECT to_regclass('public.basic__date'), to_regclass('public.device__string')",
        ) == [(None, None)]
        assert _rows(
            connection,
            "SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'basic__fhirpath%' "
            "OR tgname LIKE 'device__fhirpath%'",
        ) == [(0,)]
        assert _rows(
            connection,
            "SELECT count(*) FROM fhirpath_setup WHERE resource_type IN ('Basic', 'Device')",
        ) == [(0,)]
        # other installed types (the IPA fixture) are untouched
        assert _rows(
            connection, "SELECT to_regclass('public.patient__date')::text"
        ) == [("patient__date",)]
    finally:
        _clean(connection)


@pytest.mark.postgresql
def test_setup_missing_table(pg_connection):
    from fhirpath.search.engine.postgresql import PostgresSearchConfig, TableRef

    config = PostgresSearchConfig(
        table_map={"Basic": TableRef(schema="public", table="no_such_table")}
    )
    with pytest.raises(ConfigurationError, match="no_such_table"):
        setup(pg_connection, FHIR_VERSION.R4, config=config, resource_types=["Basic"])


@pytest.mark.postgresql
@pytest.mark.asyncio
async def test_async_setup_lifecycle(pg_connection, async_pg_connection):
    _clean(pg_connection)
    try:
        report = await async_setup(
            async_pg_connection, FHIR_VERSION.R4, resource_types=["Basic"]
        )
        assert report.changed == ["Basic"]
        with pg_connection.get_cursor(commit=True) as cursor:
            pg_insert_resource(cursor, BASIC, "2025-01-02T00:00:00Z", 3)
        reports = await async_backfill(async_pg_connection, ["Basic"])
        assert reports[0].rows == 1 and reports[0].date_rows == 1
        await async_teardown(async_pg_connection, resource_types=["Basic"])
        assert _rows(pg_connection, "SELECT to_regclass('public.basic__date')") == [
            (None,)
        ]
    finally:
        _clean(pg_connection)
