PostgreSQL search backend
=========================

fhirpath can run FHIR searches and FQL queries against FHIR resources stored in
PostgreSQL, as an alternative to Elasticsearch. The same ``fhir_search`` and FQL
calling code works with both engines; only the engine changes.

The minimum supported search set is the one required by the HL7 International
Patient Access (IPA) server CapabilityStatement (FHIR R4): Patient lookups and
patient-scoped clinical searches with their parameter combinations, plus
``_include``/``_revinclude``.

Requirements
------------

* PostgreSQL **18.7 or later, below 19.0**, with a ``UTF8`` database.
* The contrib extensions ``unaccent``, ``pg_trgm`` and ``btree_gist`` (trusted
  extensions: ``CREATE`` privilege on the database is enough).
* The optional dependency group::

      pip install "fhirpath[postgresql]"

  It installs ``psycopg`` 3 and ``psycopg-pool``. Choose the driver build in your
  application, e.g. ``psycopg[binary]`` or ``psycopg[c]``.

Resources are stored one table per resource type with the resource as ``jsonb``.
The default layout is fhirbase's (``static/fhirbase/fhirbase-4.0.0.sql``): table
``patient`` with columns ``id``, ``txid``, ``ts``, ``resource_type``, ``status`` and
``resource``. Other layouts are described with :class:`TableRef` (see
*Configuration*).

Quick start
-----------

.. code-block:: python

    import yarl

    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.connectors import create_connection
    from fhirpath.search.engine.postgresql import (
        PostgresEngine, PostgresSearchConfig, backfill, setup,
    )
    from fhirpath.search.search import SearchContext, fhir_search

    conn = create_connection("postgresql://user:secret@db-host:5432/fhir_db")
    types = ["Patient", "Observation", "Condition"]
    setup(conn, FHIR_VERSION.R4, resource_types=types)   # once, idempotent
    backfill(conn, types)                                 # rows stored before setup

    class Engine(PostgresEngine):
        def current_url(self):                            # as for the ES engine
            return yarl.URL("https://fhir.example.org/fhir/")

    engine = Engine(FHIR_VERSION.R4, lambda e: conn, None,
                    PostgresSearchConfig(resource_types=types))
    bundle = fhir_search(SearchContext(engine, "Observation"),
                         params=(("patient", "123"), ("category", "vital-signs")))

asyncio applications use ``create_connection("postgresql://...?async=true")`` (or
``connectors.factory.postgresql.create_async``), ``AsyncPostgresEngine`` and the
``async_setup`` / ``async_backfill`` / ``async_teardown`` variants.

Setup, backfill and teardown
----------------------------

``setup(connection, fhir_release, config, resource_types)`` installs, per
resource type:

* a GIN index (``jsonb_path_ops``) on the resource document and a B-tree on
  ``(ts, id)`` - the resource tables keep their columns;
* the derived-value tables ``<table>__date`` (one ``tstzrange`` per date value)
  and ``<table>__string`` (case- and accent-folded text per string value), with
  GiST, SP-GiST and trigram indexes;
* triggers that keep the derived values in sync with every ``INSERT``,
  ``UPDATE`` and ``DELETE`` (and ``TRUNCATE``) in the writer's transaction, so any
  client - not only fhirpath - can write resources.

It is idempotent: running it again with the same configuration changes nothing;
a changed configuration (paths, zone) rebuilds the derived tables.

``backfill(connection, resource_types)`` derives values for rows stored before
the setup, in batches, then ``ANALYZE`` s the derived tables. It reports values that
are not valid FHIR dates (they are skipped with a ``WARNING``; writes never fail).

``teardown(connection, config, resource_types)`` removes everything setup created;
resource rows are untouched. ``generate_setup_sql()`` returns the full script for
review or migration tooling.

Supported search features
-------------------------

=================  =====================================================================
Parameter type     Behaviour
=================  =====================================================================
token              ``code``, ``system|code``, ``|code`` (no system), ``system|``;
                   same-element matching of system and code; ``:not``, ``:missing``.
                   Primitive ``code`` elements (e.g. ``gender``) accept ``system|code``.
string             Case- and accent-insensitive *starts with* (``sorensen`` finds
                   ``Sørensen``, ``STRASSE`` finds ``Straße``); ``:exact``;
                   ``:contains``.
date               Prefixes ``eq ne gt lt ge le sa eb`` with range semantics at any
                   precision (``2024``, ``2024-03``, ``2024-03-01T10:00:00+02:00``);
                   Period values; choice elements (``effective[x]``).
