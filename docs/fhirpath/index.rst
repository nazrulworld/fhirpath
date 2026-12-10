.. meta::
   :description: Evaluate FHIRPath 3.0.0 expressions against FHIR resources in Python, with no database.

========
FHIRPath
========

`FHIRPath <https://hl7.org/fhirpath/>`_ is the path language FHIR uses for invariants,
search parameter definitions, mappings and questionnaire logic. ``fhirpath.core`` is a
complete FHIRPath 3.0.0 engine with the FHIR-specific extensions. It needs no database:
give it a resource and an expression.

Quick start
===========

.. doctest::

   >>> from fhirpath.core import evaluate
   >>> patient = {"resourceType": "Patient", "birthDate": "1974-12-25",
   ...            "name": [{"family": "Chalmers", "given": ["Peter", "James"]}]}
   >>> evaluate(patient, "name.given.first() + ' ' + name.family")
   ['Peter Chalmers']
   >>> evaluate(patient, "birthDate < @2000-01-01")
   [True]

The result is always a list (a FHIRPath collection), empty when nothing matches.

Where to go next
================

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: Guide
      :link: guide
      :link-type: doc

      Evaluation and compilation, variables, ``resolve()``, terminology, tracing, a fixed
      clock, errors and the fluent API.

   .. grid-item-card:: Examples
      :link: examples/index
      :link-type: doc

      Complete programs: invariants, Bundle extraction, references and a terminology
      service.

   .. grid-item-card:: Specification notes
      :link: spec-notes
      :link-type: doc

      What is implemented from FHIRPath 3.0.0 and the FHIR extensions.

   .. grid-item-card:: API reference
      :link: /api/index
      :link-type: doc

      ``fhirpath.core`` and the fluent ``fhirpath.FHIRPath`` API.
