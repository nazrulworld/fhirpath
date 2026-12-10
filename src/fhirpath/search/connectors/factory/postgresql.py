# _*_ coding: utf-8 _*_
"""PostgreSQL connections for the search backend (psycopg 3).

URL scheme ``postgresql://user:password@host:port/dbname``. Query options:
``async=true`` (asyncio connection), ``min_size``/``max_size`` (pool size).
Every search runs in its own transaction with ``statement_timeout`` set locally.

Requires the optional dependency group ``fhirpath[postgresql]``.
"""

import json
import logging
from contextlib import asynccontextmanager, contextmanager
from typing import (
    TYPE_CHECKING,
    Any,
    AsyncIterator,
    Dict,
    Iterator,
    List,
    Optional,
    Sequence,
    Tuple,
    Union,
)

try:
    import psycopg
    from psycopg import errors as pg_errors
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    from psycopg_pool import AsyncConnectionPool, ConnectionPool
except ImportError as exc:  # pragma: no cover - exercised by test_optional_dependency
    raise ImportError(
        "The PostgreSQL search backend needs psycopg 3; install it with "
        "'pip install fhirpath[postgresql]'"
    ) from exc

from fhirpath.enums import EngineQueryType

from ...exceptions import SearchTimeoutError
from ..connection import Connection
from ..interfaces import IURL
from ..url import URL, _parse_rfc1738_args

if TYPE_CHECKING:
    from ...dialects.postgres import CompiledQuery

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"

__all__ = [
    "AsyncPostgresConnection",
    "PostgresConnection",
    "PostgresConnectionFactory",
    "create",
    "create_async",
]

_unused_logger = logging.getLogger("fhirpath.connectors.factory.postgresql")

_TRUE = {"1", "true", "yes", "on"}


def _conninfo(url: URL) -> str:
    """libpq connection string of ``url`` (password never logged)."""
    params: Dict[str, Any] = {
        "host": url.host or "127.0.0.1",
        "port": url.port or 5432,
        "dbname": url.database,
        "user": url.username,
    }
    if url.password_original:
        params["password"] = url.password_original
    return make_conninfo(**{k: v for k, v in params.items() if v is not None})


def _pool_sizes(url: URL) -> Tuple[int, int]:
    """``(min_size, max_size)`` from the URL options."""
    query = dict(url.query or {})
    return int(query.get("min_size", 1)), int(query.get("max_size", 10))


def _plan_rows(explain_result: Any) -> int:
    """Top ``Plan Rows`` of ``EXPLAIN (FORMAT JSON)`` output."""
    if isinstance(explain_result, str):
        explain_result = json.loads(explain_result)
    return int(explain_result[0]["Plan"]["Plan Rows"])


class _PostgresConnectionMixin:
    """Shared helpers of the sync and async connections."""

    statement_timeout: str = "30s"

    @staticmethod
    def _timeout_query() -> sql.Composed:
        return sql.SQL("SELECT set_config('statement_timeout', %s, true)").format()

    def finalize_search_params(
        self,
        compiled_query: "CompiledQuery",
        query_type: EngineQueryType = EngineQueryType.DML,
    ) -> str:
        """Debug text of the compiled query, for ``EngineResult.header.raw_query``.

        Values are shown separately from the SQL: they are always sent as bound
        parameters, never inlined.
        """
        statement = (
            compiled_query.count_sql
            if query_type == EngineQueryType.COUNT
            else compiled_query.sql
        )
        params = (
            compiled_query.count_params
            if query_type == EngineQueryType.COUNT
            else compiled_query.params
        )
        return f"{statement.as_string()}  -- params: {params!r}"


