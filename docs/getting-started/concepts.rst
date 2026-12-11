.. meta::
   :description: How FHIRPath evaluation and FHIR Search fit together in fhirpath, and which FHIR releases are supported.

========
Concepts
========

fhirpath has two parts that can be used on their own.

FHIRPath evaluation
===================

`FHIRPath <https://hl7.org/fhirpath/>`_ is the path language of FHIR: invariants, search
parameter definitions and mappings are written in it. ``fhirpath.core`` evaluates
FHIRPath 3.0.0 against one resource (or a Bundle) in memory, through a fluent Python
API (``fhirpath.FHIRPath``) or whole expression strings. It needs no
database and no server. See :doc:`/fhirpath/index`.

.. code-block:: python

   from fhirpath import FHIRPath

   FHIRPath(patient).name.where("use = 'official'").given.to_list()   # ['Peter', 'James']

The same as one expression string, for expressions that come as text (invariants,
SearchParameter definitions):

.. code-block:: python

   from fhirpath.core import evaluate

   evaluate(patient, "name.where(use = 'official').given")   # ['Peter', 'James']

FHIR Search
===========

`FHIR Search <https://hl7.org/fhir/R4/search.html>`_ finds resources in a store by search
parameters (``Observation?patient=pat-1&category=vital-signs``). ``fhirpath.search``
validates the parameters against the SearchParameter definitions of the FHIR release,
compiles them for a backend and returns a ``searchset`` Bundle. Two backends are
included: :doc:`PostgreSQL </fhir-search/postgresql/index>` and
:doc:`Elasticsearch </fhir-search/elasticsearch/index>`. See :doc:`/fhir-search/index`.

The two meet in the search parameter definitions: each one is a FHIRPath expression
(``Patient.name.family``) that says which elements a parameter searches.

What fhirpath is not
--------------------

* Not a FHIR server: it does not handle HTTP, authentication or storage. It is the search
  and FHIRPath layer you put in your own server, pipeline or application.
* Not a database schema: it searches the tables or index you already have. The
  PostgreSQL backend adds indexes and derived values next to your tables; the
  Elasticsearch backend gives you the mappings for your index.

Building blocks of a search
===========================

``Engine``
   Connects the library to one backend and one FHIR release. You subclass it to give
   your API's base URL (and, for Elasticsearch, your index layout).

``SearchContext``
   One search: the engine and the resource type(s) to search.

``fhir_search``
   Validates the parameters, runs the search and returns the Bundle.

FQL (``Q_``)
   The query language underneath, usable directly from Python. See
   :doc:`/fhir-search/fql`.

FHIR releases
=============

STU3, R4, R4B and R5 are supported. The release is chosen per engine
(``FHIR_VERSION.R4``); it selects the SearchParameter definitions and any behaviour that
differs between releases. The examples use R4.
