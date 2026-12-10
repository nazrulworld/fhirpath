.. meta::
   :description: PostgreSQL requirements, the unaccent, pg_trgm and btree_gist extensions, table structure and the objects setup() creates.

================
PostgreSQL setup
================

This page covers what the PostgreSQL backend needs from your database, how your
resource tables must look, and what the search setup adds to them. For a quick start,
see :doc:`index`.

Requirements
============

* **PostgreSQL 18.7 or later, below 19.0.** ``setup()`` checks the server and raises
  ``ConfigurationError`` otherwise::

     PostgreSQL 17.5 (server_version_num=170005) is not supported; the search backend
     needs PostgreSQL >= 18.7 and < 19.0

* **A** ``UTF8`` **database.** Case folding of string values relies on it; another
  encoding raises ``database encoding … is not supported``.
* **The contrib extensions** ``unaccent``, ``pg_trgm`` **and** ``btree_gist`` (next
  section).
* **A role that may create objects**: ``CREATE`` on the database (for the extensions)
  and on the schema, and ownership of the resource tables (for indexes and triggers).
  Searching needs only ``SELECT``.

Contrib extensions: unaccent, pg_trgm and btree_gist
====================================================

The three extensions ship with PostgreSQL in the *contrib* package. ``setup()`` runs
``CREATE EXTENSION IF NOT EXISTS`` for each, so usually there is nothing to do.

What each one is for
--------------------

``unaccent``
   Removes accents for string search: ``sorensen`` finds ``Sørensen``, ``muller`` finds
   ``Müller``. Every string value is stored a second time, case- and accent-folded, and
   searched by prefix (FHIR's default string search is case- and accent-insensitive
   "starts with").

``pg_trgm``
   Trigram index (``gin_trgm_ops``) on the folded strings. It serves ``:contains``
   searches (``family:contains=ll``), which match anywhere in the value and cannot use a
   prefix index.

``btree_gist``
   Lets one GiST index cover a ``text`` column and a ``tstzrange`` column together:
   ``(path, span)`` on the derived date table. Date searches (``ge``, ``sa``, partial
   dates, Periods) are range comparisons on that index.

Check that they are available
-----------------------------

Connect to the database and run:

.. code-block:: postgresql

   SELECT name, default_version, installed_version
   FROM pg_available_extensions
   WHERE name IN ('unaccent', 'pg_trgm', 'btree_gist')
   ORDER BY name;

Three rows mean the extensions can be created; ``installed_version`` is filled once they
are. Fewer rows mean the contrib files are not installed on the server (see
`When an extension is missing`_).

Enable them
-----------

All three are *trusted* extensions: any role with ``CREATE`` on the database may create
them, no superuser needed. ``setup()`` does it for you, or run it yourself (for example
in a migration):

.. code-block:: postgresql

   CREATE EXTENSION IF NOT EXISTS unaccent;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   CREATE EXTENSION IF NOT EXISTS btree_gist;

If the application role may not create extensions, ask an administrator to run these
three statements once in the database; ``setup()`` then finds them installed.

When an extension is missing
----------------------------

* **Official Docker image** (``postgres:18.7``): all three are included.
* **Debian/Ubuntu** (PGDG packages): included in ``postgresql-18``.
* **RHEL/Rocky/Alma** (PGDG packages): install ``postgresql18-contrib``.
* **Homebrew**: included in ``postgresql@18``.
* **Amazon RDS / Aurora** and **Google Cloud SQL**: all three are on the allowed list;
  ``CREATE EXTENSION`` works for the database owner.
* **Azure Database for PostgreSQL (Flexible Server)**: add ``UNACCENT``, ``PG_TRGM``
  and ``BTREE_GIST`` to the server parameter ``azure.extensions`` first.

Resource tables
===============

fhirpath searches tables your application already writes. It does not create resource
tables or store resources; it adds indexes, derived-value tables and triggers next to
them.

The default layout: fhirbase
----------------------------

By default each resource type has its own table, named after the type in lower case
(``patient``, ``observation``), in the schema ``PostgresSearchConfig.schema``
(``public`` by default). This is the layout of `fhirbase <https://github.com/fhirbase>`_:

=================  ===============  ==========================================================
Column             Type             Meaning
=================  ===============  ==========================================================
``id``             ``text``         Resource id (``_id``); primary key.
``txid``           ``bigint``       Version, served as ``meta.versionId``.
``ts``             ``timestamptz``  Last change, served as ``meta.lastUpdated`` and searched
                                    by ``_lastUpdated``.
``resource_type``  ``text``         The resource type.
``status``         enum or text     ``created``, ``updated``, ``deleted`` or ``recreated``;
                                    rows with ``deleted`` are not found.
``resource``       ``jsonb``        The resource, **without** ``id``, ``resourceType`` and
                                    ``meta.lastUpdated``/``versionId`` (those are columns).
=================  ===============  ==========================================================

The statement the examples use (the full fhirbase script also creates ``*_history``
tables, which search does not need):

