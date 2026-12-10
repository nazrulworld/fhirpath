.. meta::
   :description: Worked FHIR searches on PostgreSQL with their results, sync and async.

==========================
PostgreSQL search examples
==========================

Every search below runs on the :doc:`sample data </fhir-search/sample-data>` (FHIR R4)
with the same code; the results are the recorded output of
``docs/examples/search/postgresql/catalogue.py``, which the project's tests run against
PostgreSQL. The :doc:`Elasticsearch page </fhir-search/elasticsearch/examples>` runs the same
catalogue on the other backend.

Run them yourself after the :doc:`first search <index>` (``load.py``)::

   $ python docs/examples/search/postgresql/catalogue.py

How the searches run
====================

Each search is an entry in ``docs/examples/search/searches.py``: the resource type, the
``params`` you pass to ``fhir_search`` and the same search as a URL. The program runs
each one and prints the Bundle:

.. literalinclude:: ../../examples/search/postgresql/catalogue.py
   :language: python
   :start-after: # [start:run]
   :end-before: # [end:run]
   :dedent: 8

``report()`` prints the total and one line per entry, ``match`` or ``include``
(``search.mode``). Without ``_sort`` the order of results is up to the backend, so
``report()`` sorts them by id to keep the output stable:

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:report]
   :end-before: # [end:report]

In your application, a search is one call:

.. code-block:: python

   bundle = fhir_search(
       SearchContext(engine, "Patient"),
       params=(("family", "sorensen"), ("gender", "male")),
   )

or, with the query string of the request, ``fhir_search(context,
query_string="family=sorensen&gender=male")``.

Searches
========

.. _postgresql-token-identifier:

Find a patient by identifier system and value.
----------------------------------------------

``GET Patient?identifier=http://example.org/mrn|MRN-002``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:token-identifier]
   :end-before: # [end:token-identifier]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### token-identifier
   :end-before: ###

.. _postgresql-token-code:

Observations coded with LOINC 8867-4 (heart rate).
--------------------------------------------------

``GET Observation?code=http://loinc.org|8867-4``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:token-code]
   :end-before: # [end:token-code]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### token-code
   :end-before: ###

.. _postgresql-token-patient-category:

A patient's vital signs: two parameters are combined with AND.
--------------------------------------------------------------

``GET Observation?patient=pat-1&category=vital-signs``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:token-patient-category]
   :end-before: # [end:token-patient-category]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### token-patient-category
   :end-before: ###

.. _postgresql-token-not:

Patients whose gender is not male (:not modifier).
--------------------------------------------------

``GET Patient?gender:not=male``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:token-not]
   :end-before: # [end:token-not]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### token-not
   :end-before: ###

.. _postgresql-string-starts-with:

FHIR string search: case- and accent-insensitive 'starts with'.
---------------------------------------------------------------

``GET Patient?family=sorensen``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:string-starts-with]
   :end-before: # [end:string-starts-with]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### string-starts-with
   :end-before: ###

.. _postgresql-string-folding:

Upper case and no umlaut still finds 'Müller'.
----------------------------------------------

``GET Patient?family=MULLER``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:string-folding]
   :end-before: # [end:string-folding]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### string-folding
   :end-before: ###

.. _postgresql-string-exact:

Exact, case- and accent-sensitive match (:exact modifier).
----------------------------------------------------------

``GET Patient?family:exact=Müller``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:string-exact]
   :end-before: # [end:string-exact]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### string-exact
   :end-before: ###

.. _postgresql-string-contains:

Family names containing 'll' anywhere (:contains modifier).
-----------------------------------------------------------

``GET Patient?family:contains=ll``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:string-contains]
   :end-before: # [end:string-contains]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### string-contains
   :end-before: ###

.. _postgresql-date-day:

Patients born on one day.
-------------------------

``GET Patient?birthdate=1974-12-25``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:date-day]
   :end-before: # [end:date-day]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### date-day
   :end-before: ###

.. _postgresql-date-month:

A month-precision search matches values of any precision inside it.
-------------------------------------------------------------------

``GET Observation?date=2024-03``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:date-month]
   :end-before: # [end:date-month]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### date-month
   :end-before: ###

.. _postgresql-date-prefix:

Encounters on or after 1 April 2024 (ge prefix).
------------------------------------------------

