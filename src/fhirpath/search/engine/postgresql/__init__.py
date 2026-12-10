# _*_ coding: utf-8 _*_
"""PostgreSQL search engines (sync and asyncio).

Usage::

    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.connectors import create_connection
    from fhirpath.search.engine.postgresql import create_engine, setup

    conn = create_connection("postgresql://user@host/fhir_db")
    setup(conn, FHIR_VERSION.R4, resource_types=["Patient", "Observation"])
    engine = create_engine(conn, FHIR_VERSION.R4)

The engine compiles FQL queries with :class:`PostgresDialect`, runs them through a
``postgresql://`` connection and returns the same :class:`EngineResult` structure
as the Elasticsearch engine. Requires ``fhirpath[postgresql]``.
"""

import logging
from typing import Any, Dict, List, Optional, Sequence

from zope.interface import implementer

from fhirpath.enums import FHIR_VERSION, EngineQueryType, TotalMode

from ...connectors.factory.postgresql import (
    AsyncPostgresConnection,
    PostgresConnection,
)
from ...dialects.postgres import CompiledQuery, PostgresDialect
from ...interfaces import IEngine
from ...utils import BundleWrapper
from .._projection import extract_values, filter_elements
from ..base import (
    Engine,
    EngineResult,
    EngineResultBody,
    EngineResultHeader,
    EngineResultRow,
)
from .config import PostgresSearchConfig, SearchPathMap, TableRef
from .paths import build_search_path_map
from .schema import (
    SetupReport,
    async_backfill,
    async_setup,
    async_teardown,
    backfill,
    generate_setup_sql,
    setup,
    teardown,
)

__all__ = [
    "AsyncPostgresEngine",
    "PostgresEngine",
    "PostgresEngineBase",
    "PostgresSearchConfig",
    "SetupReport",
    "TableRef",
    "async_backfill",
    "async_setup",
    "async_teardown",
    "backfill",
    "create_engine",
    "generate_setup_sql",
    "setup",
    "teardown",
]

_unused_logger = logging.getLogger("fhirpath.engine.postgresql")


@implementer(IEngine)
class PostgresEngineBase(Engine):
    """Shared behaviour of the sync and async PostgreSQL engines.

    :param fhir_release: FHIR release of the stored resources.
    :param conn_factory: ``engine -> connection`` (as for the ES engine).
    :param dialect_factory: ``engine -> PostgresDialect``.
    :param config: backend settings; defaults to fhirbase tables in ``public``.
    """

    def __init__(
        self,
        fhir_release: FHIR_VERSION,
        conn_factory: Any,
        dialect_factory: Any = None,
        config: Optional[PostgresSearchConfig] = None,
    ) -> None:
        self.config = config or PostgresSearchConfig()
        self._mappings: Dict[str, SearchPathMap] = {}
        Engine.__init__(
            self,
            fhir_release,
            conn_factory,
            dialect_factory or (lambda engine: PostgresDialect()),
        )
        self.connection.statement_timeout = self.config.statement_timeout

    def get_table(self, resource_type: str) -> TableRef:
        """Table of ``resource_type``."""
        return self.config.table(resource_type)

    def get_mapping(self, resource_type: str) -> SearchPathMap:
        """Registered date/string paths of ``resource_type`` (cached); must match
        what :func:`setup` installed with the same configuration."""
        mapping = self._mappings.get(resource_type)
        if mapping is None:
            mapping = build_search_path_map(
                resource_type, self.fhir_release, self.config
            )
            self._mappings[resource_type] = mapping
        return mapping

    def all_resource_types(self) -> List[str]:
        """Types searched when a query names none (``Resource``): configure them
        with ``PostgresSearchConfig.resource_types`` (or ``table_map``)."""
        return list(self.config.resource_types) or sorted(self.config.table_map)

    def build_security_query(self, query: Any) -> Any:
        """Hook to restrict ``query`` (same contract as the ES engine)."""
        return query

    def current_url(self) -> Any:
        """Complete URL of the current request (``yarl.URL``); override in the
        application, as for the Elasticsearch engine."""
        raise NotImplementedError

    def initial_bundle_data(self) -> Dict[str, Any]:
        """Can be overridden in sub class."""
        return BundleWrapper.init_data()

    def wrapped_with_bundle(
        self, result: EngineResult, includes: Optional[List[Any]] = None, as_json=False
    ) -> Any:
        """``searchset`` Bundle of ``result`` and ``includes``."""
        url = self.current_url()
        wrapper = BundleWrapper(
            self,
            result,
            includes or [],
            url,
            "searchset",
            init_data=self.initial_bundle_data(),
        )
        return wrapper(as_json=as_json)

    def _compile(self, query: Any, unrestricted: bool) -> CompiledQuery:
        query_copy = query.clone()
        if unrestricted is False:
            self.build_security_query(query_copy)
        return self.dialect.compile(
            query_copy,
            get_table=self.get_table,
            get_mapping=self.get_mapping,
            config=self.config,
            all_resource_types=self.all_resource_types(),
        )

    @staticmethod
    def _selects(query: Any) -> List[str]:
        """FQL ``select()`` paths relative to the resource root."""
        paths = []
        for element_path in query.get_select():
            if element_path.star:
                return []
            raw = element_path._raw
            paths.append(raw.split(".", 1)[1] if "." in raw else raw)
        return paths

    @staticmethod
    def _elements(query: Any) -> List[str]:
        elements = list(query.get_element())
        if not elements or any(el.star for el in elements):
            return []
        return [str(el._raw).split(".", 1)[1] for el in elements if "." in el._raw]

    def _result(
        self, query: Any, rows: Sequence[Sequence[Any]], total: Optional[int]
    ) -> EngineResult:
        result = EngineResult(
            header=EngineResultHeader(total=total), body=EngineResultBody()
        )
        selects = self._selects(query)
        elements = self._elements(query)
        for row in rows:
            document = row[0]
            out = EngineResultRow()
            if selects:
                out.extend(extract_values(document, selects))
            elif elements:
                out.append(filter_elements(document, elements))
            else:
                out.append(document)
            result.body.add(out)
        if selects:
            result.header.selects = [str(el._raw) for el in query.get_select()]
        return result

    @staticmethod
    def _needs_count(compiled: CompiledQuery, rows: Sequence[Any]) -> bool:
        """An exact total is free when the first page is not full."""
        if compiled.limit is None:
            return False
        return not (compiled.offset == 0 and len(rows) < compiled.limit)