.. literalinclude:: ../../examples/search/postgresql/load.py
   :language: python
   :start-after: # [start:tables]
   :end-before: # [end:tables]

fhirbase declares ``status`` with its enum type ``resource_status``; the examples use
``text`` with a ``CHECK`` constraint, which works the same for search. (The fhirbase
script creates the enum only if *no* type named ``resource_status`` exists in any
schema, so do not create one of that name in another schema of the same database.) A
row is written like this:

.. literalinclude:: ../../examples/search/postgresql/load.py
   :language: python
   :start-after: # [start:insert]
   :end-before: # [end:insert]

Your own layout
---------------

If your table looks different, describe it with ``TableRef`` in
``PostgresSearchConfig.table_map``. Columns you set to ``None`` are read from the JSON
document instead:

.. literalinclude:: ../../examples/search/postgresql/custom_layout.py
   :language: python
   :start-after: # [start:table]
   :end-before: # [end:table]

.. literalinclude:: ../../examples/search/postgresql/custom_layout.py
   :language: python
   :start-after: # [start:config]
   :end-before: # [end:config]

.. literalinclude:: ../../examples/search/postgresql/custom_layout.py
   :language: python
   :start-after: # [start:setup]
   :end-before: # [end:setup]
   :dedent: 8

Output of ``custom_layout.py`` (complete program:
``docs/examples/search/postgresql/custom_layout.py``):

.. literalinclude:: ../../examples/search/postgresql/custom_layout.out
   :language: text

Each resource type needs its own table: the derived tables and triggers are per table.
See :doc:`configuration` for every ``TableRef`` field.

Install the search setup
========================

``setup(connection, fhir_release, config, resource_types)`` installs everything search
needs for the given types, in one transaction:

.. literalinclude:: ../../examples/search/postgresql/load.py
   :language: python
   :start-after: # [start:setup]
   :end-before: # [end:setup]
   :dedent: 8

It returns a ``SetupReport`` (server version, which types changed and which need a
backfill). ``async_setup()`` is the asyncio variant.

What it creates
---------------

Per resource type (``patient`` shown):

* a GIN index (``jsonb_path_ops``) on the document and a B-tree on ``(ts, id)``, on your
  table, whose columns are not changed;
* ``patient__date``: one ``tstzrange`` per date value (a date like ``2024-03`` becomes
  the range of that month), with a GiST index on ``(path, span)``;
* ``patient__string``: each string value and its folded search key, with an SP-GiST
  index (prefix search) and a trigram GIN index (``:contains``);
* the function ``patient__fhirpath_derive`` and two triggers that keep both derived
  tables in sync with every ``INSERT``, ``UPDATE``, ``DELETE`` and ``TRUNCATE`` in the
  writer's own transaction, whoever writes (fhirpath or any other client).

Shared: the three extensions, the helper functions ``fhirpath_fold``,
``fhirpath_date_span`` and ``fhirpath_like_escape``, and two bookkeeping tables:
``fhirpath_setup`` (one row per type: generator version, configuration hash, zone,
backfill time) and ``fhirpath_search_path`` (the element paths derived per type).

Review the script first
-----------------------

``generate_setup_sql()`` returns the exact SQL ``setup()`` runs, without connecting to a
database. Hand it to your database administrator or put it in a migration:

.. literalinclude:: ../../examples/search/postgresql/review_setup_sql.py
   :language: python
   :start-after: # [start:generate]
   :end-before: # [end:generate]
   :dedent: 4

``python docs/examples/search/postgresql/review_setup_sql.py fhirpath-setup.sql`` writes
the script and lists what it creates:

.. literalinclude:: ../../examples/search/postgresql/review_setup_sql.out
   :language: text

Running it again
----------------

``setup()`` is idempotent: with the same configuration it changes nothing. If the
configuration changed (``extra_paths``, ``default_zone``, the table layout) or a newer
fhirpath derives values differently, it rebuilds the derived tables of the affected
types and reports them in ``needs_backfill``.

Data stored before the setup
============================

The triggers derive values for rows written after ``setup()``. For rows that were
already there, run ``backfill()`` once, as above. It works in batches (``batch_size``,
5,000 rows per transaction by default), then runs ``ANALYZE`` on the derived tables. A
value that is not a valid FHIR date is skipped with a ``WARNING``; writes never fail
because of search derivation.

Bulk loads
----------

The triggers derive values row by row. For a large import, it is faster to disable
them, load, enable them again and backfill:

.. code-block:: postgresql

   ALTER TABLE patient DISABLE TRIGGER patient__fhirpath_sync;
   -- COPY / INSERT the rows
   ALTER TABLE patient ENABLE TRIGGER patient__fhirpath_sync;

then ``backfill(connection, ["Patient"], config)``.

Removing the setup
==================

``teardown(connection, config, resource_types)`` drops what ``setup()`` created for the
given types: derived tables, the indexes on your tables, functions, triggers and their
bookkeeping rows. Without ``resource_types`` it removes every installed type together
with the shared functions and bookkeeping tables. Your resource tables and rows are
untouched; the extensions stay installed.
