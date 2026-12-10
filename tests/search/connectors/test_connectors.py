# _*_ coding: utf-8 _*_
import psycopg
import pytest
from elasticsearch import AsyncElasticsearch, Elasticsearch

from fhirpath.search.connectors import create_connection
from fhirpath.search.connectors.factory import es as ES
from fhirpath.search.connectors.factory import pg
from tests._utils import IS_TRAVIS

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"


def test_es_connection_creation(es):
    """ """
    host, port = es
    conn_str = "es://@{0}:{1}/".format(host, port)
    conn = create_connection(conn_str, Elasticsearch)
    assert conn.raw_connection.ping() is True

    conn = ES.ElasticsearchConnection.from_url(conn_str)
    assert conn.raw_connection.ping() is True


@pytest.mark.asyncio
async def test_async_es_connection_creation(es):
    """ """
    host, port = es
    conn_str = "es://@{0}:{1}/".format(host, port)
    conn = create_connection(conn_str, "elasticsearch.AsyncElasticsearch")
    assert isinstance(conn.raw_connection, AsyncElasticsearch)
    assert await conn.raw_connection.ping() is True

    conn = ES.AsyncElasticsearchConnection.from_url(conn_str)
    assert isinstance(conn.raw_connection, AsyncElasticsearch)
    assert await conn.raw_connection.ping() is True


@pytest.mark.skipif(IS_TRAVIS, reason="ignore for travis environment")
def test_pg_connection_creation(fhirbase_pg):
    """``create_connection("pg://...")`` gives the deprecated ``pg`` connection,
    now built on psycopg 3."""
    host, port = fhirbase_pg
    conn_str = "pg://postgres:@{0}:{1}/fhir_db".format(host, port)
    connection = create_connection(conn_str)
    try:
        assert isinstance(connection, pg.PostgresConnection)
        info = connection.server_info()
        assert isinstance(info, psycopg.ConnectionInfo)
        assert info.dbname == "fhir_db"
    finally:
        connection.close()


@pytest.mark.skipif(IS_TRAVIS, reason="ignore for travis environment")
def test_pg_connection_from_url(fhirbase_pg):
    """``from_url`` keeps the former pool bounds (1..20) unless the URL sets them."""
    host, port = fhirbase_pg
    conn_str = "pg://postgres:@{0}:{1}/fhir_db".format(host, port)
    connection = pg.PostgresConnection.from_url(conn_str)
    try:
        assert connection.server_info() is not None
        assert (connection.pool.min_size, connection.pool.max_size) == (1, 20)
    finally:
        connection.close()

    sized = pg.PostgresConnection.from_url(conn_str + "?min_size=2&max_size=4")
    try:
        assert (sized.pool.min_size, sized.pool.max_size) == (2, 4)
    finally:
        sized.close()


@pytest.mark.skipif(IS_TRAVIS, reason="ignore for travis environment")
def test_pg_raw_connection_and_cursors(fhirbase_pg):
    """``raw_connection`` yields a psycopg 3 connection; ``get_cursor`` commits
    only when asked and takes psycopg 3 row factories and cursor classes."""
    from psycopg.rows import dict_row

    host, port = fhirbase_pg
    connection = pg.create("pg://postgres:@{0}:{1}/fhir_db".format(host, port))
    try:
        with connection.raw_connection as conn:
            assert isinstance(conn, psycopg.Connection)
            assert conn.execute("SELECT 1").fetchone() == (1,)

        with connection.get_cursor(commit=True) as cursor:
            cursor.execute("CREATE TABLE IF NOT EXISTS pg_shim_t (v int)")
            cursor.execute("TRUNCATE pg_shim_t")
        with connection.get_cursor() as cursor:  # rolled back
            cursor.execute("INSERT INTO pg_shim_t VALUES (1)")
        with connection.get_cursor(commit=True) as cursor:
            cursor.execute("INSERT INTO pg_shim_t VALUES (2)")

        with connection.get_cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT v FROM pg_shim_t ORDER BY v")
            assert cursor.fetchall() == [{"v": 2}]
        with connection.get_cursor(
            cursor_factory=psycopg.ClientCursor, row_factory=dict_row
        ) as cursor:
            assert isinstance(cursor, psycopg.ClientCursor)
            cursor.execute("SELECT count(*) AS n FROM pg_shim_t")
            assert cursor.fetchone() == {"n": 1}

        with connection.get_cursor(commit=True) as cursor:
            cursor.execute("DROP TABLE pg_shim_t")
    finally:
        connection.close()


def test_pg_server_info_without_server():
    """An unreachable server gives ``None`` and a logged warning, as before."""
    connection = pg.PostgresConnection(
        pg.ConnectionPool(
            "host=127.0.0.1 port=1 dbname=x connect_timeout=1",
            open=True,
            min_size=0,
            max_size=1,
            timeout=1,
        )
    )
    try:
        assert connection.server_info() is None
    finally:
        connection.close()


def test_pg_factory_honours_klass():
    """``create(url, klass)`` builds ``klass.from_url(url)``."""

    class Custom:
        @classmethod
        def from_url(cls, url):
            return (cls, url.drivername, url.database)

    assert pg.create("pg://postgres@localhost/fhir_db", Custom) == (
        Custom,
        "pg",
        "fhir_db",
    )


def test_pg_factory_accepts_a_dotted_klass_path():
    """Like every ``ConnectionFactory``, ``klass`` may be a dotted import path."""
    factory = pg.PostgresConnectionFactory(
        "pg://postgres@localhost/fhir_db",
        "fhirpath.search.connectors.factory.pg.PostgresConnection",
    )
    assert factory.klass is pg.PostgresConnection
    assert factory.url.database == "fhir_db"
