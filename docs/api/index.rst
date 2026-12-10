.. meta::
   :description: Reference documentation generated from the fhirpath source code.

=============
API reference
=============

Generated from the docstrings of the ``fhirpath`` package. For guides and complete
examples, start at :doc:`/fhirpath/index` or :doc:`/fhir-search/index`.

FHIRPath core
=============

``fhirpath.core`` evaluates FHIRPath expressions (``evaluate``, ``compile``,
``Terminology``, the result types); ``fhirpath.FHIRPath`` is the fluent wrapper.

.. toctree::
   :maxdepth: 1

   fhirpath
   fhirpath.core
   fhirpath.core.functions
   fhirpath.core.operators

Search
======

Search requests (``fhirpath.search.search``: ``SearchContext``, ``fhir_search``), the
query language (FQL), the FHIR specification definitions and the connectors.

.. toctree::
   :maxdepth: 1

   fhirpath.search
   fhirpath.search.fql
   fhirpath.search.fhirspec
   fhirpath.search.interfaces
   fhirpath.search.connectors
   fhirpath.search.connectors.factory

Backends (Elasticsearch, PostgreSQL)
====================================

Engines and dialects: ``fhirpath.search.engine.postgresql`` (``PostgresEngine``,
``PostgresSearchConfig``, ``TableRef``, ``setup``, ``backfill``, ``teardown``) and
``fhirpath.search.engine.es`` (``ElasticsearchEngine``).

.. toctree::
   :maxdepth: 1

   fhirpath.search.engine
   fhirpath.search.engine.postgresql
   fhirpath.search.engine.es
   fhirpath.search.dialects