class PostgresConnection(Connection, _PostgresConnectionMixin):
    """Synchronous PostgreSQL connection backed by a psycopg connection pool."""

    def __init__(self, pool: ConnectionPool) -> None:
        Connection.__init__(self, pool)
        self._pool = pool

    @classmethod
    def from_url(cls, url: Union[str, URL]) -> "PostgresConnection":
        """Connection for a ``postgresql://`` URL."""
        url_ = IURL(_parse_rfc1738_args(url) if isinstance(url, str) else url)
        min_size, max_size = _pool_sizes(url_)
        pool = ConnectionPool(
            _conninfo(url_),
            open=True,
            name="fhirpath",
            min_size=min_size,
            max_size=max_size,
        )
        return cls(pool)

    @classmethod
    def from_prepared(cls, pool: ConnectionPool) -> "PostgresConnection":
        """Connection around an application-managed ``ConnectionPool``."""
        return cls(pool)

    @property
    def raw_connection(self) -> ConnectionPool:
        """The underlying ``psycopg_pool.ConnectionPool``."""
        return self._pool

    def close(self) -> None:
        """Close the pool."""
        self._pool.close()

    @contextmanager
    def get_cursor(
        self, commit: bool = False, cursor_factory: Any = None
    ) -> Iterator[psycopg.Cursor]:
        """A cursor in its own transaction (committed when ``commit`` is true,
        rolled back otherwise)."""
        with self._pool.connection() as conn:
            cursor = conn.cursor() if cursor_factory is None else cursor_factory(conn)
            try:
                with cursor:
                    yield cursor
                if commit:
                    conn.commit()
                else:
                    conn.rollback()
            except BaseException:
                conn.rollback()
                raise

    @contextmanager
    def _search_cursor(self) -> Iterator[psycopg.Cursor]:
        try:
            with self.get_cursor() as cursor:
                cursor.execute(self._timeout_query(), [self.statement_timeout])
                yield cursor
        except pg_errors.QueryCanceled as exc:
            raise SearchTimeoutError(
                f"search exceeded statement_timeout={self.statement_timeout}"
            ) from exc

    def fetch(self, compiled: "CompiledQuery") -> List[Tuple[Any, ...]]:
        """Rows of the compiled search (first column: the resource document)."""
        with self._search_cursor() as cursor:
            cursor.execute(compiled.sql, compiled.params)
            return cursor.fetchall()

    def count(self, compiled: "CompiledQuery") -> int:
        """Exact number of matches."""
        with self._search_cursor() as cursor:
            cursor.execute(compiled.count_sql, compiled.count_params)
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    def estimate(self, compiled: "CompiledQuery") -> int:
        """Planner estimate of the number of matches (``_total=estimate``)."""
        with self._search_cursor() as cursor:
            cursor.execute(
                sql.SQL("EXPLAIN (FORMAT JSON) {}").format(compiled.base_sql),
                compiled.count_params,
            )
            row = cursor.fetchone()
            return _plan_rows(row[0]) if row else 0

    def stream(
        self, compiled: "CompiledQuery", itersize: int = 500
    ) -> Iterator[Sequence[Any]]:
        """All rows through a server-side cursor (FQL queries without limit)."""
        try:
            with self._pool.connection() as conn:
                with conn.transaction():
                    conn.execute(self._timeout_query(), [self.statement_timeout])
                    with conn.cursor(name="fhirpath_stream") as cursor:
                        cursor.itersize = itersize
                        cursor.execute(compiled.sql, compiled.params)
                        yield from cursor
        except pg_errors.QueryCanceled as exc:
            raise SearchTimeoutError(
                f"search exceeded statement_timeout={self.statement_timeout}"
            ) from exc

    def server_info(self) -> Dict[str, Any]:
        """``{"version_num": int, "encoding": str}`` of the server."""
        with self.get_cursor() as cursor:
            cursor.execute(
                "SELECT current_setting('server_version_num')::int, "
                "pg_encoding_to_char(encoding) FROM pg_database "
                "WHERE datname = current_database()"
            )
            row = cursor.fetchone()
        assert row is not None
        return {"version_num": row[0], "encoding": row[1]}


