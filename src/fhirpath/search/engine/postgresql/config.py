# _*_ coding: utf-8 _*_
"""Configuration objects of the PostgreSQL search backend.

See ``specs/002-postgres-search-dialect/data-model.md`` §1 (``TableRef``) and §8
(``PostgresSearchConfig``, ``BackfillReport``).
"""

import dataclasses
import re
import zoneinfo
from typing import Dict, Mapping, Optional, Tuple

from ...exceptions import ConfigurationError

__all__ = [
    "BackfillReport",
    "PathInfo",
    "PostgresSearchConfig",
    "SearchPathMap",
    "TableRef",
    "SUPPORTED_SERVER_VERSIONS",
]

# PostgreSQL server_version_num range supported by this backend: >= 18.7, < 19.0
SUPPORTED_SERVER_VERSIONS: Tuple[int, int] = (180007, 190000)

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,62}$")


def _check_identifier(value: str, what: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.match(value):
        raise ConfigurationError(
            f"{what} {value!r} is not a valid PostgreSQL identifier "
            "(letters, digits, '_' and '$'; at most 63 characters)"
        )
    return value


@dataclasses.dataclass(frozen=True)
class TableRef:
    """Where one resource type is stored (data-model §1).

    Columns set to ``None`` are not stored separately: their value lives in the
    JSON document. The defaults describe the fhirbase layout
    (``static/fhirbase/fhirbase-4.0.0.sql``).

    :param schema: schema of the table.
    :param table: table name.
    :param id_column: column holding the resource id (``_id``).
    :param document_column: ``jsonb`` column holding the resource.
    :param resource_type_column: column holding ``resourceType``, or ``None``.
    :param last_updated_column: ``timestamptz`` column holding
        ``meta.lastUpdated`` (``_lastUpdated``), or ``None``.
    :param version_column: column holding ``meta.versionId``, or ``None``.
    :param deleted_predicate: trusted SQL predicate (on alias ``r``) excluding
        deleted rows, or ``None``. It is configuration, never user input.
    """

    schema: str
    table: str
    id_column: str = "id"
    document_column: str = "resource"
    resource_type_column: Optional[str] = "resource_type"
    last_updated_column: Optional[str] = "ts"
    version_column: Optional[str] = "txid"
    deleted_predicate: Optional[str] = "r.status <> 'deleted'"

    def __post_init__(self) -> None:
        _check_identifier(self.schema, "schema")
        _check_identifier(self.table, "table")
        for name in (
            "id_column",
            "document_column",
            "resource_type_column",
            "last_updated_column",
            "version_column",
        ):
            value = getattr(self, name)
            if value is not None:
                _check_identifier(value, name)

    @classmethod
    def fhirbase(cls, resource_type: str, schema: str = "public") -> "TableRef":
        """``TableRef`` of a fhirbase table: ``lower(resource_type)``."""
        return cls(schema=schema, table=resource_type.lower())

    def derived_table(self, kind: str) -> str:
        """Name of the derived-value table of ``kind`` (``date``/``string``)."""
        if kind not in ("date", "string"):
            raise ValueError(f"unknown derived table kind {kind!r}")
        return f"{self.table}__{kind}"


@dataclasses.dataclass(frozen=True)
class PostgresSearchConfig:
    """Settings of the PostgreSQL search backend (data-model §8).

    :param schema: default schema of fhirbase-style tables.
    :param table_map: explicit ``TableRef`` per resource type; other types use
        :meth:`TableRef.fhirbase` in ``schema``.
    :param default_zone: IANA time zone for dates without a zone (FHIR: "the
        server's local time zone"), used at write and at search time.
    :param max_result_window: maximum ``offset + count`` a search may page to.
    :param statement_timeout: PostgreSQL ``statement_timeout`` per search.
    :param extra_paths: additional element paths (``{"Patient": ("Patient.x",)}``)
        to derive date/string values for, beyond those reachable from
        SearchParameters.
    :param exclude_deleted: apply ``TableRef.deleted_predicate``.
    :param resource_types: types searched when a query names none (searches
        across all resource types); defaults to the ``table_map`` keys.
    """

    schema: str = "public"
    table_map: Mapping[str, TableRef] = dataclasses.field(default_factory=dict)
    default_zone: str = "UTC"
    max_result_window: int = 10_000
    statement_timeout: str = "30s"
    extra_paths: Mapping[str, Tuple[str, ...]] = dataclasses.field(default_factory=dict)
    exclude_deleted: bool = True
    resource_types: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _check_identifier(self.schema, "schema")
        try:
            zoneinfo.ZoneInfo(self.default_zone)
        except zoneinfo.ZoneInfoNotFoundError, ValueError:
            raise ConfigurationError(
                f"default_zone {self.default_zone!r} is not a known IANA time zone"
            ) from None
        if not isinstance(self.max_result_window, int) or self.max_result_window <= 0:
            raise ConfigurationError(
                f"max_result_window must be a positive integer, "
                f"got {self.max_result_window!r}"
            )
        if not re.match(r"^\d+(ms|s|min|h)?$", str(self.statement_timeout)):
            raise ConfigurationError(
                f"statement_timeout {self.statement_timeout!r} must look like "
                "'30s', '500ms', '2min' or a number of milliseconds"
            )

    def table(self, resource_type: str) -> TableRef:
        """``TableRef`` of ``resource_type``."""
        ref = self.table_map.get(resource_type)
        if ref is not None:
            return ref
        return TableRef.fhirbase(resource_type, self.schema)

    @property
    def zone(self) -> zoneinfo.ZoneInfo:
        """``default_zone`` as a ``ZoneInfo``."""
        return zoneinfo.ZoneInfo(self.default_zone)


@dataclasses.dataclass(frozen=True)
class PathInfo:
    """One registered element path (data-model §4).

    :param path: FHIR element path, e.g. ``Patient.name.family``.
    :param kind: ``date`` or ``string``.
    :param segments: ``(name, multiple)`` per segment after the resource type.
    """

    path: str
    kind: str
    segments: Tuple[Tuple[str, bool], ...]

    @property
    def repeating_depth(self) -> int:
        """Number of repeating segments (length of ``ord`` in derived rows)."""
        return sum(1 for _, multiple in self.segments if multiple)


# registered paths of one resource type, by element path
SearchPathMap = Dict[str, PathInfo]


@dataclasses.dataclass
class BackfillReport:
    """Result of ``backfill()`` for one table (data-model §8)."""

    resource_type: str
    rows: int = 0
    date_rows: int = 0
    string_rows: int = 0
    unparseable_dates: int = 0
    seconds: float = 0.0