class PostgresEngine(PostgresEngineBase):
    """Synchronous PostgreSQL search engine."""

    connection: PostgresConnection

    def execute(
        self,
        query: Any,
        unrestricted: bool = False,
        query_type: EngineQueryType = EngineQueryType.DML,
    ) -> EngineResult:
        """Run ``query``; ``EngineQueryType.COUNT`` returns only the total."""
        compiled = self._compile(query, unrestricted)
        if query_type == EngineQueryType.COUNT:
            result = EngineResult(
                header=EngineResultHeader(total=self.connection.count(compiled)),
                body=EngineResultBody(),
            )
        elif query_type == EngineQueryType.DML:
            if compiled.limit is None:
                rows: Sequence[Any] = list(self.connection.stream(compiled))
            else:
                rows = self.connection.fetch(compiled)
            mode = query.get_total()
            if mode is TotalMode.NONE:
                total: Optional[int] = None
            elif mode is TotalMode.ESTIMATE:
                total = self.connection.estimate(compiled)
            elif self._needs_count(compiled, rows):
                total = self.connection.count(compiled)
            else:
                total = len(rows)
            result = self._result(query, rows, total)
        else:
            raise NotImplementedError(f"query type {query_type} is not supported")
        result.header.raw_query = self.connection.finalize_search_params(
            compiled, query_type
        )
        return result


class AsyncPostgresEngine(PostgresEngineBase):
    """asyncio PostgreSQL search engine."""

    connection: AsyncPostgresConnection

    @classmethod
    def is_async(cls) -> bool:
        """Whether this engine must be awaited.

        :return: always ``True``: :meth:`execute` is a coroutine.
        """
        return True

    async def execute(
        self,
        query: Any,
        unrestricted: bool = False,
        query_type: EngineQueryType = EngineQueryType.DML,
    ) -> EngineResult:
        """Run ``query``; ``EngineQueryType.COUNT`` returns only the total."""
        compiled = self._compile(query, unrestricted)
        if query_type == EngineQueryType.COUNT:
            result = EngineResult(
                header=EngineResultHeader(total=await self.connection.count(compiled)),
                body=EngineResultBody(),
            )
        elif query_type == EngineQueryType.DML:
            if compiled.limit is None:
                rows: Sequence[Any] = [
                    row async for row in self.connection.stream(compiled)
                ]
            else:
                rows = await self.connection.fetch(compiled)
            mode = query.get_total()
            if mode is TotalMode.NONE:
                total: Optional[int] = None
            elif mode is TotalMode.ESTIMATE:
                total = await self.connection.estimate(compiled)
            elif self._needs_count(compiled, rows):
                total = await self.connection.count(compiled)
            else:
                total = len(rows)
            result = self._result(query, rows, total)
        else:
            raise NotImplementedError(f"query type {query_type} is not supported")
        result.header.raw_query = self.connection.finalize_search_params(
            compiled, query_type
        )
        return result


def create_engine(
    conn: Any,
    fhir_release: FHIR_VERSION = FHIR_VERSION.R4,
    config: Optional[PostgresSearchConfig] = None,
) -> PostgresEngineBase:
    """Sync or async engine matching ``conn``."""
    klass = AsyncPostgresEngine if conn.__class__.is_async() else PostgresEngine
    return klass(fhir_release, lambda engine: conn, None, config)
