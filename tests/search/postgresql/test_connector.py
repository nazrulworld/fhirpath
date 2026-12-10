# _*_ coding: utf-8 _*_
"""T013: psycopg 3 connections (sync and asyncio)."""

import pytest

from fhirpath.search.connectors import create_connection
from fhirpath.search.connectors.factory.postgresql import (
    AsyncPostgresConnection,
    PostgresConnection,
)
from fhirpath.search.exceptions import SearchTimeoutError
from fhirpath.search.query import Q_

pytestmark = pytest.mark.postgresql


def _patient_query(engine, limit=10):
    return Q_("Patient", engine).limit(limit)(unrestricted=True)._query


def test_create_connection_dispatches_on_scheme(pg_url):
    connection = create_connection(pg_url)
    try:
        assert isinstance(connection, PostgresConnection)
        info = connection.server_info()
        assert 180007 <= info["version_num"] < 190000
        assert info["encoding"] == "UTF8"
    finally:
        connection.close()


@pytest.mark.asyncio
async def test_create_async_connection(pg_url):
    connection = create_connection(pg_url + "?async=true")
    assert isinstance(connection, AsyncPostgresConnection)
    try:
        info = await connection.server_info()
        assert info["version_num"] >= 180007
    finally:
        await connection.close()


def test_fetch_count_estimate_stream(pg_engine):
    compiled = pg_engine._compile(_patient_query(pg_engine), unrestricted=True)
    connection = pg_engine.connection
    rows = connection.fetch(compiled)
    assert sorted(row[0]["id"] for row in rows) == ["pa", "pb", "pc", "pd"]
    assert connection.count(compiled) == 4
    assert connection.estimate(compiled) >= 0
    unlimited = Q_("Patient", pg_engine)(unrestricted=True)._query
    streamed = list(connection.stream(pg_engine._compile(unlimited, True)))
    assert len(streamed) == 4


@pytest.mark.asyncio
async def test_async_fetch_count_estimate_stream(async_pg_engine):
    engine = async_pg_engine
    compiled = engine._compile(_patient_query(engine), unrestricted=True)
    rows = await engine.connection.fetch(compiled)
    assert len(rows) == 4
    assert await engine.connection.count(compiled) == 4
    assert await engine.connection.estimate(compiled) >= 0
    unlimited = Q_("Patient", engine)(unrestricted=True)._query
    streamed = [
        r async for r in engine.connection.stream(engine._compile(unlimited, True))
    ]
    assert len(streamed) == 4


def test_statement_timeout(pg_url):
    connection = create_connection(pg_url)
    connection.statement_timeout = "50ms"
    try:
        with pytest.raises(SearchTimeoutError, match="statement_timeout=50ms"):
            with connection._search_cursor() as cursor:
                cursor.execute("SELECT pg_sleep(1)")
    finally:
        connection.close()
