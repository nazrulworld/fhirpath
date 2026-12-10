.. meta::
   :description: Build FHIR searches in Python with the fluent query language, next to their URL equivalents.

===================
Query builder (FQL)
===================

``fhir_search`` turns URL search parameters into a query of fhirpath's fluent query
language (FQL), which each backend compiles. You can also write FQL directly: useful in
application code that knows what it searches, and for queries that have no URL form.

.. code-block:: python

   from fhirpath.enums import GroupType, SortOrderType
   from fhirpath.search.fql import G_, T_, exists_, in_, not_exists_, sort_
   from fhirpath.search.query import Q_

   result = Q_("Patient", engine).where(T_("Patient.gender") == "male")(
       unrestricted=True
   ).fetchall()
   for row in result.body:
       patient = row[0]          # the resource, as a dict

``Q_(resource_type, engine)`` starts a query on an engine (PostgreSQL or
Elasticsearch); calling the query runs it. ``unrestricted=True`` skips the engine's
security hook (``build_security_query``), which applications can override to limit what
a user may see. ``fetchall()`` returns an ``EngineResult``: ``body`` holds the rows and
``header.total`` the number of matches.

The examples run on the :doc:`sample data <sample-data>` with the PostgreSQL engine
(``docs/examples/search/postgresql/fql_query.py``); the queries are the same for
Elasticsearch.

Equality
========

``T_(path)`` names an element by its FHIRPath-style path; ``==`` compares it.

URL search: ``GET Patient?gender=male``

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:equals]
   :end-before: # [end:equals]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### equals
   :end-before: ###

Comparison
==========

``<``, ``<=``, ``>``, ``>=`` work on dates and numbers, with the same range semantics as search prefixes.

URL search: ``GET Patient?birthdate=lt1980-01-01``

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:compare]
   :end-before: # [end:compare]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### compare
   :end-before: ###

One of several values
=====================

``in_(path, values)`` is the comma (OR) of a search parameter.

URL search: ``GET Patient?gender=female,other``

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:in]
   :end-before: # [end:in]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### in
   :end-before: ###

Missing elements
================

``exists_(path)`` and ``not_exists_(path)`` correspond to ``:missing``.

URL search: ``GET Patient?telecom:missing=true``

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:not-exists]
   :end-before: # [end:not-exists]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### not-exists
   :end-before: ###

Conditions on the same element
==============================

``G_(..., path=..., type_=GroupType.COUPLED)`` requires all conditions to hold on the same repeating element (the same identifier), as a token search ``system|value`` does.

URL search: ``GET Patient?identifier=http://example.org/mrn|MRN-002``

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:same-element]
   :end-before: # [end:same-element]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### same-element
   :end-before: ###

Sorting and limits
==================

``sort()`` takes ``sort_(path, order)`` terms; ``limit(n)`` (and ``limit(n, offset)``) pages. ``header.total`` counts all matches.

URL search: ``GET Patient?_sort=-birthdate&_count=2``

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:sort-limit]
   :end-before: # [end:sort-limit]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### sort-limit
   :end-before: ###

Selecting values
================

``select()`` returns the values of the given paths instead of whole resources; there is no FHIR search URL for this.

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
   :start-after: # [start:select]
   :end-before: # [end:select]
   :dedent: 8

.. literalinclude:: ../examples/search/postgresql/fql_query.out
   :language: text
   :start-after: ### select

The whole program
=================

.. literalinclude:: ../examples/search/postgresql/fql_query.py
   :language: python
