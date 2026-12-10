.. meta::
   :description: PostgresSearchConfig and TableRef reference for the PostgreSQL search backend.

========================
PostgreSQL configuration
========================

The backend is configured with one frozen dataclass, ``PostgresSearchConfig``, passed to
the engine and to ``setup()``, ``backfill()`` and ``teardown()``. Use the **same**
configuration everywhere: ``setup()`` records a hash of it, and a changed configuration
rebuilds the derived tables.

.. code-block:: python

   from fhirpath.search.engine.postgresql import PostgresSearchConfig, TableRef

   config = PostgresSearchConfig(
       schema="public",
       default_zone="Europe/Copenhagen",
       statement_timeout="10s",
       resource_types=("Patient", "Observation", "Condition"),
   )

PostgresSearchConfig
====================

``schema`` (default ``public``)
   Schema of fhirbase-style tables, and of the shared functions and bookkeeping tables.

``table_map`` (default empty)
   ``{resource_type: TableRef(...)}`` for tables that do not follow the fhirbase layout
   (see below). Other types use ``TableRef.fhirbase(type, schema)``.

``default_zone`` (default ``UTC``)
   IANA time zone for date values without a zone (FHIR: "the server's local time zone").
   Used both when values are derived and when searching, so a change rebuilds the
   derived date tables.

``extra_paths`` (default empty)
   Extra element paths to derive date and string values for, for example
   ``{"Patient": ("Patient.contact.name.family",)}``. By default only the paths of the
   release's search parameters are derived. A string search on an element that is not
   derived raises ``NotImplementedError`` naming the path and ``extra_paths``.

``statement_timeout`` (default ``30s``)
   PostgreSQL ``statement_timeout`` per search (``500ms``, ``10s``, ``2min``).
   Exceeding it raises ``SearchTimeoutError``.

``max_result_window`` (default ``10000``)
   Largest ``offset + count`` a search may page to (as in Elasticsearch). A deeper page
   raises ``ValidationError``: narrow the search instead.

``exclude_deleted`` (default ``True``)
   Apply each table's ``deleted_predicate``.

``resource_types`` (default: the ``table_map`` keys)
   Types searched when a query names no type (search across all types).

TableRef
========

Where one resource type is stored. The defaults describe the fhirbase layout.

``schema``, ``table``
   The table.

``id_column`` (default ``id``)
   Column holding the resource id (``_id``).

``document_column`` (default ``resource``)
   ``jsonb`` column holding the resource.

``resource_type_column`` (default ``resource_type``)
   Column holding the type, or ``None`` when ``resourceType`` is in the document.

``last_updated_column`` (default ``ts``)
   ``timestamptz`` column for ``meta.lastUpdated`` and ``_lastUpdated``, or ``None``.

``version_column`` (default ``txid``)
   Column for ``meta.versionId``, or ``None``.

``deleted_predicate`` (default ``r.status <> 'deleted'``)
   SQL condition (on the alias ``r``) that excludes deleted rows, or ``None``. It is
   trusted configuration, never built from user input.

Schema, table and column names are checked to be plain SQL identifiers; the backend
always quotes them. See :doc:`setup` for a complete custom-layout example.