reference          ``id``, ``Type/id`` and absolute URLs.
common             ``_id``, ``_lastUpdated`` on every type and across all types.
=================  =====================================================================

Modifiers (https://hl7.org/fhir/R4/search.html#modifiers): ``:missing`` on every
type; ``:exact`` and ``:contains`` on string; ``:not``, ``:text``, ``:above`` and
``:below`` on token; ``:identifier``, ``:[Type]``, ``:above`` and ``:below`` on
reference; ``:above`` and ``:below`` on uri. Any other modifier - including the
FHIR token modifiers ``:in``, ``:not-in`` and ``:of-type``, which need a
terminology service - raises ``ValidationError`` naming the parameter and the
modifier. Modifiers the library accepted before outside these rules (``:exists``,
``:not`` on non-token types, ``:above``/``:below`` on string, date, number and
quantity, ``:contains`` on token, reference and uri) still work but emit a
``DeprecationWarning``; they will be rejected in the next major release.

Result parameters: ``_sort`` (several keys, ``-`` for descending; ties are broken
by id), ``_count`` and ``page``, ``_total`` (``accurate`` - the default -,
``estimate`` or ``none``), ``_summary=count``, ``_elements``, ``_include`` and
``_revinclude``.

Paging is offset based up to ``max_result_window`` (default 10,000 results, as in
Elasticsearch); a deeper page raises ``ValidationError`` - narrow the search.

Not supported: the ``ap`` prefix, ``:text`` on tokens, ``_text``/``_content``,
``quantity`` searches beyond plain numbers, ``\|`` escaping in token values.

Configuration
-------------

:class:`PostgresSearchConfig` fields:

``schema``
    Schema of fhirbase-style tables (default ``public``).
``table_map``
    ``{resource_type: TableRef(...)}`` for other layouts. ``TableRef`` columns
    ``resource_type_column``, ``last_updated_column``, ``version_column`` and
    ``deleted_predicate`` may be ``None`` when the values live in the document.
``default_zone``
    IANA time zone for dates without a zone (FHIR: the server's local zone),
    used both when values are derived and when searching. Default ``UTC``.
``extra_paths``
    Additional element paths to derive (``{"Patient": ("Patient.contact.period",)}``).
    By default only paths reachable from the release's SearchParameters are
    derived; a date or string search on an unregistered path raises an error
    naming ``extra_paths``.
``statement_timeout``
    Per-search ``statement_timeout`` (default ``30s``); exceeding it raises
    ``SearchTimeoutError``.
``max_result_window``
    See *Supported search features*.
``resource_types``
    Types searched when a query names none (search across all types).

Operations
----------

* **Supported versions**: 18.7 ≤ server < 19.0; ``setup()`` refuses others.
* **Upgrading to 18.7** from an earlier 18.x: ``REINDEX`` GIN indexes (18.7 fixes
  GIN cleanup and posting-tree bugs).
* **unaccent rules or PostgreSQL major upgrades** change case/accent folding:
  ``REINDEX`` the ``*__string`` indexes and re-run ``backfill()``.
* **Bulk loads**: the triggers derive values row by row. For large imports you may
  disable the triggers, load, re-enable them and run ``backfill()``.
* **Write-heavy tables**: GIN indexes buffer writes in a pending list
  (``fastupdate``); set ``fastupdate = off`` on the document index for steadier write
  latency at the cost of throughput.
* The derived paths, the zone and the generator version are recorded in
  ``fhirpath_setup`` and ``fhirpath_search_path``.

Differences from the Elasticsearch backend
------------------------------------------

The PostgreSQL backend follows the FHIR specification where the Elasticsearch
backend does not; ``tests/search/postgresql/test_parity.py`` lists each case with
its FHIR section. The main ones: string default search (ES: exact keyword),
partial-precision dates and ``sa``/``eb`` (ES: errors), absolute-URL references,
``:not``/``:missing`` on CodeableConcept elements.

Deprecated
----------

``fhirpath.search.connectors.factory.pg`` (``pg://``) is deprecated in favour of
``fhirpath.search.connectors.factory.postgresql`` (``postgresql://``) and will be
removed in the next major release. It is now a thin layer over the psycopg 3
connector: ``raw_connection`` and ``get_cursor()`` hand out psycopg 3 objects, and
``get_cursor(row_factory=psycopg.rows.dict_row)`` replaces psycopg2's
``RealDictCursor``.
