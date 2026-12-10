.. meta::
   :description: The search request flow, the backend feature matrix and the differences between the PostgreSQL and Elasticsearch backends.

=================
How search works
=================

fhirpath implements `FHIR RESTful search <https://hl7.org/fhir/R4/search.html>`_ for
STU3, R4, R4B and R5 over resources stored in your database. It does not store
resources or serve HTTP: your application receives the request, calls fhirpath, and
returns the Bundle.

The request flow
================

.. code-block:: text

   GET Observation?patient=pat-1&category=vital-signs
        │
        ▼
   SearchContext(engine, "Observation")      which engine, which resource type(s)
        │
        ▼
   fhir_search(context, params=...)          parse and validate the parameters against
        │                                    the release's SearchParameter definitions
        ▼
   FQL query                                 one query language for every backend
        │
        ▼
   engine + dialect                          PostgreSQL: parameterised SQL
        │                                    Elasticsearch: a query DSL body
        ▼
   searchset Bundle                          total, entries (match / include), links

``fhir_search(context, query_string=None, params=None, response_as_dict=False)`` takes
the parameters either as the request's query string or as ``(name, value)`` pairs, and
returns a ``Bundle`` model (a dict with ``response_as_dict=True``). With an asyncio
engine it returns an awaitable. Chaining, ``_has``, ``_include`` and ``_revinclude`` run
as follow-up queries on the same engine.

The same search can be written directly in Python with the
:doc:`query builder (FQL) <fql>`.

Errors are raised, not returned as an ``OperationOutcome``: ``ValidationError`` for a
bad parameter or modifier (turn it into HTTP 400), ``SearchTimeoutError`` when a search
runs too long, ``NotImplementedError`` for a parameter the backend cannot run.

Feature matrix
==============

✓ supported, ✗ not supported, ◐ supported with a deviation from the FHIR specification
(see `Backend differences`_). Every row was checked against both backends with the
:doc:`sample data <sample-data>`.

.. list-table::
   :header-rows: 1
   :widths: 46 14 14 26

   * - Capability
     - PostgreSQL
     - Elastic­search
     - Example
   * - **token**: ``code``, ``system|code``, ``system|``
     - ✓
     - ✓
     - ``code=http://loinc.org|8867-4``
   * - token ``|code`` (code without a system)
     - ✓
     - ◐
     - ``category=|vital-signs``
   * - token ``:not``
     - ✓
     - ◐
     - ``gender:not=male``
   * - token ``:above``, ``:below``
     - ✗
     - ◐ exact match
     -
   * - token ``:text``; ``:in``, ``:not-in``, ``:of-type``
     - ✗
     - ✗
     - need a terminology service
   * - **string**: case- and accent-insensitive "starts with"
     - ✓
     - ◐ exact
     - ``family=sorensen``
   * - string ``:exact``, ``:contains``
     - ✓
     - ✓
     - ``family:contains=ll``
   * - **date** at full precision, prefixes ``eq ne gt lt ge le``
     - ✓
     - ✓
     - ``date=ge2024-04-01``
   * - date at year or month precision
     - ✓
     - ✗
     - ``date=2024-03``
   * - date prefixes ``sa``, ``eb``
     - ✓
     - ✗
     - ``date=sa2024-01-01``
   * - date prefix ``ap``
     - ✗
     - ✗
     -
   * - dates in ``Period`` and choice elements (``effective[x]``)
     - ✓
     - ✓
     - ``date=2024-05-10``
   * - **reference**: ``id``, ``Type/id``
     - ✓
     - ✓
     - ``subject=Patient/pat-2``
   * - reference as absolute URL
     - ✓
     - ✗
     - ``subject=https://…/Patient/pat-1``
   * - chaining and ``_has``
     - ✓
     - ✓
     - ``_has:Observation:patient:code=8867-4``
   * - **number / quantity**, with ``system|code`` units
     - ✓
     - ✓
     - ``value-quantity=gt70``
   * - ``:missing``
     - ✓
     - ◐
     - ``telecom:missing=true``
   * - **common**: ``_id``, ``_lastUpdated``
     - ✓
     - ✓
     - ``_id=obs-1,obs-6``
   * - ``_text``, ``_content``, ``_filter``
     - ✗
     - ✗
     -
   * - ``_sort`` (several keys, ``-`` descending)
     - ✓
     - ✓
     - ``_sort=-birthdate``
   * - ``_count`` and paging
     - ✓
     - ✓
     - ``_count=2&page=2``
   * - ``_total=accurate``, ``_summary=count``
     - ✓
     - ✓
     - ``_summary=count``
   * - ``_total=estimate`` / ``none``
     - ✓
     - ◐ always counts
     - ``_total=none``
   * - ``_elements``
     - ✓
     - ✓
     - ``_elements=name,gender``
   * - ``_include``, ``_revinclude``
     - ✓
     - ✓
     - ``_include=Observation:encounter``
   * - asyncio engine
     - ✓
     - ✓
     -

Worked examples of every supported row: :doc:`postgresql/examples`,
:doc:`elasticsearch/examples`.

.. _backend-differences:

Backend differences
===================

The PostgreSQL backend follows the FHIR specification where the Elasticsearch backend
does not. The project's test suite runs the same searches on both and keeps this list
accurate (``tests/search/postgresql/test_parity.py``):

`String search <https://hl7.org/fhir/R4/search.html#string>`_
   FHIR: case- and accent-insensitive "starts with". Elasticsearch: exact keyword
   match, so ``family=sorensen`` does not find ``Sørensen``. Use ``:exact`` or
   ``:contains`` for the same result on both.

`Dates <https://hl7.org/fhir/R4/search.html#date>`_
   Elasticsearch cannot search values given with year or month precision
   (``date=2024-03``, ``birthdate=1950``) and rejects ``sa`` and ``eb``
   (``ValueError: Could not understand date query value``). Stored values with
   partial precision are also not matched by full-precision ranges that contain them.

`References <https://hl7.org/fhir/R4/search.html#reference>`_
   Elasticsearch does not match an absolute-URL search value to relative references.

`Tokens <https://hl7.org/fhir/R4/search.html#token>`_
   Elasticsearch ignores the "no system" condition of ``|code`` inside repeating
   codings, and its ``:not`` also excludes resources without the element.

`:missing <https://hl7.org/fhir/R4/search.html#modifiers>`_
   On Elasticsearch, ``:missing`` does not work on CodeableConcept elements
   (``clinical-status:missing=false`` finds nothing).

``_total``
   Elasticsearch always counts the matches; ``estimate`` and ``none`` are ignored.

Known limits of both backends
=============================

* Sorting on a choice element (``Observation?_sort=date`` over ``effective[x]``) sorts
  only the ``effectiveDateTime`` values; resources with an ``effectivePeriod`` come last
  on both backends. On PostgreSQL a partial date sorts by the end of its range when
  descending (``2024-03`` before ``2024-03-15``). Sort on single elements
  (``birthdate``, ``_lastUpdated``, ``_id``) for a fully predictable order.
* The ``address`` parameter searches ``city``, ``country``, ``postalCode``, ``state`` and
  ``text`` of an address, not ``line``.
* Modifiers outside the FHIR rules that older versions accepted (``:exists``, ``:not`` on
  non-token types, ``:above``/``:below`` on string, date, number and quantity,
  ``:contains`` on token, reference and uri) still work but emit a
  ``DeprecationWarning``; they will be rejected in the next major release. Unknown
  modifiers raise ``ValidationError`` naming the parameter and the modifier.
