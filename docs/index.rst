:hide-toc:

.. meta::
   :description: fhirpath evaluates FHIRPath expressions and runs FHIR searches on PostgreSQL and Elasticsearch, in Python.

.. title:: fhirpath: FHIRPath and FHIR Search for Python

.. container:: fp-hero

   .. rubric:: fhirpath
      :heading-level: 1

   .. container:: fp-tagline

      Evaluate **FHIRPath** expressions on FHIR resources and run **FHIR Search** on
      PostgreSQL or Elasticsearch, from one Python library. STU3, R4, R4B and R5.

   .. tab-set::
      :sync-group: installer

      .. tab-item:: uv
         :sync: uv

         .. code-block:: console

            $ uv add fhirpath

      .. tab-item:: pip
         :sync: pip

         .. code-block:: console

            $ python -m pip install fhirpath

      .. tab-item:: pipenv
         :sync: pipenv

         .. code-block:: console

            $ pipenv install fhirpath

   .. container:: fp-buttons

      .. button-ref:: fhirpath/index
         :color: primary
         :ref-type: doc

         FHIRPath

      .. button-ref:: fhir-search/index
         :color: primary
         :outline:
         :ref-type: doc

         FHIR Search

      .. button-ref:: getting-started/installation
         :color: secondary
         :outline:
         :ref-type: doc

         Install with extras

.. grid:: 1
   :gutter: 3

   .. grid-item-card:: FHIRPath
      :class-card: fp-feature
      :link: fhirpath/index
      :link-type: doc
      :link-alt: FHIRPath section

      A complete FHIRPath 3.0.0 engine. Give it a resource (a dict or a
      ``fhir.resources`` model) and an expression; no database needed.

      .. tab-set::

         .. tab-item:: Fluent API

            .. doctest::

               >>> from fhirpath import FHIRPath
               >>> patient = {
               ...     "resourceType": "Patient",
               ...     "birthDate": "1974-12-25",
               ...     "name": [{"use": "official", "family": "Chalmers",
               ...               "given": ["Peter", "James"]}],
               ... }
               >>> fp = FHIRPath(patient)
               >>> fp.name.where("use = 'official'").given.to_list()
               ['Peter', 'James']
               >>> fp.name.select("given.first() + ' ' + family").to_list()
               ['Peter Chalmers']
               >>> fp.name.family.upper().to_list()
               ['CHALMERS']

         .. tab-item:: Expression strings

            .. doctest::

               >>> from fhirpath.core import evaluate
               >>> patient = {
               ...     "resourceType": "Patient",
               ...     "birthDate": "1974-12-25",
               ...     "name": [{"use": "official", "family": "Chalmers",
               ...               "given": ["Peter", "James"]}],
               ... }
               >>> evaluate(patient, "name.where(use = 'official').given")
               ['Peter', 'James']
               >>> evaluate(patient, "name.select(given.first() + ' ' + family)")
               ['Peter Chalmers']

         .. tab-item:: Invariants

            .. doctest::

               >>> from fhirpath.core import compile
               >>> rule = compile("name.exists() and birthDate.exists()")
               >>> rule.test({"resourceType": "Patient", "birthDate": "1974-12-25",
               ...            "name": [{"family": "Chalmers"}]})
               True
               >>> rule.test({"resourceType": "Patient"})
               False

         .. tab-item:: Quantities

            .. doctest::

               >>> from fhirpath.core import evaluate
               >>> evaluate(None, "1 'kg' = 1000 'g'")
               [True]
               >>> evaluate(None, "(4 days + 2 'wk').toString()")
               ['18 days']

      - A fluent Python API: ``FHIRPath(resource).name.given.first()``
      - Full FHIRPath 3.0.0 with the FHIR extensions (``resolve()``, ``memberOf()``, …)
      - Expression strings too: compile once, evaluate many times
      - Variables, custom reference resolver and terminology service
      - UCUM quantities and partial-precision dates
      - Checked against the official conformance test suite

   .. grid-item-card:: FHIR Search
      :class-card: fp-feature
      :link: fhir-search/index
      :link-type: doc
      :link-alt: FHIR Search section

      FHIR RESTful search over your own database. The same parameters and the same
      calling code work on both backends; only the engine changes.

      ``GET Observation?patient=pat-1&category=vital-signs``

      .. tab-set::

         .. tab-item:: PostgreSQL

            .. literalinclude:: examples/search/postgresql/first_search.py
               :language: python
               :start-after: # [start:readme]
               :end-before: # [end:readme]
               :dedent: 4

         .. tab-item:: Elasticsearch

            .. literalinclude:: examples/search/elasticsearch/engine.py
               :language: python
               :start-after: # [start:connect]
               :end-before: # [end:connect]
               :lines: 1-5

            .. literalinclude:: examples/search/elasticsearch/first_search.py
               :language: python
               :start-after: # [start:search]
               :end-before: # [end:search]
               :dedent: 4

         .. tab-item:: Result

            .. literalinclude:: examples/search/postgresql/first_search.out
               :language: text

      - token, string, date, reference and common parameters with modifiers
      - ``_sort``, ``_count`` and paging, ``_total``, ``_summary``, ``_elements``
      - ``_include``, ``_revinclude``, chaining and ``_has``
      - Synchronous and ``asyncio`` engines
      - A query builder (FQL) for searches written in Python

.. rubric:: Choose a search backend
   :class: fp-section-title

.. grid:: 1 1 3 3
   :gutter: 3

   .. grid-item-card:: PostgreSQL
      :class-card: fp-backend
      :link: fhir-search/postgresql/index
      :link-type: doc

      PostgreSQL 18 with ``jsonb``. Case- and accent-insensitive strings, date ranges at
      any precision, setup from your existing tables.

   .. grid-item-card:: Elasticsearch
      :class-card: fp-backend
      :link: fhir-search/elasticsearch/index
      :link-type: doc

      Elasticsearch 7.17 with mappings generated from the FHIR specification.

   .. grid-item-card:: Query builder (FQL)
      :class-card: fp-backend
      :link: fhir-search/fql
      :link-type: doc

      Write searches in Python with the fluent query language, on either backend.

.. toctree::
   :hidden:
   :caption: Getting started

   getting-started/installation
   getting-started/concepts

.. toctree::
   :hidden:
   :caption: FHIRPath

   fhirpath/index
   fhirpath/guide
   fhirpath/examples/index
   fhirpath/spec-notes

.. toctree::
   :hidden:
   :caption: FHIR Search

   fhir-search/index
   fhir-search/overview
   fhir-search/sample-data
   fhir-search/postgresql/index
   fhir-search/elasticsearch/index
   fhir-search/fql

.. toctree::
   :hidden:
   :caption: API reference

   api/index

.. toctree::
   :hidden:
   :caption: Project

   project/changelog
   project/contributing
   project/authors
