.. meta::
   :description: Run FHIR Search on PostgreSQL 18: from an empty server to a first search.

==========
PostgreSQL
==========

fhirpath runs FHIR searches and FQL queries against FHIR resources stored as ``jsonb`` in
PostgreSQL. It reads the tables your application writes; ``setup()`` adds the indexes,
derived values and triggers that make the searches fast and correct, including
case- and accent-insensitive strings and date ranges at any precision.

The supported search set covers the HL7 International Patient Access (IPA) server
requirements (FHIR R4): patient lookups and patient-scoped clinical searches with their
parameter combinations, ``_include`` and ``_revinclude``, and more; see
:doc:`examples` and the :doc:`feature matrix </fhir-search/overview>`.

From an empty server to a first search
======================================

This takes about ten minutes. You need Docker (or any PostgreSQL 18.7+ server) and
Python 3.14.

1. Start a throw-away server
----------------------------

.. code-block:: console

   $ docker run --rm -d --name fhirpath-pg -p 5432:5432 \
       -e POSTGRES_DB=fhir_db -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18.7

``trust`` lets any local connection in without a password: use it only for a local
experiment like this one.

2. Check the extensions
-----------------------

.. code-block:: console

   $ docker exec fhirpath-pg psql -U postgres -d fhir_db -c \
       "SELECT name FROM pg_available_extensions WHERE name IN ('unaccent', 'pg_trgm', 'btree_gist')"

Three rows: the image has them. The search setup creates them in the database; see
:doc:`setup` for servers where they are missing or restricted.

3. Install fhirpath and get the examples
----------------------------------------

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git && cd fhirpath
         $ uv venv && uv pip install -e ".[postgresql]" "psycopg[binary]"

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git && cd fhirpath
         $ python -m venv .venv && . .venv/bin/activate
         $ python -m pip install -e ".[postgresql]" "psycopg[binary]"

   .. tab-item:: pipenv
      :sync: pipenv

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git && cd fhirpath
         $ pipenv install -e ".[postgresql]" "psycopg[binary]" && pipenv shell

The examples connect to ``postgresql://postgres@localhost:5432/fhir_db``; set
``FHIRPATH_DOCS_PG_DSN`` to use another server.

4. Load the sample data
-----------------------

.. code-block:: console

   $ python docs/examples/search/postgresql/load.py
   PostgreSQL 180007; schema fhirpath_docs
   Loaded 15 resources; search setup for Organization, Practitioner, Patient, Encounter, Observation, Condition

``load.py`` creates fhirbase-style tables in the schema ``fhirpath_docs``, stores the
:doc:`sample data </fhir-search/sample-data>`, then runs ``setup()`` and ``backfill()``.
:doc:`setup` explains each step.

5. Search
---------

.. literalinclude:: ../../examples/search/postgresql/first_search.py
   :language: python
   :lines: 10-

.. code-block:: console

   $ python docs/examples/search/postgresql/first_search.py

.. literalinclude:: ../../examples/search/postgresql/first_search.out
   :language: text

The engine needs one method from you, ``current_url()``: the base URL of your FHIR API,
used for the links in the Bundle. ``fhir_search`` returns a ``searchset`` Bundle; with
``response_as_dict=True`` as a dict, otherwise as a ``fhir.resources`` model.

asyncio
=======

Use ``AsyncPostgresEngine`` on an asyncio connection (``create_async(dsn)`` or
``create_connection(dsn + "?async=true")``); ``fhir_search`` then returns an awaitable.
The ``async_setup``, ``async_backfill`` and ``async_teardown`` functions mirror the
synchronous ones. :doc:`examples` runs every search both ways.

Next
====

* :doc:`setup`: requirements, the ``unaccent``, ``pg_trgm`` and ``btree_gist``
  extensions, table structure, what ``setup()`` creates.
* :doc:`examples`: 25 worked searches with their results.
* :doc:`configuration`: ``PostgresSearchConfig`` and ``TableRef``.
* :doc:`operations`: upgrades, reindexing, timeouts and troubleshooting.

.. toctree::
   :hidden:

   setup
   examples
   configuration
   operations