class AsyncPostgresConnection(Connection, _PostgresConnectionMixin):
    """asyncio PostgreSQL connection backed by an async psycopg pool."""

    def __init__(self, pool: AsyncConnectionPool) -> None:
        Connection.__init__(self, pool)
        self._pool = pool

    @classmethod
    def is_async(cls) -> bool:
        """Whether this connection must be awaited.

        :return: always ``True``: methods of this class are coroutines.
        """
        return True

    @classmethod
    def from_url(cls, url: Union[str, URL]) -> "AsyncPostgresConnection":
        """Connection for a ``postgresql://`` URL; the pool opens on first use."""
        url_ = IURL(_parse_rfc1738_args(url) if isinstance(url, str) else url)
        min_size, max_size = _pool_sizes(url_)
        pool = AsyncConnectionPool(
            _conninfo(url_),
            open=False,
            name="fhirpath",
            min_size=min_size,
            max_size=max_size,
        )
        return cls(pool)

    @classmethod
    def from_prepared(cls, pool: AsyncConnectionPool) -> "AsyncPostgresConnection":
        """Connection around an application-managed ``AsyncConnectionPool``."""
        return cls(pool)

    @property
    def raw_connection(self) -> AsyncConnectionPool:
        """The underlying ``psycopg_pool.AsyncConnectionPool``."""
        return self._pool

    async def _ensure_open(self) -> None:
        if self._pool.closed:
            await self._pool.open()

    async def close(self) -> None:
        """Close the pool."""
        await self._pool.close()

    @asynccontextmanager
    async def get_cursor(
        self, commit: bool = False, cursor_factory: Any = None
    ) -> AsyncIterator[psycopg.AsyncCursor]:
        """A cursor in its own transaction (committed when ``commit`` is true)."""
        await self._ensure_open()
        async with self._pool.connection() as conn:
            cursor = conn.cursor() if cursor_factory is None else cursor_factory(conn)
            try:
                async with cursor:
                    yield cursor
                if commit:
                    await conn.commit()
                else:
                    await conn.rollback()
            except BaseException:
                await conn.rollback()
                raise

    @asynccontextmanager
    async def _search_cursor(self) -> AsyncIterator[psycopg.AsyncCursor]:
        try:
            async with self.get_cursor() as cursor:
                await cursor.execute(self._timeout_query(), [self.statement_timeout])
                yield cursor
        except pg_errors.QueryCanceled as exc:
            raise SearchTimeoutError(
                f"search exceeded statement_timeout={self.statement_timeout}"
            ) from exc

    async def fetch(self, compiled: "CompiledQuery") -> List[Tuple[Any, ...]]:
        """Rows of the compiled search (first column: the resource document)."""
        async with self._search_cursor() as cursor:
            await cursor.execute(compiled.sql, compiled.params)
            return await cursor.fetchall()

    async def count(self, compiled: "CompiledQuery") -> int:
        """Exact number of matches."""
        async with self._search_cursor() as cursor:
            await cursor.execute(compiled.count_sql, compiled.count_params)
            row = await cursor.fetchone()
            return int(row[0]) if row else 0

    async def estimate(self, compiled: "CompiledQuery") -> int:
        """Planner estimate of the number of matches (``_total=estimate``)."""
        async with self._search_cursor() as cursor:
            await cursor.execute(
                sql.SQL("EXPLAIN (FORMAT JSON) {}").format(compiled.base_sql),
                compiled.count_params,
            )
            row = await cursor.fetchone()
            return _plan_rows(row[0]) if row else 0

    async def stream(
        self, compiled: "CompiledQuery", itersize: int = 500
    ) -> AsyncIterator[Sequence[Any]]:
        """All rows through a server-side cursor (FQL queries without limit)."""
        await self._ensure_open()
        try:
            async with self._pool.connection() as conn:
                async with conn.transaction():
                    await conn.execute(self._timeout_query(), [self.statement_timeout])
                    async with conn.cursor(name="fhirpath_stream") as cursor:
                        cursor.itersize = itersize
                        await cursor.execute(compiled.sql, compiled.params)
                        async for row in cursor:
                            yield row
        except pg_errors.QueryCanceled as exc:
            raise SearchTimeoutError(
                f"search exceeded statement_timeout={self.statement_timeout}"
            ) from exc

    async def server_info(self) -> Dict[str, Any]:
        """``{"version_num": int, "encoding": str}`` of the server."""
        async with self.get_cursor() as cursor:
            await cursor.execute(
                "SELECT current_setting('server_version_num')::int, "
                "pg_encoding_to_char(encoding) FROM pg_database "
                "WHERE datname = current_database()"
            )
            row = await cursor.fetchone()
        assert row is not None
        return {"version_num": row[0], "encoding": row[1]}


class PostgresConnectionFactory:
    """Creates sync or async PostgreSQL connections from a URL."""

    def __init__(self, url: Union[str, URL], klass: Optional[Any] = None) -> None:
        self.url = IURL(_parse_rfc1738_args(url) if isinstance(url, str) else url)
        self.klass = klass

    def __call__(self) -> Union[PostgresConnection, AsyncPostgresConnection]:
        is_async = (
            self.klass == "async"
            or str(dict(self.url.query or {}).get("async", "")).lower() in _TRUE
        )
        if isinstance(self.klass, type):
            klass: Any = self.klass
            return klass.from_url(self.url)
        if is_async:
            return AsyncPostgresConnection.from_url(self.url)
        return PostgresConnection.from_url(self.url)


def create(
    url: Union[str, URL], klass: Optional[Any] = None, **extra: Any
) -> Union[PostgresConnection, AsyncPostgresConnection]:
    """Connection for ``url`` (``create_connection("postgresql://...")``).

    :param klass: ``"async"`` (or URL option ``async=true``) for an asyncio
        connection, or a connection class.
    """
    return PostgresConnectionFactory(url, klass)()


def create_async(
    url: Union[str, URL], klass: Optional[Any] = None, **extra: Any
) -> AsyncPostgresConnection:
    """asyncio connection for ``url``."""
    conn = PostgresConnectionFactory(url, klass or "async")()
    assert isinstance(conn, AsyncPostgresConnection)
    return conn
