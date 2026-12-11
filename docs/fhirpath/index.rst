.. meta::
   :description: Navigate FHIR resources with FHIRPath 3.0.0 in Python, with a fluent API or expression strings, and no database.

========
FHIRPath
========

`FHIRPath <https://hl7.org/fhirpath/>`_ is the path language FHIR uses for invariants,
search parameter definitions, mappings and questionnaire logic. ``fhirpath.core`` is a
complete FHIRPath 3.0.0 engine with the FHIR-specific extensions. It needs no database:
give it a resource and an expression.

Quick start
===========

Wrap a resource in ``FHIRPath`` and walk it with Python attribute access and method
calls (the fluent API):

.. doctest::

   >>> from fhirpath import FHIRPath
   >>> patient = {"resourceType": "Patient", "birthDate": "1974-12-25",
   ...            "name": [{"family": "Chalmers", "given": ["Peter", "James"]}]}
   >>> fp = FHIRPath(patient)
   >>> fp.name.given.first().to_list()
   ['Peter']
   >>> fp.name.select("given.first() + ' ' + family").to_list()
   ['Peter Chalmers']
   >>> fp.name.family.upper().to_list()
   ['CHALMERS']
   >>> import datetime
   >>> (fp.birthDate < datetime.date(2000, 1, 1)).to_list()
   [True]

The result is always a list (a FHIRPath collection), empty when nothing matches.

When the expression is already a string (a FHIR invariant, a SearchParameter
expression), evaluate it as a whole:

.. doctest::

   >>> from fhirpath.core import evaluate
   >>> evaluate(patient, "name.given.first() + ' ' + name.family")
   ['Peter Chalmers']

Where to go next
================

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: Guide
      :link: guide
      :link-type: doc

      The fluent API function by function, variables, ``resolve()``, terminology,
      tracing, a fixed clock, errors, and expression strings with ``evaluate()``.

   .. grid-item-card:: Examples
      :link: examples/index
      :link-type: doc

      Complete programs in the fluent API: invariants, Bundle extraction, references and
      a terminology service.

   .. grid-item-card:: Specification notes
      :link: spec-notes
      :link-type: doc

      What is implemented from FHIRPath 3.0.0 and the FHIR extensions.

   .. grid-item-card:: API reference
      :link: /api/index
      :link-type: doc

      The fluent ``fhirpath.FHIRPath`` API and ``fhirpath.core``.
