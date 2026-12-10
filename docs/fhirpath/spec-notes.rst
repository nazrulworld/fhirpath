.. meta::
   :description: How fhirpath conforms to the HL7 FHIRPath 3.0.0 specification and the FHIR-specific extensions.

===================
Specification notes
===================

fhirpath implements `FHIRPath 3.0.0 <https://hl7.org/fhirpath/>`_ (STU 3) and the
`FHIR-specific additions <https://hl7.org/fhir/R4/fhirpath.html>`_. The official
conformance test suite runs in the project's test suite; known deviations are listed
there as expected failures with the reason.

Implemented
===========

* All of FHIRPath 3.0.0, including the STU parts: ``Long``, ``sort()``, instance
  selectors, ``defineVariable()``, ``lowBoundary()``/``highBoundary()``,
  ``duration()``, aggregates (``aggregate()``, ``sum()``, ``min()``, ``max()``,
  ``avg()``), …
* The FHIR additions: ``resolve()``, ``extension()``, ``hasValue()``, ``getValue()``,
  ``htmlChecks()``, ``conformsTo()`` for core profiles, ``memberOf()``, ``subsumes()``,
  ``subsumedBy()`` (with a :doc:`terminology service <examples/terminology>`), and the
  ``%resource``, ``%rootResource``, ``%context``, ``%ucum``, ``%sct``, ``%loinc``,
  :literal:`%\`vs-[id]\`` and :literal:`%\`ext-[id]\`` variables.

Limits
======

* ``elementDefinition()``, ``slice()`` and ``weight()`` need a validator or profile store
  and raise an error.
* Typed choice names (``Observation.valueQuantity``) are accepted next to the standard
  ``Observation.value`` (lenient mode, as in fhirpath.js).
* Unit conversion uses a built-in subset of UCUM (common clinical, SI and customary
  units).
* Type information comes from the ``fhir.resources`` models; plain dicts are typed as
  FHIR R5. See :ref:`fhirpath-releases`.
