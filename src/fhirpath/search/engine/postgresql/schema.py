# _*_ coding: utf-8 _*_
"""Database setup of the PostgreSQL search backend.

``setup()`` installs, per resource type, the derived-value tables, the indexes and
the triggers that keep derived values in sync with every write
(contracts/database-schema.md, data-model.md §2–§7). ``backfill()`` derives values
for rows stored before the setup, ``teardown()`` removes everything it created;
resource tables keep their columns and data.

All identifiers come from :class:`TableRef` (validated) and all literals from the
path registry and configuration, composed with :mod:`psycopg.sql`; no search input
ever reaches this module.
"""

import dataclasses
import hashlib
import json
import logging
import re
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence

from psycopg import errors as pg_errors
from psycopg import sql

from fhirpath.enums import FHIR_VERSION

from ...exceptions import ConfigurationError
from .config import (
    SUPPORTED_SERVER_VERSIONS,
    BackfillReport,
    PathInfo,
    PostgresSearchConfig,
    SearchPathMap,
    TableRef,
)
from .paths import SETUP_VERSION, build_search_path_map

__all__ = [
    "SetupReport",
    "async_backfill",
    "async_setup",
    "async_teardown",
    "backfill",
    "check_server",
    "generate_setup_sql",
    "setup",
    "teardown",
]

_unused_logger = logging.getLogger("fhirpath.engine.postgresql.schema")

FOLDED_MAX_CHARS = 1024  # data-model §3: folded part of skey truncated (characters)
RESOURCE_TYPE = re.compile(r"^[A-Z][A-Za-z]{1,63}$")
SEP = "\x1f"  # unit separator between path and folded value in skey

# --- shared functions (data-model §6) -------------------------------------------

FUNCTIONS_SQL = r"""
CREATE OR REPLACE FUNCTION {schema}.fhirpath_fold(t text) RETURNS text
  LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
  -- IMMUTABLE wrapper around STABLE unaccent(): the dictionary is fixed by name;
  -- REINDEX the derived string indexes if its rules change (docs: postgresql.rst)
  AS $fold$ SELECT casefold({unaccent_schema}.unaccent(
                     '{unaccent_schema}.unaccent'::regdictionary,
                     normalize($1, NFC)) COLLATE pg_unicode_fast) $fold$;

CREATE OR REPLACE FUNCTION {schema}.fhirpath_like_escape(t text) RETURNS text
  LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
  AS $esc$ SELECT replace(replace(replace($1, '\', '\\'), '%', '\%'), '_', '\_') $esc$;

CREATE OR REPLACE FUNCTION {schema}.fhirpath_date_span(v text, zone text)
  RETURNS tstzrange LANGUAGE plpgsql STABLE PARALLEL SAFE AS $span$
-- FHIR date/dateTime/instant -> half-open range implied by its precision
-- (https://hl7.org/fhir/R4/search.html#date). Values without a zone are read in
-- ``zone``. Unparseable values: WARNING and NULL (the write never fails).
DECLARE
  m text[];
  lo timestamp;
  lo_tz timestamptz;
  step interval;
BEGIN
  IF v IS NULL THEN
    RETURN NULL;
  END IF;
  m := regexp_match(v, '^(\d{4})(?:-(\d{2})(?:-(\d{2})'
                       '(?:T(\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?'
                       '(Z|[+-]\d{2}:\d{2})?)?)?)?$');
  IF m IS NULL THEN
    RAISE WARNING 'fhirpath: unparseable FHIR date %', v;
    RETURN NULL;
  END IF;
  BEGIN
    IF m[4] IS NULL THEN
      lo := make_timestamp(m[1]::int, coalesce(m[2], '01')::int,
                           coalesce(m[3], '01')::int, 0, 0, 0);
      step := CASE WHEN m[2] IS NULL THEN interval '1 year'
                   WHEN m[3] IS NULL THEN interval '1 month'
                   ELSE interval '1 day' END;
      -- calendar arithmetic on local time, then into the zone
      RETURN tstzrange(lo AT TIME ZONE zone, (lo + step) AT TIME ZONE zone, '[)');
    END IF;
    step := CASE WHEN m[6] IS NULL THEN interval '1 minute'
                 WHEN m[7] IS NULL THEN interval '1 second'
                 ELSE make_interval(secs => power(10, -least(length(m[7]) - 1, 6))) END;
    IF m[8] IS NOT NULL THEN
      lo_tz := v::timestamptz;   -- explicit offset: independent of the session zone
    ELSE
      lo := make_timestamp(m[1]::int, m[2]::int, m[3]::int, m[4]::int, m[5]::int,
                           coalesce(m[6], '0')::double precision
                             + coalesce(m[7], '0')::double precision);
      lo_tz := lo AT TIME ZONE zone;
    END IF;
    RETURN tstzrange(lo_tz, lo_tz + step, '[)');
  EXCEPTION WHEN datetime_field_overflow OR invalid_datetime_format
                 OR invalid_parameter_value OR data_exception THEN
    RAISE WARNING 'fhirpath: invalid FHIR date %', v;
    RETURN NULL;
  END;
END
$span$;
"""

STATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS {schema}.fhirpath_setup (
  resource_type text PRIMARY KEY,
  setup_version int NOT NULL,
  config_hash text NOT NULL,
  default_zone text NOT NULL,
  backfilled_at timestamptz
);
CREATE TABLE IF NOT EXISTS {schema}.fhirpath_search_path (
  resource_type text NOT NULL,
  path text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('date', 'string')),
  segments jsonb NOT NULL,
  fhir_release text NOT NULL,
  setup_version int NOT NULL,
  PRIMARY KEY (resource_type, path)
);
"""


@dataclasses.dataclass
class SetupReport:
    """What ``setup()`` did."""

    server_version_num: int = 0
    changed: List[str] = dataclasses.field(default_factory=list)
    unchanged: List[str] = dataclasses.field(default_factory=list)
    needs_backfill: List[str] = dataclasses.field(default_factory=list)

    @property
    def no_changes(self) -> bool:
        """True when every requested type was already set up identically."""
        return not self.changed


# --- naming helpers ---------------------------------------------------------------


def _object_name(table: TableRef, suffix: str) -> str:
    """Object name ``<table>__<suffix>`` within the 63-byte identifier limit."""
    name = f"{table.table}__{suffix}"
    if len(name.encode()) <= 63:
        return name
    digest = hashlib.sha1(name.encode()).hexdigest()[:8]
    return f"{name[: 63 - 9]}_{digest}"


def _ident(table: TableRef, name: str) -> sql.Identifier:
    return sql.Identifier(table.schema, name)


def config_hash(
    resource_type: str,
    paths: SearchPathMap,
    table: TableRef,
    config: PostgresSearchConfig,
    fhir_release: FHIR_VERSION,
) -> str:
    """Hash of everything that shapes the derived values of one type."""
    payload = {
        "version": SETUP_VERSION,
        "release": fhir_release.name,
        "zone": config.default_zone,
        "table": dataclasses.asdict(table),
        "paths": [
            [p.path, p.kind, [list(s) for s in p.segments]] for p in paths.values()
        ],
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()


# --- extraction SQL -----------------------------------------------------------------


def _candidates(info: PathInfo, doc: sql.Composable) -> sql.Composed:
    """``SELECT path, ord, raw`` for every string value at ``info.path`` in
    ``doc``; one ``jsonb_array_elements ... WITH ORDINALITY`` per repeating
    segment (data-model §2 ``ord``)."""
    current: sql.Composable = doc
    joins: List[sql.Composable] = []
    ords: List[sql.Composable] = []
    for index, (name, multiple) in enumerate(info.segments):
        value = sql.SQL("({} -> {})").format(current, sql.Literal(name))
        if multiple:
            alias = sql.Identifier(f"e{index}")
            joins.append(
                sql.SQL(
                    "CROSS JOIN LATERAL jsonb_array_elements("
                    "CASE WHEN jsonb_typeof({value}) = 'array' THEN {value} "
                    "ELSE '[]'::jsonb END) WITH ORDINALITY AS {alias}(v, n)"
                ).format(value=value, alias=alias)
            )
            current = sql.SQL("{}.v").format(alias)
            ords.append(sql.SQL("({}.n::int - 1)").format(alias))
        else:
            current = value
    ord_expr = (
        sql.SQL("ARRAY[{}]::int[]").format(sql.SQL(", ").join(ords))
        if ords
        else sql.SQL("'{}'::int[]")
    )
    return sql.SQL(
        "SELECT {path} AS path, {ord} AS ord, ({cur} #>> '{{}}') AS raw "
        "FROM (SELECT 1) AS base {joins} WHERE jsonb_typeof({cur}) = 'string'"
    ).format(
        path=sql.Literal(info.path),
        ord=ord_expr,
        cur=current,
        joins=sql.SQL(" ").join(joins),
    )


def _derive_function(
    resource_type: str,
    table: TableRef,
    paths: SearchPathMap,
    config: PostgresSearchConfig,
) -> sql.Composed:
    """``<table>__fhirpath_derive(p_id, p_doc) RETURNS int``: replace the derived
    rows of one resource; returns the number of unparseable date values."""
    schema = table.schema
    date_table = _ident(table, table.derived_table("date"))
    string_table = _ident(table, table.derived_table("string"))
    doc = sql.SQL("p_doc")
    date_paths = [p for p in paths.values() if p.kind == "date"]
    string_paths = [p for p in paths.values() if p.kind == "string"]

    body: List[sql.Composable] = [
        sql.SQL("DELETE FROM {} WHERE resource_id = p_id;").format(date_table),
        sql.SQL("DELETE FROM {} WHERE resource_id = p_id;").format(string_table),
        sql.SQL("IF p_doc IS NULL THEN RETURN 0; END IF;"),
    ]
    if date_paths:
        body.append(
            sql.SQL(
                "WITH c AS MATERIALIZED ("
                "SELECT x.path, x.ord, {span}(x.raw, {zone}) AS span "
                "FROM ({candidates}) AS x), "
                "ins AS (INSERT INTO {date_table} (resource_id, path, ord, span) "
                "SELECT p_id, c.path, c.ord, c.span FROM c WHERE c.span IS NOT NULL) "
                "SELECT count(*) INTO bad FROM c WHERE c.span IS NULL;"
            ).format(
                span=sql.Identifier(schema, "fhirpath_date_span"),
                zone=sql.Literal(config.default_zone),
                candidates=sql.SQL(" UNION ALL ").join(
                    _candidates(p, doc) for p in date_paths
                ),
                date_table=date_table,
            )
        )
    if string_paths:
        body.append(
            sql.SQL(
                "INSERT INTO {string_table} (resource_id, path, ord, value, skey) "
                "SELECT p_id, x.path, x.ord, x.raw, "
                "x.path || {sep} || left({fold}(x.raw), {limit}) "
                "FROM ({candidates}) AS x;"
            ).format(
                string_table=string_table,
                sep=sql.Literal(SEP),
                fold=sql.Identifier(schema, "fhirpath_fold"),
                limit=sql.Literal(FOLDED_MAX_CHARS),
                candidates=sql.SQL(" UNION ALL ").join(
                    _candidates(p, doc) for p in string_paths
                ),
            )
        )
    body.append(sql.SQL("RETURN bad;"))

    return sql.SQL(
        "CREATE OR REPLACE FUNCTION {fn}(p_id text, p_doc jsonb) RETURNS int "
        "LANGUAGE plpgsql VOLATILE AS $derive$\n"
        "-- generated by fhirpath for {rtype}; do not edit\n"
        "DECLARE bad int := 0;\nBEGIN\n{body}\nEND\n$derive$;"
    ).format(
        fn=_ident(table, _object_name(table, "fhirpath_derive")),
        rtype=sql.SQL(resource_type),
        body=sql.SQL("\n").join(body),
    )


def _trigger_functions(table: TableRef) -> List[sql.Composed]:
    derive = _ident(table, _object_name(table, "fhirpath_derive"))
    sync_fn = _ident(table, _object_name(table, "fhirpath_sync"))
    trunc_fn = _ident(table, _object_name(table, "fhirpath_truncate"))
    id_col = sql.Identifier(table.id_column)
    doc_col = sql.Identifier(table.document_column)
    return [
        sql.SQL(
            "CREATE OR REPLACE FUNCTION {sync_fn}() RETURNS trigger "
            "LANGUAGE plpgsql AS $sync$\nBEGIN\n"
            "  IF TG_OP = 'DELETE' THEN\n"
            "    PERFORM {derive}(OLD.{id}, NULL);\n"
            "  ELSE\n"
            "    IF TG_OP = 'UPDATE' AND OLD.{id} IS DISTINCT FROM NEW.{id} THEN\n"
            "      PERFORM {derive}(OLD.{id}, NULL);\n"
            "    END IF;\n"
            "    PERFORM {derive}(NEW.{id}, NEW.{doc});\n"
            "  END IF;\n"
            "  RETURN NULL;\nEND\n$sync$;"
        ).format(sync_fn=sync_fn, derive=derive, id=id_col, doc=doc_col),
        sql.SQL(
            "CREATE OR REPLACE FUNCTION {trunc_fn}() RETURNS trigger "
            "LANGUAGE plpgsql AS $trunc$\nBEGIN\n"
            "  TRUNCATE {date_table}, {string_table};\n"
            "  RETURN NULL;\nEND\n$trunc$;"
        ).format(
            trunc_fn=trunc_fn,
            date_table=_ident(table, table.derived_table("date")),
            string_table=_ident(table, table.derived_table("string")),
        ),
    ]


def _type_statements(
    resource_type: str,
    table: TableRef,
    paths: SearchPathMap,
    config: PostgresSearchConfig,
    fhir_release: FHIR_VERSION,
) -> List[sql.Composable]:
    """All DDL of one resource type, in execution order."""
    resource_table = sql.Identifier(table.schema, table.table)
    date_table = _ident(table, table.derived_table("date"))
    string_table = _ident(table, table.derived_table("string"))
    statements: List[sql.Composable] = [
        sql.SQL(
            "CREATE TABLE IF NOT EXISTS {} (resource_id text NOT NULL, "
            "path text NOT NULL, ord int[] NOT NULL, span tstzrange NOT NULL "
            "CHECK (NOT isempty(span)))"
        ).format(date_table),
        sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} USING gist (path, span)").format(
            sql.Identifier(_object_name(table, "date_path_span")), date_table
        ),
        sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} (resource_id)").format(
            sql.Identifier(_object_name(table, "date_rid")), date_table
        ),
        sql.SQL(
            "CREATE TABLE IF NOT EXISTS {} (resource_id text NOT NULL, "
            "path text NOT NULL, ord int[] NOT NULL, value text NOT NULL, "
            "skey text NOT NULL)"
        ).format(string_table),
        sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} USING spgist (skey)").format(
            sql.Identifier(_object_name(table, "string_skey_spg")), string_table
        ),
        sql.SQL(
            "CREATE INDEX IF NOT EXISTS {} ON {} USING gin (skey gin_trgm_ops)"
        ).format(sql.Identifier(_object_name(table, "string_skey_trgm")), string_table),
        sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} (resource_id)").format(
            sql.Identifier(_object_name(table, "string_rid")), string_table
        ),
        # indexes on the (unmodified) resource table
        sql.SQL(
            "CREATE INDEX IF NOT EXISTS {} ON {} USING gin ({} jsonb_path_ops)"
        ).format(
            sql.Identifier(_object_name(table, "fhirpath_doc")),
            resource_table,
            sql.Identifier(table.document_column),
        ),
    ]
    if table.last_updated_column:
        statements.append(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} ({}, {})").format(
                sql.Identifier(_object_name(table, "fhirpath_ts")),
                resource_table,
                sql.Identifier(table.last_updated_column),
                sql.Identifier(table.id_column),
            )
        )
    statements.append(_derive_function(resource_type, table, paths, config))
    statements.extend(_trigger_functions(table))
    statements.extend(
        [
            sql.SQL(
                "CREATE OR REPLACE TRIGGER {trg} AFTER INSERT OR UPDATE OF {doc}, {id} "
                "OR DELETE ON {tbl} FOR EACH ROW EXECUTE FUNCTION {fn}()"
            ).format(
                trg=sql.Identifier(_object_name(table, "fhirpath_sync")),
                doc=sql.Identifier(table.document_column),
                id=sql.Identifier(table.id_column),
                tbl=resource_table,
                fn=_ident(table, _object_name(table, "fhirpath_sync")),
            ),
            sql.SQL(
                "CREATE OR REPLACE TRIGGER {trg} AFTER TRUNCATE ON {tbl} "
                "FOR EACH STATEMENT EXECUTE FUNCTION {fn}()"
            ).format(
                trg=sql.Identifier(_object_name(table, "fhirpath_truncate")),
                tbl=resource_table,
                fn=_ident(table, _object_name(table, "fhirpath_truncate")),
            ),
            sql.SQL("DELETE FROM {} WHERE resource_type = {}").format(
                sql.Identifier(config.schema, "fhirpath_search_path"),
                sql.Literal(resource_type),
            ),
        ]
    )
    for info in paths.values():
        statements.append(
            sql.SQL(
                "INSERT INTO {} (resource_type, path, kind, segments, fhir_release, "
                "setup_version) VALUES ({}, {}, {}, {}::jsonb, {}, {})"
            ).format(
                sql.Identifier(config.schema, "fhirpath_search_path"),
                sql.Literal(resource_type),
                sql.Literal(info.path),
                sql.Literal(info.kind),
                sql.Literal(
                    json.dumps([{"name": n, "multiple": m} for n, m in info.segments])
                ),
                sql.Literal(fhir_release.name),
                sql.Literal(SETUP_VERSION),
            )
        )
    statements.append(
        sql.SQL(
            "INSERT INTO {} (resource_type, setup_version, config_hash, default_zone, "
            "backfilled_at) VALUES ({}, {}, {}, {}, NULL) "
            "ON CONFLICT (resource_type) DO UPDATE SET "
            "setup_version = EXCLUDED.setup_version, "
            "config_hash = EXCLUDED.config_hash, "
            "default_zone = EXCLUDED.default_zone, backfilled_at = NULL"
        ).format(
            sql.Identifier(config.schema, "fhirpath_setup"),
            sql.Literal(resource_type),
            sql.Literal(SETUP_VERSION),
            sql.Literal(config_hash(resource_type, paths, table, config, fhir_release)),
            sql.Literal(config.default_zone),
        )
    )
    return statements


def _shared_statements(config: PostgresSearchConfig) -> List[sql.Composable]:
    schema = sql.Identifier(config.schema)
    return [
        sql.SQL("CREATE EXTENSION IF NOT EXISTS unaccent"),
        sql.SQL("CREATE EXTENSION IF NOT EXISTS pg_trgm"),
        sql.SQL("CREATE EXTENSION IF NOT EXISTS btree_gist"),
        sql.SQL(STATE_TABLES_SQL.replace("{schema}", "{s}")).format(s=schema),
    ]


def _functions_statement(
    config: PostgresSearchConfig, unaccent_schema: str
) -> sql.Composed:
    text = (
        FUNCTIONS_SQL.replace("{", "{{")
        .replace("}", "}}")
        .replace("{{schema}}", "{schema}")
        .replace("{{unaccent_schema}}", "{unaccent_schema}")
    )
    # the regdictionary literal needs the bare schema name inside quotes
    text = text.replace("'{unaccent_schema}.unaccent'", "{dictionary}")
    return sql.SQL(text).format(
        schema=sql.Identifier(config.schema),
        unaccent_schema=sql.Identifier(unaccent_schema),
        dictionary=sql.Literal(f"{unaccent_schema}.unaccent"),
    )


def _resource_types(
    resource_types: Optional[Sequence[str]], config: PostgresSearchConfig
) -> List[str]:
    if resource_types:
        types = list(resource_types)
    elif config.table_map:
        types = sorted(config.table_map)
    else:
        types = []
    for resource_type in types:
        if not RESOURCE_TYPE.match(resource_type):
            raise ConfigurationError(f"{resource_type!r} is not a FHIR resource type")
    if types:
        return types
    raise ConfigurationError(
        "setup needs resource_types (or PostgresSearchConfig.table_map) to know "
        "which resource tables to index"
    )


def generate_setup_sql(
    fhir_release: FHIR_VERSION,
    config: Optional[PostgresSearchConfig] = None,
    resource_types: Optional[Sequence[str]] = None,
    unaccent_schema: str = "public",
) -> str:
    """The complete setup script, for review or migration tooling.

    :param unaccent_schema: schema where the ``unaccent`` extension lives.
    """
    config = config or PostgresSearchConfig()
    fhir_release = FHIR_VERSION.normalize(fhir_release)
    statements: List[sql.Composable] = _shared_statements(config)
    statements.append(_functions_statement(config, unaccent_schema))
    for resource_type in _resource_types(resource_types, config):
        table = config.table(resource_type)
        paths = build_search_path_map(resource_type, fhir_release, config)
        statements.extend(
            _type_statements(resource_type, table, paths, config, fhir_release)
        )
    return ";\n\n".join(s.as_string() for s in statements) + ";\n"


# --- execution ------------------------------------------------------------------------


def check_server(version_num: int, encoding: str) -> None:
    """Raise ``ConfigurationError`` outside PostgreSQL >= 18.7, < 19.0 or for a
    non-UTF8 database (``pg_unicode_fast`` folding needs UTF8)."""
    low, high = SUPPORTED_SERVER_VERSIONS
    if not low <= version_num < high:
        major, minor = divmod(version_num, 10000)
        raise ConfigurationError(
            f"PostgreSQL {major}.{minor} (server_version_num={version_num}) is not "
            "supported; the search backend needs PostgreSQL >= 18.7 and < 19.0"
        )
    if encoding.upper() not in ("UTF8", "UTF-8"):
        raise ConfigurationError(
            f"database encoding {encoding} is not supported; the search backend "
            "needs a UTF8 database"
        )


_SERVER_INFO_SQL = (
    "SELECT current_setting('server_version_num')::int, "
    "pg_encoding_to_char(encoding) FROM pg_database "
    "WHERE datname = current_database()"
)
_UNACCENT_SCHEMA_SQL = (
    "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n "
    "ON n.oid = e.extnamespace WHERE e.extname = 'unaccent'"
)


def _plan(
    config: PostgresSearchConfig,
    fhir_release: FHIR_VERSION,
    resource_types: Sequence[str],
    existing: Dict[str, Any],
    report: SetupReport,
) -> Dict[str, List[sql.Composable]]:
    """DDL per resource type that needs (re)installation."""
    plan: Dict[str, List[sql.Composable]] = {}
    for resource_type in resource_types:
        table = config.table(resource_type)
        paths = build_search_path_map(resource_type, fhir_release, config)
        wanted = config_hash(resource_type, paths, table, config, fhir_release)
        if existing.get(resource_type) == wanted:
            report.unchanged.append(resource_type)
            continue
        statements: List[sql.Composable] = []
        if resource_type in existing:
            # registered paths or zone changed: rebuild derived rows from scratch
            statements.extend(
                sql.SQL("DROP TABLE IF EXISTS {}").format(
                    _ident(table, table.derived_table(kind))
                )
                for kind in ("date", "string")
            )
        statements.extend(
            _type_statements(resource_type, table, paths, config, fhir_release)
        )
        plan[resource_type] = statements
        report.changed.append(resource_type)
        report.needs_backfill.append(resource_type)
    return plan


def _existing_hashes_sql(config: PostgresSearchConfig) -> sql.Composed:
    return sql.SQL("SELECT resource_type, config_hash FROM {} ").format(
        sql.Identifier(config.schema, "fhirpath_setup")
    )


def _privilege_error(exc: Exception) -> ConfigurationError:
    return ConfigurationError(
        "setup could not create its database objects "
        f"({exc.__class__.__name__}: {exc}); the role needs CREATE on the "
        "database/schema (extensions unaccent, pg_trgm, btree_gist are trusted) "
        "and ownership of the resource tables"
    )


def setup(
    connection: Any,
    fhir_release: FHIR_VERSION,
    config: Optional[PostgresSearchConfig] = None,
    resource_types: Optional[Sequence[str]] = None,
) -> SetupReport:
    """Install (or update) the search setup; idempotent (FR-015, FR-015a).

    :param connection: a :class:`PostgresConnection`.
    :raises ConfigurationError: unsupported server/encoding, missing privilege.
    """
    config = config or PostgresSearchConfig()
    fhir_release = FHIR_VERSION.normalize(fhir_release)
    types = _resource_types(resource_types, config)
    report = SetupReport()
    try:
        with connection.get_cursor(commit=True) as cursor:
            cursor.execute(_SERVER_INFO_SQL)
            version_num, encoding = cursor.fetchone()
            check_server(version_num, encoding)
            report.server_version_num = version_num
            for statement in _shared_statements(config):
                cursor.execute(statement)
            cursor.execute(_UNACCENT_SCHEMA_SQL)
            cursor.execute(_functions_statement(config, cursor.fetchone()[0]))
            cursor.execute(_existing_hashes_sql(config))
            existing = dict(cursor.fetchall())
            for resource_type, statements in _plan(
                config, fhir_release, types, existing, report
            ).items():
                _check_table(cursor, config.table(resource_type), resource_type)
                for statement in statements:
                    cursor.execute(statement)
    except (pg_errors.InsufficientPrivilege, pg_errors.FeatureNotSupported) as exc:
        raise _privilege_error(exc) from exc
    return report


async def async_setup(
    connection: Any,
    fhir_release: FHIR_VERSION,
    config: Optional[PostgresSearchConfig] = None,
    resource_types: Optional[Sequence[str]] = None,
) -> SetupReport:
    """asyncio variant of :func:`setup`."""
    config = config or PostgresSearchConfig()
    fhir_release = FHIR_VERSION.normalize(fhir_release)
    types = _resource_types(resource_types, config)
    report = SetupReport()
    try:
        async with connection.get_cursor(commit=True) as cursor:
            await cursor.execute(_SERVER_INFO_SQL)
            version_num, encoding = await cursor.fetchone()
            check_server(version_num, encoding)
            report.server_version_num = version_num
            for statement in _shared_statements(config):
                await cursor.execute(statement)
            await cursor.execute(_UNACCENT_SCHEMA_SQL)
            await cursor.execute(
                _functions_statement(config, (await cursor.fetchone())[0])
            )
            await cursor.execute(_existing_hashes_sql(config))
            existing = dict(await cursor.fetchall())
            for resource_type, statements in _plan(
                config, fhir_release, types, existing, report
            ).items():
                await cursor.execute(
                    _TABLE_EXISTS_SQL, _table_params(config.table(resource_type))
                )
                if (await cursor.fetchone())[0] is None:
                    raise _missing_table(config.table(resource_type), resource_type)
                for statement in statements:
                    await cursor.execute(statement)
    except (pg_errors.InsufficientPrivilege, pg_errors.FeatureNotSupported) as exc:
        raise _privilege_error(exc) from exc
    return report


_TABLE_EXISTS_SQL = "SELECT to_regclass(format('%%I.%%I', %s::text, %s::text))"


def _table_params(table: TableRef) -> List[str]:
    return [table.schema, table.table]


def _missing_table(table: TableRef, resource_type: str) -> ConfigurationError:
    return ConfigurationError(
        f"resource table {table.schema}.{table.table} for {resource_type} "
        "does not exist"
    )


def _check_table(cursor: Any, table: TableRef, resource_type: str) -> None:
    cursor.execute(_TABLE_EXISTS_SQL, _table_params(table))
    if cursor.fetchone()[0] is None:
        raise _missing_table(table, resource_type)


def _backfill_batch_sql(table: TableRef) -> sql.Composed:
    return sql.SQL(
        "SELECT count(*), coalesce(sum({derive}(b.{id}, b.{doc})), 0), "
        "max(b.{id}) FROM (SELECT {id}, {doc} FROM {tbl} "
        "WHERE %s::text IS NULL OR {id} > %s::text ORDER BY {id} LIMIT %s) AS b"
    ).format(
        derive=_ident(table, _object_name(table, "fhirpath_derive")),
        id=sql.Identifier(table.id_column),
        doc=sql.Identifier(table.document_column),
        tbl=sql.Identifier(table.schema, table.table),
    )


def _backfill_finish_sql(
    table: TableRef, config: PostgresSearchConfig, resource_type: str
) -> List[sql.Composable]:
    return [
        sql.SQL("ANALYZE {}").format(_ident(table, table.derived_table("date"))),
        sql.SQL("ANALYZE {}").format(_ident(table, table.derived_table("string"))),
        sql.SQL("UPDATE {} SET backfilled_at = now() WHERE resource_type = {}").format(
            sql.Identifier(config.schema, "fhirpath_setup"), sql.Literal(resource_type)
        ),
    ]


def _derived_counts_sql(table: TableRef) -> sql.Composed:
    return sql.SQL(
        "SELECT (SELECT count(*) FROM {}), (SELECT count(*) FROM {})"
    ).format(
        _ident(table, table.derived_table("date")),
        _ident(table, table.derived_table("string")),
    )


def backfill(
    connection: Any,
    resource_types: Optional[Sequence[str]] = None,
    config: Optional[PostgresSearchConfig] = None,
    batch_size: int = 5_000,
) -> List[BackfillReport]:
    """Derive search values for rows stored before :func:`setup` (FR-015a).

    Runs in batches of ``batch_size`` resources (one transaction each), then
    ``ANALYZE`` s the derived tables and sets ``fhirpath_setup.backfilled_at``.
    """
    config = config or PostgresSearchConfig()
    reports = []
    for resource_type in _resource_types(resource_types, config):
        table = config.table(resource_type)
        report = BackfillReport(resource_type)
        started = time.monotonic()
        last_id: Optional[str] = None
        while True:
            with connection.get_cursor(commit=True) as cursor:
                cursor.execute(
                    _backfill_batch_sql(table), [last_id, last_id, batch_size]
                )
                count, bad, max_id = cursor.fetchone()
            if not count:
                break
            report.rows += count
            report.unparseable_dates += int(bad)
            last_id = max_id
        with connection.get_cursor(commit=True) as cursor:
            for statement in _backfill_finish_sql(table, config, resource_type):
                cursor.execute(statement)
            cursor.execute(_derived_counts_sql(table))
            report.date_rows, report.string_rows = cursor.fetchone()
        report.seconds = time.monotonic() - started
        reports.append(report)
    return reports


async def async_backfill(
    connection: Any,
    resource_types: Optional[Sequence[str]] = None,
    config: Optional[PostgresSearchConfig] = None,
    batch_size: int = 5_000,
) -> List[BackfillReport]:
    """asyncio variant of :func:`backfill`."""
    config = config or PostgresSearchConfig()
    reports = []
    for resource_type in _resource_types(resource_types, config):
        table = config.table(resource_type)
        report = BackfillReport(resource_type)
        started = time.monotonic()
        last_id: Optional[str] = None
        while True:
            async with connection.get_cursor(commit=True) as cursor:
                await cursor.execute(
                    _backfill_batch_sql(table), [last_id, last_id, batch_size]
                )
                count, bad, max_id = await cursor.fetchone()
            if not count:
                break
            report.rows += count
            report.unparseable_dates += int(bad)
            last_id = max_id
        async with connection.get_cursor(commit=True) as cursor:
            for statement in _backfill_finish_sql(table, config, resource_type):
                await cursor.execute(statement)
            await cursor.execute(_derived_counts_sql(table))
            report.date_rows, report.string_rows = await cursor.fetchone()
        report.seconds = time.monotonic() - started
        reports.append(report)
    return reports


def _teardown_statements(
    config: PostgresSearchConfig, resource_types: Iterable[str]
) -> List[sql.Composable]:
    statements: List[sql.Composable] = []
    for resource_type in resource_types:
        table = config.table(resource_type)
        resource_table = sql.Identifier(table.schema, table.table)
        statements.extend(
            [
                sql.SQL("DROP TRIGGER IF EXISTS {} ON {}").format(
                    sql.Identifier(_object_name(table, "fhirpath_sync")), resource_table
                ),
                sql.SQL("DROP TRIGGER IF EXISTS {} ON {}").format(
                    sql.Identifier(_object_name(table, "fhirpath_truncate")),
                    resource_table,
                ),
                sql.SQL("DROP FUNCTION IF EXISTS {}()").format(
                    _ident(table, _object_name(table, "fhirpath_sync"))
                ),
                sql.SQL("DROP FUNCTION IF EXISTS {}()").format(
                    _ident(table, _object_name(table, "fhirpath_truncate"))
                ),
                sql.SQL("DROP FUNCTION IF EXISTS {}(text, jsonb)").format(
                    _ident(table, _object_name(table, "fhirpath_derive"))
                ),
                sql.SQL("DROP TABLE IF EXISTS {}").format(
                    _ident(table, table.derived_table("date"))
                ),
                sql.SQL("DROP TABLE IF EXISTS {}").format(
                    _ident(table, table.derived_table("string"))
                ),
                sql.SQL("DROP INDEX IF EXISTS {}").format(
                    _ident(table, _object_name(table, "fhirpath_doc"))
                ),
                sql.SQL("DROP INDEX IF EXISTS {}").format(
                    _ident(table, _object_name(table, "fhirpath_ts"))
                ),
                sql.SQL("DELETE FROM {} WHERE resource_type = {}").format(
                    sql.Identifier(config.schema, "fhirpath_search_path"),
                    sql.Literal(resource_type),
                ),
                sql.SQL("DELETE FROM {} WHERE resource_type = {}").format(
                    sql.Identifier(config.schema, "fhirpath_setup"),
                    sql.Literal(resource_type),
                ),
            ]
        )
    return statements


def _drop_shared_sql(config: PostgresSearchConfig) -> List[sql.Composable]:
    schema = config.schema
    return [
        sql.SQL("DROP TABLE IF EXISTS {}").format(
            sql.Identifier(schema, "fhirpath_search_path")
        ),
        sql.SQL("DROP TABLE IF EXISTS {}").format(
            sql.Identifier(schema, "fhirpath_setup")
        ),
        sql.SQL("DROP FUNCTION IF EXISTS {}(text, text)").format(
            sql.Identifier(schema, "fhirpath_date_span")
        ),
        sql.SQL("DROP FUNCTION IF EXISTS {}(text)").format(
            sql.Identifier(schema, "fhirpath_like_escape")
        ),
        sql.SQL("DROP FUNCTION IF EXISTS {}(text)").format(
            sql.Identifier(schema, "fhirpath_fold")
        ),
    ]


def _installed_types_sql(config: PostgresSearchConfig) -> sql.Composed:
    return sql.SQL(
        "SELECT CASE WHEN to_regclass(format('%I.fhirpath_setup', {schema}::text)) "
        "IS NULL THEN NULL ELSE 1 END"
    ).format(schema=sql.Literal(config.schema))


def teardown(
    connection: Any,
    config: Optional[PostgresSearchConfig] = None,
    resource_types: Optional[Sequence[str]] = None,
) -> None:
    """Remove the setup (FR-015b); resource tables and rows stay untouched.

    Without ``resource_types``, every installed type is removed together with
    the shared functions and state tables. Extensions are left installed.
    """
    config = config or PostgresSearchConfig()
    with connection.get_cursor(commit=True) as cursor:
        cursor.execute(_installed_types_sql(config))
        if cursor.fetchone()[0] is None:
            return
        cursor.execute(
            sql.SQL("SELECT resource_type FROM {}").format(
                sql.Identifier(config.schema, "fhirpath_setup")
            )
        )
        installed = [row[0] for row in cursor.fetchall()]
        types = list(resource_types) if resource_types else installed
        for statement in _teardown_statements(config, types):
            cursor.execute(statement)
        if not set(installed) - set(types):
            for statement in _drop_shared_sql(config):
                cursor.execute(statement)


async def async_teardown(
    connection: Any,
    config: Optional[PostgresSearchConfig] = None,
    resource_types: Optional[Sequence[str]] = None,
) -> None:
    """asyncio variant of :func:`teardown`."""
    config = config or PostgresSearchConfig()
    async with connection.get_cursor(commit=True) as cursor:
        await cursor.execute(_installed_types_sql(config))
        if (await cursor.fetchone())[0] is None:
            return
        await cursor.execute(
            sql.SQL("SELECT resource_type FROM {}").format(
                sql.Identifier(config.schema, "fhirpath_setup")
            )
        )
        installed = [row[0] for row in await cursor.fetchall()]
        types = list(resource_types) if resource_types else installed
        for statement in _teardown_statements(config, types):
            await cursor.execute(statement)
        if not set(installed) - set(types):
            for statement in _drop_shared_sql(config):
                await cursor.execute(statement)
