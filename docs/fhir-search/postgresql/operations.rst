.. meta::
   :description: Upgrades, reindexing, bulk loads, timeouts and troubleshooting for the PostgreSQL search backend.

=====================
PostgreSQL operations
=====================

Versions and upgrades
=====================

* Supported servers: 18.7 or later, below 19.0. ``setup()`` refuses others.
* **Upgrading to 18.7** from an earlier 18.x: ``REINDEX`` the GIN indexes (18.7 fixes
  GIN cleanup and posting-tree bugs).
* **New** ``unaccent`` **rules or a PostgreSQL major upgrade** can change how strings are
  folded: ``REINDEX`` the ``*__string`` indexes and run ``backfill()`` again.
* **A newer fhirpath** may derive values differently. ``setup()`` notices (the generator
  version is recorded in ``fhirpath_setup``), rebuilds the affected derived tables and
  lists them in ``SetupReport.needs_backfill``; run ``backfill()`` for those types.

Write load
==========

* **Bulk loads**: the triggers derive values row by row. For large imports, disable the
  ``<table>__fhirpath_sync`` trigger, load, enable it again and run ``backfill()`` (see
  :doc:`setup`).
* **Write-heavy tables**: GIN indexes buffer writes in a pending list (``fastupdate``).
  For steadier write latency at some cost in throughput:

  .. code-block:: postgresql

     ALTER INDEX patient__fhirpath_doc SET (fastupdate = off);

Search load
===========

* Every search runs with ``statement_timeout`` (default ``30s``); see
  :doc:`configuration`.
* ``_total=accurate`` (the default) counts every match. On large result sets use
  ``_total=estimate`` (planner estimate) or ``_total=none``.
* Paging is offset based up to ``max_result_window``.

Troubleshooting
===============

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Error
     - Cause and fix
   * - ``ConfigurationError``: PostgreSQL 17.5 (server_version_num=170005) is not
       supported; the search backend needs PostgreSQL >= 18.7 and < 19.0
     - The server version. Upgrade the server (to 18.7 or a later 18.x).
   * - ``ConfigurationError``: database encoding LATIN1 is not supported; the search
       backend needs a UTF8 database
     - Create the database with ``ENCODING 'UTF8'``.
   * - ``ConfigurationError``: setup could not create its database objects
       (InsufficientPrivilege: …); the role needs CREATE on the database/schema
       (extensions unaccent, pg_trgm, btree_gist are trusted) and ownership of the
       resource tables
     - Grant ``CREATE`` on the database and schema, or let an administrator create the
       three extensions and run ``setup()`` as the table owner. See :doc:`setup`.
   * - ``CREATE EXTENSION`` fails with *extension "pg_trgm" is not available*
     - The contrib package is not installed on the server, or a managed service does
       not allow the extension yet. See :doc:`setup`.
   * - ``ValidationError``: modifier ':in' is not supported for search parameter
       'code' (token); supported modifiers: …
     - The modifier does not exist for that parameter type, or needs a terminology
       service (``:in``, ``:not-in``, ``:of-type``).
   * - ``ValidationError``: the requested page (offset 9990 + count 20) exceeds
       max_result_window=10000; narrow the search
     - Deep paging. Add search parameters, or raise ``max_result_window``.
   * - ``SearchTimeoutError``: search exceeded statement_timeout=30s
     - A slow search. Check it with ``EXPLAIN (ANALYZE)``, make it more selective,
       ``ANALYZE`` the tables, or raise ``statement_timeout``.
   * - ``NotImplementedError``: path not registered for string search: …; add it to
       PostgresSearchConfig.extra_paths and re-run setup()
     - The element has no derived values. Add it to ``extra_paths``, run ``setup()``
       and ``backfill()``.
   * - A search finds rows written by another program only after a delay, or never
     - The search setup was installed after those rows were written: run
       ``backfill()``. If the triggers were disabled for a bulk load, enable them and
       backfill.

Bookkeeping
===========

``fhirpath_setup`` holds one row per resource type (generator version, configuration
hash, default zone, last backfill time) and ``fhirpath_search_path`` the derived element
paths. Both are in ``PostgresSearchConfig.schema``.

The deprecated ``pg://`` connector
==================================

``fhirpath.search.connectors.factory.pg`` (``pg://`` URLs) is deprecated in favour of
``fhirpath.search.connectors.factory.postgresql`` (``postgresql://``) and will be removed
in the next major release. It is now a thin layer over the psycopg 3 connector:
``raw_connection`` and ``get_cursor()`` hand out psycopg 3 objects, and
``get_cursor(row_factory=psycopg.rows.dict_row)`` replaces psycopg2's ``RealDictCursor``.
