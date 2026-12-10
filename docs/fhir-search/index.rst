.. meta::
   :description: Run FHIR RESTful searches against PostgreSQL or Elasticsearch with one API.

===========
FHIR Search
===========

fhirpath runs `FHIR RESTful searches <https://hl7.org/fhir/R4/search.html>`_ against
resources stored in your own database. Your application handles HTTP and storage; you
pass the search parameters to fhirpath and get a FHIR ``searchset`` Bundle back. The same
parameters and the same calling code work on PostgreSQL and on Elasticsearch.

.. code-block:: python

   from fhirpath.search.search import SearchContext, fhir_search

   bundle = fhir_search(
       SearchContext(engine, "Observation"),
       params=(("patient", "pat-1"), ("category", "vital-signs")),
   )

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: PostgreSQL
      :link: postgresql/index
      :link-type: doc

      PostgreSQL 18 and ``jsonb``: setup on your existing tables, the ``unaccent``,
      ``pg_trgm`` and ``btree_gist`` extensions, 25 worked searches.

   .. grid-item-card:: Elasticsearch
      :link: elasticsearch/index
      :link-type: doc

      Elasticsearch 7.17: index settings, generated mappings, the engine subclass, 20
      worked searches.

   .. grid-item-card:: How search works
      :link: overview
      :link-type: doc

      The request flow, the feature matrix and the differences between the backends.

   .. grid-item-card:: Query builder (FQL)
      :link: fql
      :link-type: doc

      Write searches in Python: conditions on element paths, groups, sorting, limits.

   .. grid-item-card:: Sample data
      :link: sample-data
      :link-type: doc

      The 15 FHIR R4 resources every example searches.
