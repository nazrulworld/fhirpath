.. meta::
   :description: The small FHIR R4 data set used by every search example on both backends.

===========
Sample data
===========

Every example in this documentation uses one small FHIR R4 data set, so that results can
be compared across pages and backends. It is a ``collection`` Bundle with 15 resources:
``docs/examples/data/sample-data.json``.

.. list-table::
   :header-rows: 1
   :widths: 18 22 60

   * - Type
     - Ids
     - What they are for
   * - Organization
     - ``org-1``
     - Managing organization of two patients; ``_include``, reference search.
   * - Practitioner
     - ``prac-1``
     - General practitioner of ``pat-1``.
   * - Patient
     - ``pat-1``, ``pat-2``, ``pat-3``
     - Søren **Sørensen** (accents), Anna **Müller** (umlaut), John Smith (deceased,
       birth date ``1950-06`` with month precision, no telecom).
   * - Encounter
     - ``enc-1``, ``enc-2``
     - Visits with a ``period``; ``_include`` from an Observation.
   * - Observation
     - ``obs-1`` … ``obs-6``
     - Vital signs and laboratory results with LOINC codes; ``effective`` at second,
       day, month and year precision and as a ``Period``.
   * - Condition
     - ``cond-1``, ``cond-2``
     - Hypertension and type 2 diabetes (SNOMED CT), active.

The loaders store each resource with a fixed ``meta.lastUpdated``
(``2024-06-01T12:01:00Z`` for the first entry, one minute later for each next one), so
``_lastUpdated`` examples are reproducible.

.. dropdown:: The complete Bundle

   .. literalinclude:: ../examples/data/sample-data.json
      :language: json