``GET Encounter?date=ge2024-04-01``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:date-prefix]
   :end-before: # [end:date-prefix]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### date-prefix
   :end-before: ###

.. _postgresql-date-starts-after:

Observations that start after 1 January 2024 (sa prefix).
---------------------------------------------------------

``GET Observation?date=sa2024-01-01``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:date-starts-after]
   :end-before: # [end:date-starts-after]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### date-starts-after
   :end-before: ###

.. _postgresql-reference-typed:

Observations about one patient, by Type/id reference.
-----------------------------------------------------

``GET Observation?subject=Patient/pat-2``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:reference-typed]
   :end-before: # [end:reference-typed]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### reference-typed
   :end-before: ###

.. _postgresql-reference-id:

Patients managed by one organization, by plain id.
--------------------------------------------------

``GET Patient?organization=org-1``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:reference-id]
   :end-before: # [end:reference-id]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### reference-id
   :end-before: ###

.. _postgresql-reference-has:

Patients that have a heart-rate observation (reverse chaining).
---------------------------------------------------------------

``GET Patient?_has:Observation:patient:code=8867-4``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:reference-has]
   :end-before: # [end:reference-has]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### reference-has
   :end-before: ###

.. _postgresql-common-id:

Several resources by id: a comma means OR.
------------------------------------------

``GET Observation?_id=obs-1,obs-6``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:common-id]
   :end-before: # [end:common-id]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### common-id
   :end-before: ###

.. _postgresql-common-last-updated:

Patients changed at or after a point in time.
---------------------------------------------

``GET Patient?_lastUpdated=ge2024-06-01T12:04:00Z``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:common-last-updated]
   :end-before: # [end:common-last-updated]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### common-last-updated
   :end-before: ###

.. _postgresql-missing:

Patients without any telecom (:missing modifier).
-------------------------------------------------

``GET Patient?telecom:missing=true``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:missing]
   :end-before: # [end:missing]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### missing
   :end-before: ###

.. _postgresql-sort:

Youngest patient first ('-' sorts descending).
----------------------------------------------

``GET Patient?_sort=-birthdate``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:sort]
   :end-before: # [end:sort]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### sort
   :end-before: ###

.. _postgresql-paging:

The second page of two results; total counts all matches.
---------------------------------------------------------

``GET Observation?_count=2&_sort=_id&page=2``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:paging]
   :end-before: # [end:paging]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### paging
   :end-before: ###

.. _postgresql-summary-count:

Only the number of matches, no resources.
-----------------------------------------

``GET Observation?patient=pat-1&_summary=count``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:summary-count]
   :end-before: # [end:summary-count]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### summary-count
   :end-before: ###

.. _postgresql-total-none:

Skip counting: the Bundle has no total.
---------------------------------------

``GET Observation?category=laboratory&_total=none``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:total-none]
   :end-before: # [end:total-none]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### total-none
   :end-before: ###

.. _postgresql-elements:

Return only some elements of each resource.
-------------------------------------------

``GET Patient?active=true&_elements=name,gender``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:elements]
   :end-before: # [end:elements]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### elements
   :end-before: ###

.. _postgresql-include:

Return the referenced encounter in the same Bundle.
---------------------------------------------------

``GET Observation?_id=obs-1&_include=Observation:encounter``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:include]
   :end-before: # [end:include]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### include
   :end-before: ###

.. _postgresql-revinclude:

Return the patient's observations in the same Bundle.
-----------------------------------------------------

``GET Patient?_id=pat-1&_revinclude=Observation:subject``

.. literalinclude:: ../../examples/search/searches.py
   :language: python
   :start-after: # [start:revinclude]
   :end-before: # [end:revinclude]
   :dedent: 4

Result:

.. literalinclude:: ../../examples/search/postgresql/catalogue.out
   :language: text
   :start-after: ### revinclude

asyncio
=======

``catalogue_async.py`` runs the same searches with the asyncio engine and prints the
same output (the tests check both):

.. literalinclude:: ../../examples/search/postgresql/catalogue_async.py
   :language: python
   :start-after: # [start:engine]
   :end-before: # [end:engine]

Its recorded output is identical to the results above:

.. dropdown:: Output of catalogue_async.py

   .. literalinclude:: ../../examples/search/postgresql/catalogue_async.out
      :language: text
