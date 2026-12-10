# _*_ coding: utf-8 _*_
"""Deprecated PostgreSQL connection for the URL scheme ``pg://``.

A thin compatibility layer over
:mod:`fhirpath.search.connectors.factory.postgresql`: it runs on psycopg 3 and
needs the optional dependency group ``fhirpath[postgresql]``. psycopg2 is no
longer used.

.. deprecated:: 1.0.0
    Use :mod:`fhirpath.search.connectors.factory.postgresql` (sync and asyncio,
    URL scheme ``postgresql://``). This module will be removed in the next major
    release.

Changed in 1.0.0 (an exception to constitution IV, recorded in ``HISTORY.rst``):
the objects it hands out are psycopg 3 objects. ``raw_connection`` yields a
``psycopg.Connection``; ``get_cursor(cursor_factory=...)`` takes a psycopg 3
cursor class, and ``row_factory=`` (for example ``psycopg.rows.dict_row``)
replaces psycopg2 cursor classes such as ``RealDictCursor``; ``server_info()``
returns a ``psycopg.ConnectionInfo``.
"""

import logging
import warnings
from contextlib import contextmanager
from typing import Any, ContextManager, Iterator, Optional, Union

import psycopg
from psycopg_pool import ConnectionPool

from ..interfaces import IURL
from ..url import URL, _parse_rfc1738_args
from . import ConnectionFactory
from .postgresql import PostgresConnection as _PostgresConnection
from .postgresql import _conninfo

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"

__all__ = ["PostgresConnection", "PostgresConnectionFactory", "create"]

logger = logging.getLogger("fhirpath.connectors.factory.pg")

warnings.warn(
    "fhirpath.search.connectors.factory.pg ('pg://') is deprecated; "
    "use fhirpath.search.connectors.factory.postgresql ('postgresql://')",
    DeprecationWarning,
    stacklevel=2,
)

#: Pool bounds of the former psycopg2 ``SimpleConnectionPool(1, 20)``; the URL
#: options ``min_size`` and ``max_size`` override them.
DEFAULT_MIN_SIZE = 1
DEFAULT_MAX_SIZE = 20


def _as_url(url: Union[str, URL]) -> URL:
    return IURL(_parse_rfc1738_args(url) if isinstance(url, str) else url)


class PostgresConnection(_PostgresConnection):
    """``pg://`` connection; see the module documentation for what changed.

    Searching (``fetch``, ``count``, ``estimate``, ``stream``) is inherited from
    :class:`fhirpath.search.connectors.factory.postgresql.PostgresConnection`.
    """

    # The parent returns the pool; pg:// kept its former "with raw_connection as
    # conn" contract, so this override narrows to a pooled-connection context.
    @property
    def raw_connection(  # type: ignore[override]
        self,
    ) -> ContextManager[psycopg.Connection]:
        """A pooled connection, as a context manager::

            with connection.raw_connection as conn:
                conn.execute("SELECT 1")

        The transaction is committed when the block succeeds and rolled back when
        it raises; the connection then returns to the pool.
        """
        return self._pool.connection()

    @property
    def pool(self) -> ConnectionPool:
        """The underlying ``psycopg_pool.ConnectionPool``."""
        return self._pool

    @contextmanager
    def get_cursor(
        self,
        commit: bool = False,
        cursor_factory: Any = None,
        row_factory: Any = None,
    ) -> Iterator[psycopg.Cursor]:
        """A cursor in its own transaction.

        :param commit: commit when the block succeeds; otherwise roll back.
        :param cursor_factory: a psycopg 3 cursor class (or a callable taking the
            connection), for example ``psycopg.ClientCursor``.
        :param row_factory: a psycopg 3 row factory, for example
            ``psycopg.rows.dict_row`` (the replacement for psycopg2's
            ``RealDictCursor``).
        :return: the cursor, closed when the block ends.
        """
        with self._pool.connection() as conn:
            if cursor_factory is not None:
                cursor = cursor_factory(conn)
                if row_factory is not None:
                    cursor.row_factory = row_factory
            elif row_factory is not None:
                cursor = conn.cursor(row_factory=row_factory)
            else:
                cursor = conn.cursor()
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

    @classmethod
    def from_url(cls, url: Union[str, URL]) -> "PostgresConnection":
        """Connection for a ``pg://`` (or ``postgresql://``) URL.

        :param url: the connection URL; options ``min_size`` and ``max_size``
            set the pool bounds (default 1 and 20).
        :return: a connection with an open pool.
        """
        return cls(PostgresConnectionFactory.create_pool(url))

    def server_info(self) -> Optional[psycopg.ConnectionInfo]:  # type: ignore[override]
        """Information about the server connection.

        :return: the ``psycopg.ConnectionInfo`` of a pooled connection, or
            ``None`` (with a warning logged) when no connection can be made.
        """
        try:
            with self._pool.connection() as conn:
                return conn.info
        except psycopg.OperationalError:
            logger.warning(
                "Could not retrieve PostgreSQL server info: "
                "there is a problem with the connection.",
                exc_info=True,
            )
            return None


class PostgresConnectionFactory(ConnectionFactory):
    """Creates :class:`PostgresConnection` objects from a ``pg://`` URL."""

    def __init__(self, url: Union[str, URL], klass: Optional[Any] = None) -> None:
        """
        :param url: the connection URL.
        :param klass: a connection class with a ``from_url`` class method, or
            its dotted import path; the default is :class:`PostgresConnection`.
        """
        ConnectionFactory.__init__(self, _as_url(url), klass)

    @staticmethod
    def create_pool(url: Union[str, URL]) -> ConnectionPool:
        """An open psycopg 3 connection pool for ``url``.

        :param url: the connection URL; options ``min_size`` and ``max_size``
            set the pool bounds (default 1 and 20).
        :return: the pool.
        """
        url_ = _as_url(url)
        query = dict(url_.query or {})
        return ConnectionPool(
            _conninfo(url_),
            open=True,
            name="fhirpath-pg",
            min_size=int(query.get("min_size", DEFAULT_MIN_SIZE)),
            max_size=int(query.get("max_size", DEFAULT_MAX_SIZE)),
        )

    def __call__(self) -> Any:
        """Create the connection.

        :return: an instance of ``klass`` (default :class:`PostgresConnection`).
        """
        klass: Any = self.klass if isinstance(self.klass, type) else PostgresConnection
        return klass.from_url(self.url)


def create(url: Union[str, URL], klass: Optional[Any] = None, **extra: Any) -> Any:
    """Connection for ``url`` (``create_connection("pg://...")``).

    :param url: the connection URL.
    :param klass: a connection class with a ``from_url`` class method; the
        default is :class:`PostgresConnection`.
    :return: the connection.
    """
    return PostgresConnectionFactory(url, klass)()
