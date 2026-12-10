.. meta::
   :description: Index settings, analyzers, mappings, document shape and the engine subclass for the Elasticsearch search backend.

===================
Elasticsearch setup
===================

fhirpath searches an index your application maintains. It **does not create indexes or
store documents**; it gives you the mappings, builds the queries and turns the hits into
a FHIR Bundle. This page shows what the index must look like and the engine subclass
that connects the two. For a quick start, see :doc:`index`.

Requirements
============

* **Elasticsearch 7.17** (tested with 7.17.29). The backend uses the 7.x Python client
  and 7.x query and mapping syntax; Elasticsearch 8 and later are not supported.
* The Python client: ``elasticsearch[async]>=7.17,<8`` (see
  :doc:`/getting-started/installation`).

The engine subclass
===================

``ElasticsearchEngine`` (and ``AsyncElasticsearchEngine``) answers search requests, but
it does not know how your documents are laid out. A subclass tells it four things:

``get_index_name(resource_type)``
   The index (or alias) to search.

``calculate_field_index_name(resource_type)``
   The document field that holds a resource of that type. The examples store each
   resource under ``<type>_resource`` (``patient_resource``), so one index can hold
   several types.

``get_mapping(resource_type)``
   The mapping of that field. ``generate_mappings()`` builds the mappings of every
   resource type from the FHIR specification of the engine's release.

``current_url()``
   The base URL of your FHIR API, used for the links in the Bundle.

.. literalinclude:: ../../examples/search/elasticsearch/engine.py
   :language: python
   :start-after: # [start:engine]
   :end-before: # [end:engine]

The engine gets its client through a connection made with ``create_connection``:

.. literalinclude:: ../../examples/search/elasticsearch/engine.py
   :language: python
   :start-after: # [start:connect]
   :end-before: # [end:connect]

The index
=========

Settings and the reference analyzer
-----------------------------------

The generated mappings index reference fields with an analyzer named
``fhir_reference_analyzer``, so the index must define it. It keeps the whole value and
also extracts the id, so ``Patient/pat-1`` and ``pat-1`` both match:

.. literalinclude:: ../../examples/search/elasticsearch/load.py
   :language: python
   :start-after: # [start:settings]
   :end-before: # [end:settings]

Mappings
--------

The index has one property per resource type, holding that type's generated mapping,
and ``dynamic: false`` so that only mapped elements are indexed:

.. literalinclude:: ../../examples/search/elasticsearch/load.py
   :language: python
   :start-after: # [start:index]
   :end-before: # [end:index]
   :dedent: 8

``generate_mappings()`` reads the FHIR specification of the engine's release (R4 here)
and maps every element of every resource type: codes and strings to ``keyword`` (with a
``raw`` keyword sub-field), dates to ``date``, repeating complex elements to ``nested``,
references with ``fhir_reference_analyzer``. Because strings are keywords, string
search on this backend is an exact match (see the differences below). Generate them once and store
them with your index definition (they do not change for a release).

Documents
---------

Each document holds one resource under its field. ``meta.lastUpdated`` must be set:
``_lastUpdated`` searches it.

.. literalinclude:: ../../examples/search/elasticsearch/load.py
   :language: python
   :start-after: # [start:documents]
   :end-before: # [end:documents]
   :dedent: 8

Your application keeps the index up to date (index on create and update, delete on
delete). Refresh the index, or wait for its refresh interval, before new documents are
searchable.

The complete loader: ``docs/examples/search/elasticsearch/load.py``.

What the backend supports
=========================

The Elasticsearch backend matches strings as exact keywords, cannot search dates given
with year or month precision, and rejects the ``sa``/``eb`` prefixes. The
:doc:`feature matrix </fhir-search/overview>` lists every difference from the PostgreSQL
backend and from the FHIR specification.
